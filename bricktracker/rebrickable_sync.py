import logging
import uuid
from datetime import datetime, timezone

from flask import current_app
import requests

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
