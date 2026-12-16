from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Allow only users with one of the given roles (staff count as ADMIN)."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            u = request.user
            if u.role in roles or ("ADMIN" in roles and u.is_staff):
                return view(request, *args, **kwargs)
            raise PermissionDenied

        return wrapper

    return decorator
