"""Account rules. Views call these functions."""
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from accounts.models import Role, User
from config.exceptions import Conflict


def list_users():
    return User.objects.order_by("username")


def create_user(*, username, password, role):
    try:
        with transaction.atomic():
            return User.objects.create_user(username=username, password=password, role=role)
    except IntegrityError:
        # Includes names that differ only by case, and names of removed users.
        raise Conflict({"username": ["This username is already taken."]}) from None


def _get_active_user(user_id):
    user = get_object_or_404(User, pk=user_id)
    if not user.is_active:
        raise Conflict({"detail": "This user's access has been removed."})
    return user


def _reject_admin(user):
    # Admins cannot be demoted or removed here, so the app can never lose its last admin.
    if user.role == Role.ADMIN:
        raise Conflict({"detail": "Admin accounts cannot be changed or removed here."})


def change_role(user_id, *, role):
    user = _get_active_user(user_id)
    _reject_admin(user)
    user.role = role
    user.save(update_fields=["role"])
    return user


def set_password(user_id, *, password):
    """Allowed for any active user, including admins. Ends all of that user's sessions."""
    user = _get_active_user(user_id)
    with transaction.atomic():
        user.set_password(password)
        user.save(update_fields=["password"])
        user.auth_token_set.all().delete()


def deactivate_user(user_id):
    """Remove access but keep the row, so pallet history still shows who moved stock."""
    user = _get_active_user(user_id)
    _reject_admin(user)
    with transaction.atomic():
        user.is_active = False
        user.save(update_fields=["is_active"])
        user.auth_token_set.all().delete()
    return user
