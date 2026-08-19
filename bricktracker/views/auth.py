from functools import wraps

from flask import abort
from flask_login import current_user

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
