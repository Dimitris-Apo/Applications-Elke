from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from functools import wraps

def role_required(role):
    """
    Restrict a view to the users that have the given boolean role property
    """
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not getattr(request.user, role):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator

elke_required = role_required('is_elke')
evaluator_required = role_required('is_evaluator')
