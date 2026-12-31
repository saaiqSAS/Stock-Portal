from .branding import brand_context

def portal_brand(request): return brand_context(request)

def portal_identity(request):
    user = getattr(request, "user", None)
    return {"portal_role": "admin" if getattr(user, "is_superuser", False) else "stock", "portal_role_display": "Administrator" if getattr(user, "is_superuser", False) else "Stock user", "portal_is_admin": getattr(user, "is_superuser", False), "portal_sidebar_role_display": "Stock Portal"}
