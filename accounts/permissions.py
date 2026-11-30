from rest_framework.permissions import BasePermission, SAFE_METHODS

def role(user):
    if user.is_superuser or user.groups.filter(name="Admin").exists():
        return "Admin"
    if user.groups.filter(name="Manager").exists():
        return "Manager"
    if user.groups.filter(name="Staff").exists():
        return "Staff"
    return None

class RolePermission(BasePermission):
    """Default deny; each view declares the permitted roles for reads and writes."""
    def has_permission(self, request, view):
        current = role(request.user)
        if not current:
            return False
        if request.method in SAFE_METHODS:
            return current in getattr(view, "read_roles", ("Admin", "Manager", "Staff"))
        roles = getattr(view, "action_roles", {}).get(getattr(view, "action", ""), getattr(view, "write_roles", ("Admin", "Manager")))
        return current in roles

