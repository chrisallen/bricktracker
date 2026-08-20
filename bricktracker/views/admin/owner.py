import os

from flask import (
    Blueprint,
    current_app,
    redirect,
    request,
    render_template,
    url_for,
)
from flask_login import login_required
from werkzeug.wrappers.response import Response

from ..auth import require_admin
from ..exceptions import exception_handler
from ..upload import upload_helper
from ...reload import reload
from ...set_owner import BrickSetOwner

admin_owner_page = Blueprint(
    'admin_owner',
    __name__,
    url_prefix='/admin/owner'
)


# Add a metadata owner
@admin_owner_page.route('/add', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='owner_error',
    open_owner=True
)
def add() -> Response:
    BrickSetOwner().from_form(request.form).insert()

    reload()

    return redirect(url_for('admin.admin', open_owner=True))


# Delete the metadata owner
@admin_owner_page.route('<id>/delete', methods=['GET'])
@login_required
@require_admin
@exception_handler(__file__)
def delete(*, id: str) -> str:
    return render_template(
        'admin.html',
        delete_owner=True,
        owner=BrickSetOwner().select_specific(id),
        error=request.args.get('owner_error')
    )


# Actually delete the metadata owner
@admin_owner_page.route('<id>/delete', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin_owner.delete',
    error_name='owner_error'
)
def do_delete(*, id: str) -> Response:
    owner = BrickSetOwner().select_specific(id)
    avatar_path = owner.avatar_path() if owner.fields.avatar else None

    # delete() can fail (e.g. FOREIGN KEY constraint if a user account is
    # still linked to this owner) - only remove the avatar file once the
    # row is actually gone, so a failed delete doesn't also lose the file.
    owner.delete()

    if avatar_path and os.path.isfile(avatar_path):
        os.remove(avatar_path)

    reload()

    return redirect(url_for('admin.admin', open_owner=True))


# Rename the metadata owner
@admin_owner_page.route('<id>/rename', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='owner_error',
    open_owner=True
)
def rename(*, id: str) -> Response:
    owner = BrickSetOwner().select_specific(id)
    owner.from_form(request.form).rename()

    reload()

    return redirect(url_for('admin.admin', open_owner=True))


# Upload the owner's avatar
@admin_owner_page.route('<id>/avatar', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='owner_error',
    open_owner=True
)
def upload_avatar(*, id: str) -> Response:
    file = upload_helper(
        'avatar',
        'admin.admin',
        extensions=current_app.config['AVATAR_ALLOWED_EXTENSIONS'],
    )

    if isinstance(file, Response):
        return file

    owner = BrickSetOwner().select_specific(id)
    owner.save_avatar(file)  # type: ignore

    reload()

    return redirect(url_for('admin.admin', open_owner=True))


# Remove the owner's avatar
@admin_owner_page.route('<id>/avatar/delete', methods=['POST'])
@login_required
@require_admin
@exception_handler(
    __file__,
    post_redirect='admin.admin',
    error_name='owner_error',
    open_owner=True
)
def delete_avatar(*, id: str) -> Response:
    owner = BrickSetOwner().select_specific(id)
    owner.delete_avatar()

    reload()

    return redirect(url_for('admin.admin', open_owner=True))
