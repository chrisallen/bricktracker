"""Thin client for the Brickset API v3 (https://brickset.com/api/v3.asmx).

Confirmed live against the real API (see the v2 plan's "Brickset API v3
- confirmed live" section): responses are plain JSON, reachable via
ordinary HTTP GET/POST with URL/form-encoded parameters - no SOAP
envelope needed despite the .asmx endpoint. Only `get_sets` counts
against the API key's 100-calls/day limit; `get_collection`,
`set_collection`, and `login` do not.
"""
from typing import Any

import httpx

BASE_URL = 'https://brickset.com/api/v3.asmx'


class BricksetError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _call(method: str, **params: Any) -> dict[str, Any]:
    response = httpx.get(f'{BASE_URL}/{method}', params=params, timeout=15.0)
    response.raise_for_status()
    data = response.json()

    if data.get('status') == 'error':
        raise BricksetError(data.get('message', 'Unknown Brickset API error'))

    return data


def login(api_key: str, username: str, password: str) -> str:
    """Exchange a username/password for a userHash. The password is never stored."""
    data = _call('login', apiKey=api_key, username=username, password=password)
    return data['hash']


def check_user_hash(api_key: str, user_hash: str) -> bool:
    try:
        _call('checkUserHash', apiKey=api_key, userHash=user_hash)
        return True
    except BricksetError:
        return False


def get_collection(api_key: str, user_hash: str) -> list[dict[str, Any]]:
    """Pull a user's entire owned+wanted collection in one call - does not
    count against the getSets daily rate limit."""
    data = _call('getCollection', apiKey=api_key, userHash=user_hash)
    return data.get('sets', [])


def set_collection(api_key: str, user_hash: str, set_id: int, **params: Any) -> None:
    """params: own, want, qtyOwned, qtyWanted, notes, rating, flag1..flag8 (see plan)."""
    import json

    _call('setCollection', apiKey=api_key, userHash=user_hash, setID=set_id, params=json.dumps(params))


def get_sets(api_key: str, user_hash: str = '', **params: Any) -> list[dict[str, Any]]:
    """Counts against the API key's 100-calls/day limit - use sparingly,
    e.g. to resolve one set the local catalog doesn't have yet."""
    import json

    data = _call('getSets', apiKey=api_key, userHash=user_hash, params=json.dumps(params))
    return data.get('sets', [])
