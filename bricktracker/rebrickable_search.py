import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError

from flask import current_app
from rebrick import lego

from .exceptions import ErrorException

# UI page size for the search picker. Unrelated to REBRICKABLE_PAGE_SIZE,
# which is only used by Rebrickable[T].list()'s "walk every page" bulk-sync
# loops, not a user-facing paginated view.
SEARCH_PAGE_SIZE = 10

# Rebrickable's catalog starts at 1949 (confirmed live via
# get_sets(ordering='year', page_size=1)).
CATALOG_MIN_YEAR = 1949


# Descending year options for the search picker's year dropdown, from a
# couple of years out (covers early set previews already in the catalog)
# down to the earliest LEGO sets on Rebrickable.
def year_options() -> list[int]:
    max_year = datetime.now(timezone.utc).year + 2
    return list(range(max_year, CATALOG_MIN_YEAR - 1, -1))

# Rebrickable's own search does plain substring/token matching with no
# punctuation or synonym awareness - "eve & wall-e" (typed) finds nothing
# against the real set name "EVE & WALL•E", because "&" isn't textually
# the same as "•". Collapsing separator punctuation to spaces before
# sending the query lets the individual words match on their own instead.
_SEPARATOR_PATTERN = re.compile(r'[&\-_.,:/·•]+')


# Normalize separator punctuation into plain word breaks
def normalize_query(query: str, /) -> str:
    normalized = _SEPARATOR_PATTERN.sub(' ', query)
    return ' '.join(normalized.split())


# Search Rebrickable's set catalog by keyword, theme and/or year
def search_sets(
    query: str,
    page: int,
    /,
    *,
    theme_id: int | None = None,
    year: int | None = None,
) -> dict[str, Any]:
    try:
        response = lego.get_sets(
            search=normalize_query(query) if query else None,
            theme_id=theme_id,
            min_year=year,
            max_year=year,
            page=page,
            page_size=SEARCH_PAGE_SIZE,
            api_key=current_app.config['REBRICKABLE_API_KEY'],
        )

        return json.loads(response.read())

    # HTTP errors
    except HTTPError as e:
        raise ErrorException(e)

    # Other errors
    except Exception as e:
        raise ErrorException(e)
