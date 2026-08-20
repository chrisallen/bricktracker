from flask import Blueprint, current_app, redirect, request, url_for
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ...config_manager import ConfigManager
from ...exceptions import ErrorException
from ... import rebrickable_sync

admin_rebrickable_sync_page = Blueprint(
    'admin_rebrickable_sync',
    __name__,
    url_prefix='/admin/rebrickable-sync',
)


# Exchange Rebrickable account credentials for a user token, once - the
# password itself is never persisted, only the resulting token is.
@admin_rebrickable_sync_page.route('/connect', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='rebrickable_sync_error',
    open_rebrickable_sync=True,
)
def connect() -> Response:
    username = request.form.get('username', '')
    password = request.form.get('password', '')

    if not username or not password:
        raise ErrorException('Username and password are required')

    token = rebrickable_sync.request_user_token(username, password)

    current_app.config['REBRICKABLE_USER_TOKEN'] = token

    # If a list id is already configured, validate the token actually
    # works end-to-end with one cheap real call, rather than declaring
    # success on credentials that turn out not to work for syncing.
    list_id = (
        current_app.config.get('REBRICKABLE_OWNED_SET_LIST_ID')
        or current_app.config.get('REBRICKABLE_WISHLIST_LIST_ID')
    )

    if list_id:
        rebrickable_sync.get_set_list_sets(list_id)

    ConfigManager()._update_env_file('BK_REBRICKABLE_USER_TOKEN', token)

    return redirect(url_for('admin.admin', open_rebrickable_sync=True))


# Disconnect - clears the stored token (e.g. to reconnect a different
# account, or stop syncing without deleting anything already synced)
@admin_rebrickable_sync_page.route('/disconnect', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='rebrickable_sync_error',
    open_rebrickable_sync=True,
)
def disconnect() -> Response:
    current_app.config['REBRICKABLE_USER_TOKEN'] = ''
    ConfigManager()._update_env_file('BK_REBRICKABLE_USER_TOKEN', '')

    return redirect(url_for('admin.admin', open_rebrickable_sync=True))
