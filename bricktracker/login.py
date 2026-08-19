import secrets

from flask import Flask
from flask_login import current_user, login_manager

from .config_manager import ConfigManager
from .exceptions import NotFoundException
from .user import BrickUser


# Login manager wrapper
class LoginManager(object):
    def __init__(self, app: Flask, /):
        # BK_AUTHENTICATION_KEY was optional under the old auth system
        # (sessions were never used at all when login was globally
        # disabled). Real accounts always need Flask's session mechanism
        # now, so a missing key gets generated once and persisted, rather
        # than failing every login for a household that never had a
        # reason to set this before.
        key = app.config['AUTHENTICATION_KEY']

        if key == '':
            key = secrets.token_hex()
            ConfigManager()._update_env_file('BK_AUTHENTICATION_KEY', key)
            app.config['AUTHENTICATION_KEY'] = key

        app.secret_key = key

        manager = login_manager.LoginManager()
        manager.login_view = 'login.login'  # type: ignore
        manager.init_app(app)

        # Real per-account lookup, replacing the old single hardcoded
        # 'admin' user. Returning None (rather than raising) on a missing
        # id is Flask-Login's contract for an invalid/stale session.
        @manager.user_loader
        def user_loader(user_id: str) -> BrickUser | None:
            try:
                return BrickUser().select_specific(user_id)
            except NotFoundException:
                return None

    # Tells whether the user is authenticated
    @staticmethod
    def is_authenticated() -> bool:
        return current_user.is_authenticated

    # Tells whether authentication is enabled. Real accounts are always
    # required now (no more "no password configured" global bypass) - kept
    # for template compatibility (base.html gates the auth status badge on
    # this), always on.
    @staticmethod
    def is_enabled() -> bool:
        return True

    # Tells whether we need the user authenticated
    @staticmethod
    def is_not_authenticated() -> bool:
        return not current_user.is_authenticated
