from flask import Blueprint, redirect, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ... import task_status
from ...exceptions import ErrorException
from ...retired_list import BrickRetiredList

admin_retired_page = Blueprint(
    'admin_retired',
    __name__,
    url_prefix='/admin/retired'
)


# Refresh the retired sets cache
@admin_retired_page.route('/refresh', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def refresh() -> Response:
    BrickRetiredList(force=True)

    return redirect(url_for('admin.admin', open_retired=True))


# Update the retired sets. Shares the 'refresh_retired_sets' task_status
# lock with the cron-triggered /admin/tasks/refresh-retired-sets endpoint,
# so a manual click and a scheduled run can never overlap.
@admin_retired_page.route('/update', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def update() -> Response:
    if not task_status.start('refresh_retired_sets'):
        raise ErrorException('A retired sets refresh is already running (likely triggered by a scheduled task) - try again shortly')  # noqa: E501

    try:
        BrickRetiredList().update()
        BrickRetiredList(force=True)
        task_status.finish('refresh_retired_sets')
    except Exception as e:
        task_status.finish('refresh_retired_sets', error=str(e))
        raise

    return redirect(url_for('admin.admin', open_retired=True))
