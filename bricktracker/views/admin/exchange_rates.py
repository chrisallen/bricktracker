from flask import Blueprint, redirect, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ... import exchange_rates
from ... import task_status
from ...exceptions import ErrorException

admin_exchange_rates_page = Blueprint(
    'admin_exchange_rates',
    __name__,
    url_prefix='/admin/exchange-rates'
)


# Update the cached exchange rates. Shares the 'refresh_exchange_rates'
# task_status lock with the cron-triggered
# /admin/tasks/refresh-exchange-rates endpoint, so a manual click and a
# scheduled run can never overlap.
@admin_exchange_rates_page.route('/update', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def update() -> Response:
    if not task_status.start('refresh_exchange_rates'):
        raise ErrorException('An exchange rates refresh is already running (likely triggered by a scheduled task) - try again shortly')  # noqa: E501

    try:
        exchange_rates.refresh()
        task_status.finish('refresh_exchange_rates')
    except Exception as e:
        task_status.finish('refresh_exchange_rates', error=str(e))
        raise

    return redirect(url_for('admin.admin', open_value=True))
