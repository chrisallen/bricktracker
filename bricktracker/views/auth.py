from functools import wraps
from typing import Any, Callable

from flask import abort
from flask_login import current_user

from ..exceptions import NotFoundException

# The only custom view decorator that existed before this was
# individual_part.require_individual_parts_write (a feature-flag gate, not
# a permission check) - this follows the same stacking-with-login_required
# shape.


# Restrict a route to admin accounts. Always stack with @login_required
# (checked first here too, defensively, since current_user has no .fields
# when anonymous).
def require_admin(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.fields.is_admin:  # noqa: E501
            abort(403)

        return f(*args, **kwargs)

    return decorated_function


# Restrict a mutating route to the account whose linked Owner is the sole
# owner of the record being touched, or an admin. Zero or multiple assigned
# owners means only an admin may touch it - there's no single obvious owner
# to defer to. `load_record` should be the model's own natural loader
# (e.g. BrickSet().select_specific, IndividualPart().select_by_id) - every
# one of those already joins the owner columns onto the record by default,
# which `owner_list_class.assigned_to()` then reads back off it.
def require_owner_or_admin(
    load_record: Callable[[str], Any],
    owner_list_class,
    /,
    *,
    id_kwarg: str = 'id',
):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(403)

            if current_user.fields.is_admin:
                return f(*args, **kwargs)

            try:
                record = load_record(kwargs[id_kwarg])
            except NotFoundException:
                abort(404)

            assigned = owner_list_class.assigned_to(record)

            if (
                len(assigned) == 1
                and assigned[0] == current_user.fields.owner_id
            ):
                return f(*args, **kwargs)

            abort(403)

        return decorated_function

    return decorator
