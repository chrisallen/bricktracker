from flask import redirect, Blueprint, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ...rebrickable_catalog import download_and_import

admin_rebrickable_catalog_page = Blueprint(
    'admin_rebrickable_catalog',
    __name__,
    url_prefix='/admin/rebrickable-catalog',
)


# Update the local Rebrickable catalog (download + re-import)
@admin_rebrickable_catalog_page.route('/update', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def update() -> Response:
    download_and_import()

    return redirect(url_for('admin.admin', open_catalog=True))
