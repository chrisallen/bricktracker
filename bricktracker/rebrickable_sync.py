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
            # Exact response shape (top-level set_num vs a nested "set"
            # object) wasn't confirmed from docs alone - handle both.
            set_num = result.get('set_num')

            if not set_num and isinstance(result.get('set'), dict):
                set_num = result['set'].get('set_num')

            if set_num:
                sets.add(set_num)

        # "next" already carries its own query string
        url = data.get('next')
        params = None

    return sets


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
