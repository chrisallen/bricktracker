import os

from flask import Blueprint, current_app, redirect, render_template, request, send_from_directory  # noqa: E501
from flask_login import login_required

from .exceptions import exception_handler
from ..configuration_list import BrickConfigurationList
from ..exceptions import ConfigurationMissingException, DownloadException, ErrorException, NotFoundException  # noqa: E501
from ..rebrickable_search import search_sets, SEARCH_PAGE_SIZE
from ..rebrickable_thumbnail import ensure_thumbnail
from ..set_list import BrickSetList
from ..wish import BrickWish

rebrickable_search_page = Blueprint(
    'rebrickable_search',
    __name__,
    url_prefix='/rebrickable',
)


# Search Rebrickable's set catalog by keyword, for the Add Set and
# Wishlist pages' name-search step. GET-triggerable, but still gated on
# login: unlike this app's other unauthenticated GET fragment routes (e.g.
# set.bags_tables), this one proxies every request to Rebrickable's
# rate/quota-limited API rather than only reading local data.
@rebrickable_search_page.route('/search-sets', methods=['GET'])
@login_required
@exception_handler(__file__)
def search() -> str:
    q = request.args.get('q', '').strip()
    mode = request.args.get('mode', 'add')
    theme_id_raw = request.args.get('theme_id', '').strip()
    year_raw = request.args.get('year', '').strip()

    try:
        page = max(int(request.args.get('page', 1)), 1)
    except ValueError:
        page = 1

    try:
        theme_id = int(theme_id_raw) if theme_id_raw != '' else None
    except ValueError:
        theme_id = None

    try:
        year = int(year_raw) if year_raw != '' else None
    except ValueError:
        year = None

    if q == '' and theme_id is None and year is None:
        return render_template(
            'rebrickable/search_results.html',
            q=q,
            mode=mode,
            results=None,
        )

    try:
        BrickConfigurationList.error_unless_is_set('REBRICKABLE_API_KEY')
    except ConfigurationMissingException as e:
        return render_template(
            'rebrickable/search_results.html',
            q=q,
            mode=mode,
            config_error=str(e),
        )

    try:
        data = search_sets(q, page, theme_id=theme_id, year=year)
    except (NotFoundException, ErrorException) as e:
        return render_template(
            'rebrickable/search_results.html',
            q=q,
            mode=mode,
            error=str(e),
        )

    # Annotate each result with a duplicate warning, as applicable to the mode
    results = []

    for item in data.get('results', []):
        set_number = str(item['set_num'])
        already_owned = 0
        already_wished = False

        if mode in ('add', 'discover'):
            already_owned = BrickSetList.count_by_set(set_number)

        if mode in ('wish', 'discover'):
            try:
                BrickWish().select_specific(set_number)
                already_wished = True
            except NotFoundException:
                pass

        results.append({
            **item,
            'already_owned': already_owned,
            'already_wished': already_wished,
        })

    count = data.get('count', 0)
    total_pages = (
        (count + SEARCH_PAGE_SIZE - 1) // SEARCH_PAGE_SIZE
        if count > 0
        else 1
    )
    page = min(page, total_pages)

    return render_template(
        'rebrickable/search_results.html',
        q=q,
        mode=mode,
        results=results,
        page=page,
        total_pages=total_pages,
        has_prev=page > 1,
        has_next=page < total_pages,
    )


# A small cached, resized copy of a set's Rebrickable image, for the
# search results grid. Falls back to the nil placeholder on any failure
# rather than breaking the grid over a single set's image. Same login
# gating rationale as /search-sets: this proxies to Rebrickable on a
# cache miss, not just a local-data read.
@rebrickable_search_page.route('/thumbnail/<set_num>', methods=['GET'])
@login_required
def thumbnail(*, set_num: str):
    try:
        path = ensure_thumbnail(set_num)
    except (NotFoundException, ErrorException, DownloadException):
        return redirect(current_app.config['REBRICKABLE_IMAGE_NIL'])

    directory, filename = os.path.split(path)
    response = send_from_directory(directory, filename)
    response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'

    return response
