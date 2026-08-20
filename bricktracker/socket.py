import logging
from typing import Any, Final, Tuple

from flask import Flask, request
from flask_login import current_user
from flask_socketio import SocketIO

from . import bulk_instructions
from . import rebrickable_sync
from .configuration_list import BrickConfigurationList
from .exceptions import ErrorException
from .instructions import BrickInstructions
from .instructions_list import BrickInstructionsList
from .peeron_instructions import PeeronInstructions, PeeronPage, get_peeron_download_delay
from .peeron_pdf import PeeronPDF
from .set import BrickSet
from .socket_decorator import authenticated_socket, rebrickable_socket
from .sql import BrickSQL
from .sql import close as sql_close
from .telemetry import BrickTelemetry

logger = logging.getLogger(__name__)

# Messages valid through the socket
MESSAGES: Final[dict[str, str]] = {
    'COMPLETE': 'complete',
    'CONNECT': 'connect',
    'CREATE_LOT': 'create_lot',
    'CREATE_BULK_INDIVIDUAL_PARTS': 'create_bulk_individual_parts',
    'BULK_DOWNLOAD_INSTRUCTIONS': 'bulk_download_instructions',
    'SYNC_REBRICKABLE': 'sync_rebrickable',
    'DISCONNECT': 'disconnect',
    'DOWNLOAD_INSTRUCTIONS': 'download_instructions',
    'DOWNLOAD_PEERON_PAGES': 'download_peeron_pages',
    'FAIL': 'fail',
    'IMPORT_MINIFIGURE': 'import_minifigure',
    'IMPORT_SET': 'import_set',
    'LOAD_MINIFIGURE': 'load_minifigure',
    'LOAD_PART': 'load_part',
    'LOAD_PART_COLORS': 'load_part_colors',
    'LOAD_PEERON_PAGES': 'load_peeron_pages',
    'LOAD_SET': 'load_set',
    'MINIFIGURE_LOADED': 'minifigure_loaded',
    'PART_COLORS_LOADED': 'part_colors_loaded',
    'PART_LOADED': 'part_loaded',
    'PROGRESS': 'progress',
    'SET_LOADED': 'set_loaded',
    'VALUE_ALL_SETS': 'value_all_sets',
}


# Flask socket.io with our extra features
class BrickSocket(object):
    app: Flask
    socket: SocketIO
    threaded: bool

    # Progress
    progress_message: str
    progress_total: int
    progress_count: int

    def __init__(
        self,
        app: Flask,
        *args,
        threaded: bool = True,
        **kwargs
    ):
        # Save the app
        self.app = app

        # Progress
        self.progress_message = ''
        self.progress_count = 0
        self.progress_total = 0

        # Save the threaded flag
        self.threaded = threaded

        # Compute the namespace
        self.namespace = '/{namespace}'.format(
            namespace=app.config['SOCKET_NAMESPACE']
        )

        # Inject CORS if a domain is defined
        # Note: For reverse proxy deployments, leave BK_DOMAIN_NAME empty to allow all origins
        # When empty, Socket.IO defaults to permissive CORS which works with reverse proxies
        if app.config['DOMAIN_NAME'] != '':
            kwargs['cors_allowed_origins'] = app.config['DOMAIN_NAME']

        # Instantiate the socket
        self.socket = SocketIO(
            self.app,
            *args,
            **kwargs,
            path=app.config['SOCKET_PATH'],
            async_mode='gevent',
            # Enable detailed logging in debug mode for troubleshooting
            logger=app.config['DEBUG'],
            # Ping/pong settings for mobile network resilience
            ping_timeout=30,  # Wait 30s for pong response before disconnecting
            ping_interval=25,  # Send ping every 25s to keep connection alive
        )

        # Store the socket in the app config
        self.app.config['_SOCKET'] = self

        # Setup the socket
        @self.socket.on(MESSAGES['CONNECT'], namespace=self.namespace)
        def connect() -> None:
            self.connected()

        @self.socket.on(MESSAGES['DISCONNECT'], namespace=self.namespace)
        def disconnect(reason=None) -> None:
            self.disconnected()

        @self.socket.on('connect_error', namespace=self.namespace)
        def connect_error(data) -> None:
            logger.error(f'Socket CONNECT_ERROR: {data}')

        @self.socket.on_error(namespace=self.namespace)
        def error_handler(e) -> None:
            logger.error(f'Socket ERROR: {e}')
            try:
                user_agent = request.headers.get('User-Agent', 'unknown')
                remote_addr = request.remote_addr
                logger.error(f'Socket ERROR details: ip={remote_addr}, ua={user_agent[:80]}...')
            except Exception:
                pass

        @self.socket.on(MESSAGES['DOWNLOAD_INSTRUCTIONS'], namespace=self.namespace)  # noqa: E501
        @authenticated_socket(self)
        def download_instructions(data: dict[str, Any], /) -> None:
            instructions = BrickInstructions(
                '{name}.pdf'.format(name=data.get('alt', '')),
                socket=self
            )

            path = data.get('href', '').removeprefix('/instructions/')

            # Update the progress
            try:
                self.progress_total = int(data.get('total', 0))
                self.progress_count = int(data.get('current', 0))
            except Exception:
                pass

            BrickTelemetry.track_action('DownloadInstructions')
            instructions.download(path)

            BrickInstructionsList(force=True)

        @self.socket.on(MESSAGES['LOAD_PEERON_PAGES'], namespace=self.namespace)  # noqa: E501
        def load_peeron_pages(data: dict[str, Any], /) -> None:
            logger.debug('Socket: LOAD_PEERON_PAGES={data} (from: {fr})'.format(
                data=data, fr=request.remote_addr))

            try:
                set_number = data.get('set', '')
                if not set_number:
                    self.fail(message="Set number is required")
                    return

                # Create Peeron instructions instance with socket for progress reporting
                peeron = PeeronInstructions(set_number, socket=self)

                # Find pages (this will report progress for thumbnail caching)
                pages = peeron.find_pages()

                # Complete the operation (JavaScript will handle redirect)
                self.complete(message=f"Found {len(pages)} instruction pages on Peeron")

            except Exception as e:
                logger.error(f"Error in load_peeron_pages: {e}")
                self.fail(message=f"Error loading Peeron pages: {e}")

        @self.socket.on(MESSAGES['DOWNLOAD_PEERON_PAGES'], namespace=self.namespace)  # noqa: E501
        @authenticated_socket(self)
        def download_peeron_pages(data: dict[str, Any], /) -> None:
            logger.debug('Socket: DOWNLOAD_PEERON_PAGES={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            try:
                # Extract data from the request
                set_number = data.get('set', '')
                pages_data = data.get('pages', [])

                if not set_number:
                    raise ValueError("Set number is required")

                if not pages_data:
                    raise ValueError("No pages selected")

                BrickTelemetry.track_action('DownloadPeeronInstructions')

                # Parse set number
                if '-' in set_number:
                    parts = set_number.split('-', 1)
                    set_num = parts[0]
                    version_num = parts[1] if len(parts) > 1 else '1'
                else:
                    set_num = set_number
                    version_num = '1'

                # Convert page data to PeeronPage objects
                pages = []
                for page_data in pages_data:
                    page = PeeronPage(
                        page_number=page_data.get('page_number', ''),
                        original_image_url=page_data.get('original_image_url', ''),
                        cached_full_image_path=page_data.get('cached_full_image_path', ''),
                        cached_thumbnail_url='',  # Not needed for PDF generation
                        alt_text=page_data.get('alt_text', ''),
                        rotation=page_data.get('rotation', 0)
                    )
                    pages.append(page)

                # Create PDF generator and start download
                pdf_generator = PeeronPDF(set_num, version_num, pages, socket=self)
                pdf_generator.create_pdf()

                # Note: Cache cleanup is handled automatically by pdf_generator.create_pdf()

                # Refresh instructions list to include new PDF
                BrickInstructionsList(force=True)

            except Exception as e:
                logger.error(f"Error in download_peeron_pages: {e}")
                self.fail(message=f"Error downloading Peeron pages: {e}")

        @self.socket.on(MESSAGES['BULK_DOWNLOAD_INSTRUCTIONS'], namespace=self.namespace)  # noqa: E501
        @authenticated_socket(self)
        def bulk_download_instructions(data: dict[str, Any], /) -> None:
            queue = bulk_instructions.build_queue()

            self.progress_count = 0
            self.update_total(len(queue))

            if not queue:
                self.complete(message='No owned sets are missing instructions.')  # noqa: E501
                return

            succeeded: list[str] = []
            failed: list[tuple[str, str]] = []
            consecutive_failures = 0
            stopped_early = False

            for set_number in queue:
                self.auto_progress(message='Downloading instructions for {set}'.format(  # noqa: E501
                    set=set_number,
                ))

                ok, message = bulk_instructions.download_one(set_number)

                if ok:
                    succeeded.append(set_number)
                    consecutive_failures = 0
                else:
                    failed.append((set_number, message))
                    consecutive_failures += 1

                    if (
                        bulk_instructions.is_blocking_signal(message)
                        or consecutive_failures >= bulk_instructions.CONSECUTIVE_FAILURE_LIMIT  # noqa: E501
                    ):
                        stopped_early = True
                        break

                # Only sleep after doing real network work, matching how
                # VALUE_ALL_SETS only sleeps on a real fetch rather than a
                # cache hit - the last item doesn't need a trailing delay.
                if set_number != queue[-1]:
                    self.socket.sleep(get_peeron_download_delay() / 1000.0)

            BrickInstructionsList(force=True)

            summary = '{succeeded} downloaded, {failed} failed (of {total} attempted).'.format(  # noqa: E501
                succeeded=len(succeeded),
                failed=len(failed),
                total=len(succeeded) + len(failed),
            )

            if failed:
                summary += '<ul class="mb-0 mt-1">' + ''.join(
                    '<li>{set}: {message}</li>'.format(set=s, message=m)
                    for s, m in failed
                ) + '</ul>'

            if stopped_early:
                self.fail(message='Stopped early, possible blocking detected. {summary}'.format(  # noqa: E501
                    summary=summary,
                ))
            else:
                self.complete(message=summary)

        @self.socket.on(MESSAGES['SYNC_REBRICKABLE'], namespace=self.namespace)
        @authenticated_socket(self)
        def sync_rebrickable(data: dict[str, Any], /) -> None:
            user = current_user
            owner_id = user.fields.owner_id

            try:
                BrickConfigurationList.error_unless_is_set('REBRICKABLE_API_KEY')  # noqa: E501

                if not owner_id:
                    raise ErrorException('Your account is not linked to an Owner tag')  # noqa: E501

                if not user.fields.rebrickable_user_token:
                    raise ErrorException('Rebrickable account not connected')

                if (
                    not user.fields.rebrickable_owned_set_list_id
                    and not user.fields.rebrickable_wishlist_list_id
                ):
                    raise ErrorException('No Rebrickable Set List configured')  # noqa: E501
            except Exception as e:
                self.fail(message='{error}. Connect your Rebrickable account on the My Account page first.'.format(  # noqa: E501
                    error=e,
                ))
                return

            user_token = user.fields.rebrickable_user_token

            try:
                rows = BrickSQL().fetchall(
                    'rebrickable_sync/owned_set_numbers_by_owner',
                    owner_id=owner_id,
                )
                owned_sets = sorted({row['set'] for row in rows})
            except Exception:
                owned_sets = []

            try:
                rows = BrickSQL().fetchall(
                    'rebrickable_sync/wishlist_set_numbers_by_owner',
                    owner_id=owner_id,
                )
                wishlist_sets = sorted({row['set'] for row in rows})
            except Exception:
                wishlist_sets = []

            # (kind, list_id, local set numbers to make sure are present) -
            # a kind is skipped entirely if this user hasn't configured a
            # list id for it, rather than failing the whole sync.
            targets = [
                (
                    'owned_set',
                    user.fields.rebrickable_owned_set_list_id,
                    owned_sets,
                ),
                (
                    'wishlist',
                    user.fields.rebrickable_wishlist_list_id,
                    wishlist_sets,
                ),
            ]
            targets = [
                (kind, list_id, sets)
                for kind, list_id, sets in targets
                if list_id
            ]

            self.progress_count = 0
            self.update_total(sum(len(sets) for _, _, sets in targets))

            added = {'owned_set': 0, 'wishlist': 0}
            already_present = {'owned_set': 0, 'wishlist': 0}
            failed: list[Tuple[str, str, str]] = []

            for kind, list_id, local_sets in targets:
                # Always verify live Rebrickable-side state before writing -
                # the user may have edited the list manually since the last
                # sync, so locally-cached sync state is never trusted alone.
                try:
                    live_sets = rebrickable_sync.get_set_list_sets(
                        user_token, list_id,
                    )
                except Exception as e:
                    for set_number in local_sets:
                        failed.append((kind, set_number, str(e)))
                        rebrickable_sync.record_sync_state(
                            user.fields.id, kind, set_number, error=str(e),
                        )
                    continue

                for set_number in local_sets:
                    self.auto_progress(message='Syncing {set} ({kind})'.format(  # noqa: E501
                        set=set_number,
                        kind=kind,
                    ))

                    if set_number in live_sets:
                        already_present[kind] += 1
                        rebrickable_sync.record_sync_state(
                            user.fields.id, kind, set_number,
                        )
                        continue

                    try:
                        rebrickable_sync.add_set_to_list(
                            user_token, list_id, set_number,
                        )
                        added[kind] += 1
                        rebrickable_sync.record_sync_state(
                            user.fields.id, kind, set_number,
                        )
                    except Exception as e:
                        failed.append((kind, set_number, str(e)))
                        rebrickable_sync.record_sync_state(
                            user.fields.id, kind, set_number, error=str(e),
                        )

                    # A courtesy delay between writes, matching the rebrick
                    # library's own internal pacing - no per-request delay
                    # config exists for this app-to-Rebrickable direction.
                    self.socket.sleep(1.1)

            summary = (
                'Owned sets: {owned_added} added, {owned_present} already present. '  # noqa: E501
                'Wishlist: {wish_added} added, {wish_present} already present.'  # noqa: E501
            ).format(
                owned_added=added['owned_set'],
                owned_present=already_present['owned_set'],
                wish_added=added['wishlist'],
                wish_present=already_present['wishlist'],
            )

            if failed:
                summary += ' {count} failed:'.format(count=len(failed))
                summary += '<ul class="mb-0 mt-1">' + ''.join(
                    '<li>{kind} {set}: {error}</li>'.format(
                        kind=k, set=s, error=e,
                    )
                    for k, s, e in failed
                ) + '</ul>'

            self.complete(message=summary)

        @self.socket.on(MESSAGES['IMPORT_SET'], namespace=self.namespace)
        @rebrickable_socket(self)
        def import_set(data: dict[str, Any], /) -> None:
            logger.debug('Socket: IMPORT_SET={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            BrickTelemetry.track_action('AddSet')
            BrickSet().download(self, data)

        @self.socket.on(MESSAGES['LOAD_SET'], namespace=self.namespace)
        def load_set(data: dict[str, Any], /) -> None:
            logger.debug('Socket: LOAD_SET={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            BrickSet().load(self, data)

        @self.socket.on(MESSAGES['IMPORT_MINIFIGURE'], namespace=self.namespace)
        @rebrickable_socket(self)
        def import_minifigure(data: dict[str, Any], /) -> None:
            logger.debug('Socket: IMPORT_MINIFIGURE={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            BrickTelemetry.track_action('AddMinifigure')

            from .individual_minifigure import IndividualMinifigure
            IndividualMinifigure().download(self, data)

        @self.socket.on(MESSAGES['LOAD_MINIFIGURE'], namespace=self.namespace)
        def load_minifigure(data: dict[str, Any], /) -> None:
            logger.debug('Socket: LOAD_MINIFIGURE={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            from .individual_minifigure import IndividualMinifigure
            IndividualMinifigure().load(self, data)

        @self.socket.on(MESSAGES['LOAD_PART'], namespace=self.namespace)
        def load_part(data: dict[str, Any], /) -> None:
            logger.debug('Socket: LOAD_PART={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            BrickTelemetry.track_action('AddPartSingle')

            from .individual_part import IndividualPart
            IndividualPart().add(self, data)

        @self.socket.on(MESSAGES['LOAD_PART_COLORS'], namespace=self.namespace)
        def load_part_colors(data: dict[str, Any], /) -> None:
            logger.debug('Socket: LOAD_PART_COLORS={data} (from: {fr})'.format(
                data=data,
                fr=request.sid,  # type: ignore
            ))

            from .individual_part import IndividualPart
            IndividualPart().load_colors(self, data)

        @self.socket.on(MESSAGES['CREATE_LOT'], namespace=self.namespace)
        @rebrickable_socket(self)
        def create_lot(data: dict[str, Any], /) -> None:
            logger.debug('Socket: CREATE_LOT (from: {fr})'.format(
                fr=request.sid,  # type: ignore
            ))

            BrickTelemetry.track_action('AddPartLot')

            from .individual_part_lot import IndividualPartLot
            IndividualPartLot().create(self, data)

        @self.socket.on(MESSAGES['CREATE_BULK_INDIVIDUAL_PARTS'], namespace=self.namespace)
        @rebrickable_socket(self)
        def create_bulk_individual_parts(data: dict[str, Any], /) -> None:
            logger.debug('Socket: CREATE_BULK_INDIVIDUAL_PARTS (from: {fr})'.format(
                fr=request.sid,  # type: ignore
            ))

            BrickTelemetry.track_action('AddPartBulk')

            from .individual_part import IndividualPart
            IndividualPart().create_bulk(self, data)

        @self.socket.on(MESSAGES['VALUE_ALL_SETS'], namespace=self.namespace)
        @authenticated_socket(self)
        def value_all_sets(data: dict[str, Any], /) -> None:
            logger.debug('Socket: VALUE_ALL_SETS (from: {fr})'.format(
                fr=request.sid,  # type: ignore
            ))

            from .sidecar import BrickSidecar
            from .sql import BrickSQL

            if not BrickSidecar.enabled():
                self.fail(message='The sidecar is not configured')
                return

            # Distinct set numbers in the collection (reuses the instructions
            # statistics query).
            try:
                rows = BrickSQL().fetchall('statistics/set_numbers')
            except Exception:
                rows = []

            refs = [row['set'] for row in rows]

            self.progress_count = 0
            self.update_total(len(refs))

            priced = 0    # sets that ended up with a value (cached or fetched)
            fetched = 0   # sets that required a live fetch this run
            missing = 0   # sets with no value available at all
            for ref in refs:
                self.auto_progress(
                    message='Valuing set {ref}'.format(ref=ref),
                )

                # Does the sidecar already hold a cached price for this set? If
                # so, get_price() returns it without a live BrickLink fetch.
                cached, fetched_at = BrickSidecar.cached_price(ref)
                was_fresh = cached is not None

                try:
                    price = BrickSidecar.get_price(ref)
                except Exception:
                    price = None

                if price is not None:
                    priced += 1
                    if not was_fresh:
                        fetched += 1
                else:
                    missing += 1

                # Only pause when we actually hit the network, so re-runs over an
                # already-cached collection stay fast.
                if not was_fresh:
                    self.socket.sleep(0.2)

            self.complete(
                message=(
                    '{priced} set(s) now have a value ({fetched} newly fetched); '
                    '{missing} had none available.'
                ).format(priced=priced, fetched=fetched, missing=missing),
            )

    # Update the progress auto-incrementing
    def auto_progress(
        self,
        /,
        *,
        message: str | None = None,
        increment_total=False,
    ) -> None:
        # Auto-increment
        self.progress_count += 1

        if increment_total:
            self.progress_total += 1

        self.progress(message=message)

    # Send a complete
    def complete(self, /, **data: Any) -> None:
        self.emit('COMPLETE', data)

        # Close any dangling connection
        sql_close()

    # Socket is connected
    def connected(self, /) -> Tuple[str, int]:
        # Get detailed connection info for debugging
        try:
            sid = request.sid  # type: ignore
            transport = request.environ.get('HTTP_UPGRADE', 'polling')
            user_agent = request.headers.get('User-Agent', 'unknown')
            remote_addr = request.remote_addr

            # Check if it's likely a mobile device
            is_mobile = any(x in user_agent.lower() for x in ['iphone', 'ipad', 'android', 'mobile'])

            logger.info(
                f'Socket CONNECTED: sid={sid}, transport={transport}, '
                f'ip={remote_addr}, mobile={is_mobile}, ua={user_agent[:80]}...'
            )
        except Exception as e:
            logger.warning(f'Socket connected but failed to get details: {e}')

        return '', 301

    # Socket is disconnected
    def disconnected(self, /) -> None:
        try:
            sid = request.sid  # type: ignore
            logger.info(f'Socket DISCONNECTED: sid={sid}')
        except Exception as e:
            logger.info(f'Socket disconnected (sid unavailable): {e}')

    # Emit a message through the socket
    def emit(self, name: str, *arg, all=False) -> None:
        # Emit to all sockets
        if all:
            to = None
        else:
            # Grab the request SID
            # This keeps message isolated between clients (and tabs!)
            try:
                to = request.sid  # type: ignore
            except Exception:
                logger.debug('Unable to load request.sid')
                to = None

            logger.debug('Socket: {name}={args} (to: {to})'.format(
                name=name,
                args=arg,
                to=to,
            ))

        self.socket.emit(
            MESSAGES[name],
            *arg,
            namespace=self.namespace,
            to=to,
        )

    # Send a failed
    def fail(self, /, **data: Any) -> None:
        self.emit('FAIL', data)

        # Close any dangling connection
        sql_close()

    # Update the progress
    def progress(self, /, *, message: str | None = None) -> None:
        # Save the las message
        if message is not None:
            self.progress_message = message

        # Prepare data
        data: dict[str, Any] = {
            'message': self.progress_message,
            'count': self.progress_count,
            'total': self.progress_total,
        }

        self.emit('PROGRESS', data)

    # Update the progress total only
    def update_total(self, total: int, /, *, add: bool = False) -> None:
        if add:
            self.progress_total += total
        else:
            self.progress_total = total

    # Update the total
    def total_progress(self, total: int, /, *, add: bool = False) -> None:
        self.update_total(total, add=add)

        self.progress()
