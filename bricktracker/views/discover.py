from flask import Blueprint, current_app, render_template
from flask_login import login_required

from .exceptions import exception_handler
from ..configuration_list import BrickConfigurationList
from ..rebrickable_search import year_options
from ..set_list import set_metadata_lists
from ..set_status_list import BrickSetStatusList
from ..socket import MESSAGES
from ..theme_list import BrickThemeList

discover_page = Blueprint('discover', __name__, url_prefix='/discover')


# Discover Sets - browse-without-searching, reusing Feature 1's shared
# search widget with an empty keyword (theme and/or year still required,
# same guard as the Add Set / Wishlist search already has).
@discover_page.route('/', methods=['GET'])
@login_required
@exception_handler(__file__)
def discover() -> str:
    BrickConfigurationList.error_unless_is_set('REBRICKABLE_API_KEY')

    return render_template(
        'discover.html',
        path=current_app.config['SOCKET_PATH'],
        namespace=current_app.config['SOCKET_NAMESPACE'],
        messages=MESSAGES,
        brickset_statuses=BrickSetStatusList.list(all=True),
        themes=BrickThemeList().sorted_list(),
        years=year_options(),
        **set_metadata_lists()
    )
