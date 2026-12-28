from .services import get_quota_summary


def quota_summary(request):
    """Inject authenticated user's daily quota summary into templates."""
    if not request.user.is_authenticated:
        return {"quota_summary": None}
    return {"quota_summary": get_quota_summary(request.user)}
