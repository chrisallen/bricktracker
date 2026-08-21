import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from flask import current_app
import requests

from .configuration_list import BrickConfigurationList
from .exceptions import ErrorException
from .sql import BrickSQL

logger = logging.getLogger(__name__)

REBRICKABLE_API_BASE = 'https://rebrickable.com/api/v3'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _headers() -> dict:
    return {
        'Authorization': 'key {key}'.format(
            key=current_app.config['REBRICKABLE_API_KEY'],
        ),
    }


# Exchange Rebrickable account credentials for a user token. The password
# only ever lives in memory for the duration of this one call - it is
# never logged or persisted, only the resulting token is.
def request_user_token(username: str, password: str, /) -> str:
    try:
        response = requests.post(
            '{base}/users/_token/'.format(base=REBRICKABLE_API_BASE),
            headers=_headers(),
            data={'username': username, 'password': password},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        raise ErrorException('Could not connect to Rebrickable: {error}'.format(  # noqa: E501
            error=e,
        ))

    token = data.get('user_token')

    if not token:
        raise ErrorException('Rebrickable did not return a user token')

    return token


# Every set_num currently in a Set List, following pagination. This is the
# "verify live state before writing" step - local sync-state records are
# never trusted alone, since the list may have been edited manually on
# Rebrickable's own site since the last sync.
def get_set_list_sets(user_token: str, list_id: str, /) -> set:
    sets: set = set()
    url = '{base}/users/{token}/setlists/{list_id}/sets/'.format(
        base=REBRICKABLE_API_BASE,
        token=user_token,
        list_id=list_id,
    )
    params = {'page_size': 1000}

    while url:
        try:
            response = requests.get(
                url,
                headers=_headers(),
                params=params,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as e:
            raise ErrorException('Could not read Rebrickable Set List {list_id}: {error}'.format(  # noqa: E501
                list_id=list_id,
                error=e,
            ))

        for result in data.get('results', []):
            # Confirmed live against a real account: set_num is nested
            # under a "set" object, not top-level - the top-level check
            # is kept as a harmless fallback in case that ever changes.
            set_num = result.get('set_num')

            if not set_num and isinstance(result.get('set'), dict):
                set_num = result['set'].get('set_num')

            if set_num:
                sets.add(set_num)

        # "next" already carries its own query string
        url = data.get('next')
        params = None

    return sets


# Every Set List a user has (id + name), for auto-matching the "Owned"/
# "Wishlist" list ids by name right after connecting, so they don't have
# to be found manually in each list's URL. Confirmed live against a real
# account: each result has top-level "id" and "name" fields.
def get_user_set_lists(user_token: str, /) -> list:
    lists: list = []
    url = '{base}/users/{token}/setlists/'.format(
        base=REBRICKABLE_API_BASE,
        token=user_token,
    )
    params = {'page_size': 100}

    while url:
        try:
            response = requests.get(
                url,
                headers=_headers(),
                params=params,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as e:
            raise ErrorException('Could not read your Rebrickable Set Lists: {error}'.format(  # noqa: E501
                error=e,
            ))

        for result in data.get('results', []):
            list_id = result.get('id')
            name = result.get('name')

            if list_id is not None and name:
                lists.append({'id': str(list_id), 'name': name})

        url = data.get('next')
        params = None

    return lists


# The id of the one Set List named `name` (case-insensitive, exact match),
# or None if there isn't exactly one match. Zero matches or several
# same-named lists are both treated as "ambiguous, let the user enter the
# id manually" rather than guessing.
def find_unique_list_id_by_name(set_lists: list, name: str, /) -> str:
    matches = [
        entry['id'] for entry in set_lists
        if entry['name'].strip().lower() == name.strip().lower()
    ]

    return matches[0] if len(matches) == 1 else None


# Add one set to a Set List
def add_set_to_list(user_token: str, list_id: str, set_num: str, /) -> None:
    try:
        response = requests.post(
            '{base}/users/{token}/setlists/{list_id}/sets/'.format(
                base=REBRICKABLE_API_BASE,
                token=user_token,
                list_id=list_id,
            ),
            headers=_headers(),
            data={'set_num': set_num},
            timeout=15,
        )
        response.raise_for_status()
    except Exception as e:
        raise ErrorException('Could not add {set_num} to Rebrickable Set List {list_id}: {error}'.format(  # noqa: E501
            set_num=set_num,
            list_id=list_id,
            error=e,
        ))


# Record a sync attempt's outcome for one item of one user's account
# (kind: 'owned_set' | 'wishlist', reference: a set number). error=None
# means success.
def record_sync_state(
    user_id: str,
    kind: str,
    reference: str,
    /,
    *,
    error: str = None,
) -> None:
    now = _now()

    BrickSQL().execute_and_commit(
        'rebrickable_sync/upsert',
        parameters={
            'id': str(uuid.uuid4()),
            'user_id': user_id,
            'kind': kind,
            'reference': reference,
            'last_synced_at': None if error else now,
            'last_attempt_at': now,
            'last_error': error,
        },
    )


# Sync one user's owned sets + wishlist to their own Rebrickable Set
# Lists. Shared by the socket-triggered (browser, My Account page) path
# and the headless cron-triggered path, so the "diff live state, add
# what's missing, record sync state" logic only lives once. Raises
# ErrorException on a pre-flight problem (not connected, no owner tag, no
# list configured) - callers decide how to surface that per context (a
# single self.fail() for one user, or one entry in an aggregate result
# for run_sync_all_users()). on_progress(message), when given, is called
# once per set; on_total(count), when given, is called once with the
# total number of sets to check, before that loop starts, so a caller
# with a progress bar (the socket handler) can size it upfront the same
# way the original inline code did. dry_run still performs the live
# GET/diff (that's the whole point) but skips writing anything - what
# would be added is reported under 'would_add' instead of being added.
def run_sync_for_user(
    user: Any,
    /,
    *,
    on_progress: Optional[Callable[[str], None]] = None,
    on_total: Optional[Callable[[int], None]] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    BrickConfigurationList.error_unless_is_set('REBRICKABLE_API_KEY')

    owner_id = user.fields.owner_id

    if not owner_id:
        raise ErrorException('Your account is not linked to an Owner tag')

    if not user.fields.rebrickable_user_token:
        raise ErrorException('Rebrickable account not connected')

    if (
        not user.fields.rebrickable_owned_set_list_id
        and not user.fields.rebrickable_wishlist_list_id
    ):
        raise ErrorException('No Rebrickable Set List configured')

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

    # (kind, list_id, local set numbers to make sure are present) - a kind
    # is skipped entirely if this user hasn't configured a list id for it,
    # rather than failing the whole sync.
    targets = [
        ('owned_set', user.fields.rebrickable_owned_set_list_id, owned_sets),  # noqa: E501
        ('wishlist', user.fields.rebrickable_wishlist_list_id, wishlist_sets),  # noqa: E501
    ]
    targets = [
        (kind, list_id, sets)
        for kind, list_id, sets in targets
        if list_id
    ]

    if on_total:
        on_total(sum(len(sets) for _, _, sets in targets))

    added = {'owned_set': 0, 'wishlist': 0}
    already_present = {'owned_set': 0, 'wishlist': 0}
    would_add: dict[str, list] = {'owned_set': [], 'wishlist': []}
    failed: list[dict[str, str]] = []

    for kind, list_id, local_sets in targets:
        # Always verify live Rebrickable-side state before writing - the
        # user may have edited the list manually since the last sync, so
        # locally-cached sync state is never trusted alone.
        try:
            live_sets = get_set_list_sets(user_token, list_id)
        except Exception as e:
            for set_number in local_sets:
                failed.append({
                    'kind': kind, 'set': set_number, 'error': str(e),
                })
                if not dry_run:
                    record_sync_state(
                        user.fields.id, kind, set_number, error=str(e),
                    )
            continue

        for set_number in local_sets:
            if on_progress:
                on_progress('Syncing {set} ({kind})'.format(
                    set=set_number,
                    kind=kind,
                ))

            if set_number in live_sets:
                already_present[kind] += 1
                if not dry_run:
                    record_sync_state(user.fields.id, kind, set_number)
                continue

            if dry_run:
                would_add[kind].append(set_number)
                continue

            try:
                add_set_to_list(user_token, list_id, set_number)
                added[kind] += 1
                record_sync_state(user.fields.id, kind, set_number)
            except Exception as e:
                failed.append({
                    'kind': kind, 'set': set_number, 'error': str(e),
                })
                record_sync_state(
                    user.fields.id, kind, set_number, error=str(e),
                )

            # A courtesy delay between writes, matching the rebrick
            # library's own internal pacing - no per-request delay config
            # exists for this app-to-Rebrickable direction. time.sleep()
            # is cooperative here since the app monkey-patches gevent
            # globally at startup.
            time.sleep(1.1)

    return {
        'added': added,
        'already_present': already_present,
        'would_add': would_add,
        'failed': failed,
    }


# Sync every user with a connected Rebrickable account, one after
# another, aggregating a per-username result. Used by the cron-triggered
# HTTP task, which has no single logged-in user to scope to - one call
# covers the whole household.
def run_sync_all_users(
    *,
    on_progress: Optional[Callable[[str], None]] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    from .user_list import BrickUserList

    users = BrickUserList().with_rebrickable_token().records

    results: dict[str, Any] = {}

    for user in users:
        if on_progress:
            on_progress('Syncing Rebrickable for {username}'.format(
                username=user.fields.username,
            ))

        try:
            results[user.fields.username] = run_sync_for_user(
                user, on_progress=on_progress, dry_run=dry_run,
            )
        except Exception as e:
            results[user.fields.username] = {'error': str(e)}

    return results
