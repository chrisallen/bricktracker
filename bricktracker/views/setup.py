from zoneinfo import available_timezones

from flask import Blueprint, current_app, redirect, render_template, request, url_for  # noqa: E501
from flask_login import login_user
from werkzeug.wrappers.response import Response

from .exceptions import exception_handler
from ..config_manager import ConfigManager
from ..exceptions import ErrorException
from ..set_owner import BrickSetOwner
from ..sql import BrickSQL
from ..user import BrickUser
from ..user_list import BrickUserList

setup_page = Blueprint('setup', __name__, url_prefix='/setup')

# No existing currency list anywhere in this codebase (BK_PURCHASE_CURRENCY
# is a free-text Static Setting) - a short list of common symbols for the
# wizard's dropdown, defaulting to the app's own existing default. Plain "$"
# is ambiguous across USD/NZD/AUD/CAD, so those get their own disambiguated
# symbol (NZ$, A$, C$) rather than all collapsing to the same "$" value.
CURRENCY_OPTIONS = ['€', '£', '$', 'NZ$', 'A$', 'C$', '¥', 'kr', 'CHF']


# First-run setup: create the first (admin) account. Locks itself once any
# user exists, so it can only ever run once - both for a brand new install
# and as the upgrade path from the old single shared-password auth (which
# had no users table at all).
@setup_page.route('/', methods=['GET'])
@exception_handler(__file__)
def setup() -> str | Response:
    # Runs the pending DB migration (adding bricktracker_users, among
    # anything else pending) before checking - this is also how an
    # existing install upgrades from the old single shared-password auth,
    # which had no users table at all, to this feature.
    BrickSQL(failsafe=True).upgrade()

    if BrickUserList.count() > 0:
        return redirect(url_for('login.login'))

    return render_template(
        'setup.html',
        timezones=sorted(available_timezones()),
        currencies=CURRENCY_OPTIONS,
        error=request.args.get('error'),
    )


@setup_page.route('/', methods=['POST'])
@exception_handler(__file__, post_redirect='setup.setup')
def do_setup() -> Response:
    BrickSQL(failsafe=True).upgrade()

    if BrickUserList.count() > 0:
        return redirect(url_for('login.login'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    confirm = request.form.get('confirm', '')
    api_key = request.form.get('api_key', '').strip()
    timezone = request.form.get('timezone', '').strip()
    currency = request.form.get('currency', '').strip()

    if username == '' or password == '':
        raise ErrorException('Username and password cannot be empty')

    if password != confirm:
        raise ErrorException('Passwords must match')

    if timezone not in available_timezones():
        raise ErrorException('Unknown timezone')

    # Auto-create and link an Owner tag matching the new account, so
    # ownership-scoped permissions have something to point at immediately.
    owner = BrickSetOwner()
    owner.fields.name = username
    owner.insert()

    try:
        user = BrickUser()
        user.fields.username = username
        user.fields.is_admin = True
        user.fields.owner_id = owner.fields.id
        user.set_password(password)
        user.insert()
    except Exception:
        # Don't leave an orphaned Owner tag behind if the user insert
        # itself fails - owner creation and user creation are two
        # separate statements, not one atomic transaction.
        owner.delete()
        raise

    # These are normally restart-required Static Settings; the wizard
    # patches the live app config directly (same precedent as
    # admin.telemetry_consent_enable) so the admin who just set them up
    # doesn't need to restart the container to use their own settings.
    config_manager = ConfigManager()
    app = current_app._get_current_object()

    if api_key != '':
        config_manager._update_env_file('BK_REBRICKABLE_API_KEY', api_key)
        app.config['REBRICKABLE_API_KEY'] = api_key

    config_manager._update_env_file('BK_TIMEZONE', timezone)
    app.config['TIMEZONE'] = timezone

    if currency != '':
        config_manager._update_env_file('BK_PURCHASE_CURRENCY', currency)
        app.config['PURCHASE_CURRENCY'] = currency

    login_user(user)

    return redirect(url_for('index.index'))
