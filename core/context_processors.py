from .permissions import get_user_role, get_linked_farmer


def user_role(request):
    """Expose user_role and linked_farmer to all templates."""
    if not hasattr(request, 'user') or not request.user.is_authenticated:
        return {'user_role': None, 'linked_farmer': None}
    return {
        'user_role': get_user_role(request.user),
        'linked_farmer': get_linked_farmer(request.user),
    }
