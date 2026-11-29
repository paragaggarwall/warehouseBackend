"""Role checks that run on the server for every request, like Express role middleware."""
from rest_framework.permissions import BasePermission

from accounts.models import Role


class HasRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in self.allowed_roles)


class IsAdmin(HasRole):
    allowed_roles = (Role.ADMIN,)


class CanViewDashboard(HasRole):
    allowed_roles = (Role.AUDITOR, Role.ADMIN)


class CanOperateStock(HasRole):
    allowed_roles = (Role.TECHNICIAN, Role.ADMIN)
