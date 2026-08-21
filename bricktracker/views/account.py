from flask import Blueprint, current_app, redirect, render_template, request, url_for  # noqa: E501
from flask_login import current_user, login_required
from werkzeug.wrappers.response import Response

from .exceptions import exception_handler
from ..exceptions import ErrorException
from ..socket import MESSAGES
from ..user import BrickUser
from .. import rebrickable_sync

account_page = Blueprint(
    'account',
    __name__,
    url_prefix='/account'
)


# My Account - self-service settings for whoever is logged in
@account_page.route('/', methods=['GET'])
@login_required
@exception_handler(__file__)
def account() -> str:
    return render_template(
        'account.html',
        error=request.args.get('error'),
        info=request.args.get('info'),
        path=current_app.config['SOCKET_PATH'],
        namespace=current_app.config['SOCKET_NAMESPACE'],
        messages=MESSAGES,
    )


# Exchange Rebrickable account credentials for a user token, once - the
# password itself is never persisted, only the resulting token is.
@account_page.route('/rebrickable/connect', methods=['POST'])
@login_required
@exception_handler(__file__, post_redirect='account.account')
def connect_rebrickable() -> Response:
    username = request.form.get('username', '')
    password = request.form.get('password', '')

    if not username or not password:
        raise ErrorException('Username and password are required')

    token = rebrickable_sync.request_user_token(username, password)

    user: BrickUser = current_user  # type: ignore[assignment]

    # Try to auto-fill the two Set List ids by matching their names -
    # only when the match is unambiguous (exactly one list named "Owned"
    # or "Wishlist"), and only when the field is still empty, so
    # reconnecting never silently overwrites a deliberate manual entry.
    try:
        set_lists = rebrickable_sync.get_user_set_lists(token)
    except Exception:
        set_lists = []

    detected = []

    if not user.fields.rebrickable_owned_set_list_id:
        owned_id = rebrickable_sync.find_unique_list_id_by_name(
            set_lists, 'Owned',
        )
        if owned_id:
            user.update_field(
                'rebrickable_owned_set_list_id', value=owned_id,
            )
            detected.append('owned sets')

    if not user.fields.rebrickable_wishlist_list_id:
        wishlist_id = rebrickable_sync.find_unique_list_id_by_name(
            set_lists, 'Wishlist',
        )
        if wishlist_id:
            user.update_field(
                'rebrickable_wishlist_list_id', value=wishlist_id,
            )
            detected.append('wishlist')

    # If a list id is now configured, validate the token actually works
    # end-to-end with one cheap real call, rather than declaring success
    # on credentials that turn out not to work for syncing.
    list_id = (
        user.fields.rebrickable_owned_set_list_id
        or user.fields.rebrickable_wishlist_list_id
    )

    if list_id:
        rebrickable_sync.get_set_list_sets(token, list_id)

    user.update_field('rebrickable_user_token', value=token)

    info = None

    if detected:
        info = 'Auto-detected your {lists} Set List{plural} by name.'.format(  # noqa: E501
            lists=' and '.join(detected),
            plural='s' if len(detected) > 1 else '',
        )
    elif not (
        user.fields.rebrickable_owned_set_list_id
        or user.fields.rebrickable_wishlist_list_id
    ):
        info = 'Could not auto-detect your Set Lists by name - enter the ids below manually.'  # noqa: E501

    return redirect(url_for('account.account', info=info))


# Disconnect - clears the stored token (e.g. to reconnect a different
# account, or stop syncing without deleting anything already synced)
@account_page.route('/rebrickable/disconnect', methods=['POST'])
@login_required
@exception_handler(__file__, post_redirect='account.account')
def disconnect_rebrickable() -> Response:
    user: BrickUser = current_user  # type: ignore[assignment]
    user.update_field('rebrickable_user_token', value='')

    return redirect(url_for('account.account'))


# Set/update this user's own two Rebrickable Set List ids
@account_page.route('/rebrickable/list-ids', methods=['POST'])
@login_required
@exception_handler(__file__, post_redirect='account.account')
def update_rebrickable_list_ids() -> Response:
    user: BrickUser = current_user  # type: ignore[assignment]

    owned_set_list_id = request.form.get('owned_set_list_id', '').strip()
    wishlist_list_id = request.form.get('wishlist_list_id', '').strip()

    user.update_field(
        'rebrickable_owned_set_list_id', value=owned_set_list_id,
    )
    user.update_field(
        'rebrickable_wishlist_list_id', value=wishlist_list_id,
    )

    return redirect(url_for('account.account'))
