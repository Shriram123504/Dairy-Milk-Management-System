from functools import wraps
from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def get_user_role(user):
    """Resolve the effective role for an authenticated user."""
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'admin'
    profile = getattr(user, 'profile', None)
    if profile and profile.role:
        return profile.role
    if hasattr(user, 'farmer_profile') and user.farmer_profile is not None:
        return 'farmer'
    return 'staff'


def get_linked_farmer(user):
    """Return the Farmer instance linked to this user, if any."""
    if not user or not user.is_authenticated:
        return None
    try:
        return user.farmer_profile
    except Exception:
        return None


def role_required(*allowed_roles):
    """Restrict a view to users whose effective role is in allowed_roles."""
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            role = get_user_role(request.user)
            if role not in allowed_roles:
                return render(
                    request,
                    'core/403.html',
                    {'user_role': role, 'allowed_roles': allowed_roles},
                    status=403,
                )
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
