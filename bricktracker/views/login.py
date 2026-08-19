import logging

from flask import (
    Blueprint,
    current_app,
    g,
    redirect,
    render_template,
    request,
    url_for
)
from flask_login import (
    AnonymousUserMixin,
    current_user,
    login_required,
    login_user,
    logout_user
)
from werkzeug.wrappers.response import Response

from .exceptions import exception_handler
from ..exceptions import NotFoundException
from ..user import BrickUser

logger = logging.getLogger(__name__)

login_page = Blueprint('login', __name__)


# Index
@login_page.route('/login', methods=['GET'])
@exception_handler(__file__)
def login() -> str | Response:
    # Do not log in if logged in
    if g.login.is_authenticated():
        return redirect(url_for('index.index'))

    return render_template(
        'login.html',
        next=request.args.get('next'),
        wrong_password=request.args.get('wrong_password'),
    )


# Authenticate the user
@login_page.route('/login', methods=['POST'])
@exception_handler(__file__)
def do_login() -> Response:
    # Security: Does not check if the next url is compromised
    next = request.args.get('next')

    username: str = request.form.get('username', '')
    password: str = request.form.get('password', '')

    try:
        user = BrickUser().select_by_username(username)
    except NotFoundException:
        return redirect(url_for('login.login', wrong_password=True, next=next))  # noqa: E501

    if password == '' or not user.check_password(password):
        return redirect(url_for('login.login', wrong_password=True, next=next))  # noqa: E501

    # Set the user as logged in
    login_user(user)

    # Info
    logger.info('{user}: logged in'.format(
        user=user.fields.username,
    ))

    # Disconnect all sockets
    current_app.config['_SOCKET'].emit('DISCONNECT', all=True)

    if user.fields.must_change_password:
        return redirect(url_for('login.change_password'))

    # Redirect the user
    return redirect(next or url_for('index.index'))


# Force a password change (e.g. after an admin resets it for someone)
@login_page.route('/login/change-password', methods=['GET'])
@login_required
@exception_handler(__file__)
def change_password() -> str:
    return render_template(
        'change_password.html',
        error=request.args.get('error'),
    )


@login_page.route('/login/change-password', methods=['POST'])
@login_required
@exception_handler(__file__)
def do_change_password() -> Response:
    password: str = request.form.get('password', '')
    confirm: str = request.form.get('confirm', '')

    if password == '' or password != confirm:
        return redirect(url_for(
            'login.change_password',
            error='Passwords must match and cannot be empty',
        ))

    user: BrickUser = current_user  # type: ignore[assignment]
    user.set_password(password)
    user.update_field('password_hash', value=user.fields.password_hash)
    user.update_field('must_change_password', value=False)

    return redirect(url_for('index.index'))


# Logout
@login_page.route('/logout', methods=['GET'])
@exception_handler(__file__)
def logout() -> Response:
    if not isinstance(current_user, AnonymousUserMixin):
        username = current_user.fields.username

        logout_user()

        # Info
        logger.info('{user}: logged out'.format(
            user=username,
        ))

    # Disconnect all sockets
    current_app.config['_SOCKET'].emit('DISCONNECT', all=True)

    return redirect(url_for('index.index'))
