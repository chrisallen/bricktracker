from flask import Blueprint, abort, jsonify, redirect, request, render_template, url_for  # noqa: E501
from flask_login import current_user, login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ...exceptions import ErrorException, NotFoundException
from ...reload import reload
from ...set_owner import BrickSetOwner
from ...user import BrickUser
from ...user_list import BrickUserList

admin_user_page = Blueprint('admin_user', __name__, url_prefix='/admin/user')


# Add a household member account. Initial password is set by the admin, so
# the new account is forced to change it on first login.
@admin_user_page.route('/add', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='user_error',
    open_user=True,
)
def add() -> Response:
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')

    if username == '' or password == '':
        raise ErrorException('Username and password cannot be empty')

    # Checked up front (rather than only relying on the UNIQUE constraint)
    # so a duplicate username can never leave behind an orphaned Owner tag
    # from the insert below - creating the owner and creating the user are
    # two separate statements, not one atomic transaction.
    try:
        BrickUser().select_by_username(username)
        raise ErrorException('A user named "{username}" already exists'.format(  # noqa: E501
            username=username,
        ))
    except NotFoundException:
        pass

    # Auto-create and link a matching Owner tag, so ownership-scoped
    # permissions have something to point at immediately.
    owner = BrickSetOwner()
    owner.fields.name = username
    owner.insert()

    try:
        user = BrickUser()
        user.fields.username = username
        user.fields.is_admin = request.form.get('is_admin') == 'on'
        user.fields.owner_id = owner.fields.id
        user.fields.must_change_password = True
        user.set_password(password)
        user.insert()
    except Exception:
        # Don't leave an orphaned Owner tag behind if the user insert
        # itself fails for some other reason.
        owner.delete()
        raise

    reload()

    return redirect(url_for('admin.admin', open_user=True))


# Delete confirmation
@admin_user_page.route('<id>/delete', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def delete(*, id: str) -> str:
    return render_template(
        'admin.html',
        delete_user=True,
        user=BrickUser().select_specific(id),
        user_error=request.args.get('user_error'),
    )


# Actually delete the account
@admin_user_page.route('<id>/delete', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin_user.delete',
    error_name='user_error',
)
def do_delete(*, id: str) -> Response:
    user = BrickUser().select_specific(id)

    if user.fields.id == current_user.fields.id:
        raise ErrorException('You cannot delete your own account')

    if user.fields.is_admin and BrickUserList.count_admins() <= 1:
        raise ErrorException('Cannot delete the last remaining admin account')

    user.delete()

    reload()

    return redirect(url_for('admin.admin', open_user=True))


# Change a field (username or is_admin) - not password or owner_id linkage,
# which get their own dedicated handling (hashing; and owner is set once at
# creation, not casually re-pointed).
@admin_user_page.route('/<id>/field/<name>', methods=['POST'])
@login_required
@require_admin
@exception_handler(__file__, json=True)
def update_field(*, id: str, name: str) -> Response:
    if name not in ('username', 'is_admin'):
        abort(404)

    user = BrickUser().select_specific(id)
    value = request.json.get('value') if request.json else None

    if name == 'is_admin':
        value = value in (True, 'true', 'on', '1', 1)

        if not value and user.fields.id == current_user.fields.id:
            raise ErrorException('You cannot remove your own admin rights')

        if (
            user.fields.is_admin
            and not value
            and BrickUserList.count_admins() <= 1
        ):
            raise ErrorException('Cannot remove the last remaining admin account')  # noqa: E501

    user.update_field(name, value=value)

    reload()

    return jsonify({'value': value})


# Reset a user's password (admin-initiated) - forces a change on next login
@admin_user_page.route('/<id>/reset_password', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='user_error',
    open_user=True,
)
def reset_password(*, id: str) -> Response:
    password = request.form.get('password', '')

    if password == '':
        raise ErrorException('Password cannot be empty')

    user = BrickUser().select_specific(id)
    user.set_password(password)
    user.update_field('password_hash', value=user.fields.password_hash)
    user.update_field('must_change_password', value=True)

    return redirect(url_for('admin.admin', open_user=True))
