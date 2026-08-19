import json
from typing import Any
from urllib.error import HTTPError

from flask import current_app
from rebrick import lego

from .exceptions import ErrorException

# UI page size for the search picker. Unrelated to REBRICKABLE_PAGE_SIZE,
# which is only used by Rebrickable[T].list()'s "walk every page" bulk-sync
# loops, not a user-facing paginated view.
SEARCH_PAGE_SIZE = 10


# Search Rebrickable's set catalog by keyword
def search_sets(query: str, page: int, /) -> dict[str, Any]:
    try:
        response = lego.get_sets(
            search=query,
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
