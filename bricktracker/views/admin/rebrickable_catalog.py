from flask import redirect, Blueprint, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ... import task_status
from ...exceptions import ErrorException
from ...rebrickable_catalog import download_and_import

admin_rebrickable_catalog_page = Blueprint(
    'admin_rebrickable_catalog',
    __name__,
    url_prefix='/admin/rebrickable-catalog',
)


# Update the local Rebrickable catalog (download + re-import). Shares the
# 'refresh_catalog' task_status lock with the cron-triggered
# /admin/tasks/refresh-catalog endpoint, so a manual click and a scheduled
# run can never overlap regardless of which one started first.
@admin_rebrickable_catalog_page.route('/update', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def update() -> Response:
    if not task_status.start('refresh_catalog'):
        raise ErrorException('A catalog refresh is already running (likely triggered by a scheduled task) - try again shortly')  # noqa: E501

    try:
        download_and_import()
        task_status.finish('refresh_catalog')
    except Exception as e:
        task_status.finish('refresh_catalog', error=str(e))
        raise

    return redirect(url_for('admin.admin', open_catalog=True))
