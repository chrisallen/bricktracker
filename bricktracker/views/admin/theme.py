from flask import Blueprint, redirect, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ... import task_status
from ...exceptions import ErrorException
from ...theme_list import BrickThemeList

admin_theme_page = Blueprint(
    'admin_theme',
    __name__,
    url_prefix='/admin/theme'
)


# Refresh the themes cache
@admin_theme_page.route('/refresh', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def refresh() -> Response:
    BrickThemeList(force=True)

    return redirect(url_for('admin.admin', open_theme=True))


# Update the themes file. Shares the 'refresh_themes' task_status lock
# with the cron-triggered /admin/tasks/refresh-themes endpoint, so a
# manual click and a scheduled run can never overlap.
@admin_theme_page.route('/update', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def update() -> Response:
    if not task_status.start('refresh_themes'):
        raise ErrorException('A themes refresh is already running (likely triggered by a scheduled task) - try again shortly')  # noqa: E501

    try:
        BrickThemeList().update()
        BrickThemeList(force=True)
        task_status.finish('refresh_themes')
    except Exception as e:
        task_status.finish('refresh_themes', error=str(e))
        raise

    return redirect(url_for('admin.admin', open_theme=True))
