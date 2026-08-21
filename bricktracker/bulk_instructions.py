import logging
import time
from typing import Any, Callable, Optional

from flask import current_app

from .exceptions import ErrorException
from .instructions import BrickInstructions
from .instructions_list import BrickInstructionsList
from .peeron_instructions import PeeronInstructions, get_peeron_download_delay
from .peeron_pdf import PeeronPDF
from .sql import BrickSQL

logger = logging.getLogger(__name__)

# A run of this many consecutive per-set failures, for any reason, is
# treated as a sign of blocking rather than isolated bad luck, and stops
# the batch early rather than working through the rest of the queue.
CONSECUTIVE_FAILURE_LIMIT = 3

# Failure messages containing one of these are treated as an immediate,
# unambiguous blocking signal. True CAPTCHA-markup sniffing would require
# touching the reused scraping internals (instructions.py/peeron_*.py),
# which stay as-is - this is the practical alternative available from the
# outside.
BLOCKING_STATUS_MARKERS = ('403', '429')


# Stands in for a real BrickSocket so BrickInstructions.download() /
# PeeronInstructions / PeeronPDF work completely unmodified, while the bulk
# loop reads back one outcome per set instead of every byte/page of
# per-item progress they'd otherwise emit.
class _CaptureSocket:
    def __init__(self, /):
        self.progress_count = 0
        self.progress_total = 0
        self.ok = None
        self.message = ''

    def update_total(self, total, /):
        self.progress_total = total

    def progress(self, /, **kwargs):
        pass

    def complete(self, /, *, message='', **kwargs):
        self.ok = True
        self.message = message

    def fail(self, /, *, message='', **kwargs):
        self.ok = False
        self.message = message


# Distinct owned set numbers missing local instructions, capped at
# BULK_INSTRUCTIONS_MAX_PER_RUN. A set that already has instructions (or
# got them in a prior run) is never included, so reruns are naturally
# safe - nothing already satisfied gets redone.
def build_queue() -> list[str]:
    try:
        rows = BrickSQL().fetchall('statistics/set_numbers')
    except Exception:
        rows = []

    owned = {row['set'] for row in rows}
    has_instructions = set(BrickInstructionsList().sets.keys())

    missing = sorted(owned - has_instructions)

    limit = current_app.config['BULK_INSTRUCTIONS_MAX_PER_RUN']

    return missing[:limit]


# Download instructions for a single set, mirroring
# views/instructions.py's existing LEGO-then-Peeron sequence, but
# auto-picking a result instead of waiting for a human to choose one.
# Never raises - always returns (ok, message).
def download_one(set_number: str, /) -> tuple[bool, str]:
    capture = _CaptureSocket()

    try:
        # LEGO.com is tried first, matching the existing single-set flow.
        # Multiple booklets can exist for one set (e.g. separate bags) with
        # no ranking in the scraped page order - auto-preferring the first
        # one found is a new rule for this unattended batch path, not an
        # existing convention (there is none to reuse here).
        results = BrickInstructions.find_instructions(set_number)
        slug, url = results[0]

        instructions = BrickInstructions(
            '{slug}.pdf'.format(slug=slug),
            socket=capture,
        )
        instructions.download(url)
    except ErrorException:
        # LEGO.com has nothing for this set - fall back to Peeron, exactly
        # like the existing single-set flow does.
        try:
            peeron = PeeronInstructions(set_number, socket=capture)

            if not peeron.exists():
                return False, 'Not available on LEGO.com or Peeron'

            if peeron.pdf_url:
                # Peeron keeps this one as a single PDF, same shape as the
                # LEGO.com path above.
                instructions = BrickInstructions(
                    '{set}_peeron.pdf'.format(set=set_number),
                    socket=capture,
                )
                instructions.download(peeron.pdf_url)
            else:
                # Scanned pages - there's no "pick a page" choice to make
                # the way there is for LEGO's multiple booklets, every page
                # found *is* the instructions, so all of them are used.
                pages = peeron.find_pages()

                if '-' in set_number:
                    number, version = set_number.split('-', 1)
                else:
                    number, version = set_number, '1'

                pdf = PeeronPDF(number, version, pages, socket=capture)
                pdf.create_pdf()
        except Exception as e:
            return False, str(e)
    except Exception as e:
        return False, str(e)

    if capture.ok is None:
        # download()/create_pdf() always call complete()/fail() internally
        # and never raise - this shouldn't be reachable, but fail safe
        # rather than report a false success.
        return False, 'Unknown error: no result reported'

    return capture.ok, capture.message


# Whether a failure message looks like an active block rather than an
# isolated miss (set not found, parse error, etc.)
def is_blocking_signal(message: str, /) -> bool:
    return any(marker in message for marker in BLOCKING_STATUS_MARKERS)


# Run the full bulk-download batch. Shared by the socket-triggered
# (browser) path and the headless cron-triggered path, so the "loop the
# queue, track consecutive failures, stop on blocking, sleep between
# items" logic only lives once. on_progress(message), when given, is
# called once per set - the socket handler passes one that reports
# through the live connection; the cron path passes nothing. on_total(),
# when given, is called once with the queue length before the loop
# starts, so a caller with a progress bar can size it upfront without
# having to call build_queue() a second time itself. time.sleep() is safe
# here (rather than requiring a socket to sleep on) because the app
# monkey-patches gevent globally at startup (app.py/wsgi.py), making a
# plain sleep cooperative just like the socket's own sleep helper.
def run_batch(
    *,
    on_progress: Optional[Callable[[str], None]] = None,
    on_total: Optional[Callable[[int], None]] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    queue = build_queue()

    if on_total:
        on_total(len(queue))

    if dry_run:
        return {'dry_run': True, 'queue': queue}

    if not queue:
        return {'succeeded': [], 'failed': [], 'stopped_early': False}

    succeeded: list[str] = []
    failed: list[dict[str, str]] = []
    consecutive_failures = 0
    stopped_early = False

    for set_number in queue:
        if on_progress:
            on_progress('Downloading instructions for {set}'.format(
                set=set_number,
            ))

        ok, message = download_one(set_number)

        if ok:
            succeeded.append(set_number)
            consecutive_failures = 0
        else:
            failed.append({'set': set_number, 'error': message})
            consecutive_failures += 1

            if (
                is_blocking_signal(message)
                or consecutive_failures >= CONSECUTIVE_FAILURE_LIMIT
            ):
                stopped_early = True
                break

        # Only sleep after doing real network work - the last item doesn't
        # need a trailing delay.
        if set_number != queue[-1]:
            time.sleep(get_peeron_download_delay() / 1000.0)

    BrickInstructionsList(force=True)

    return {
        'succeeded': succeeded,
        'failed': failed,
        'stopped_early': stopped_early,
    }
