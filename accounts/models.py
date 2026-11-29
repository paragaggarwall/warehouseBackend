from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    AUDITOR = "auditor", "Auditor"
    TECHNICIAN = "technician", "Technician"


class User(AbstractUser):
    """Django's standard user (username, password hash, is_active) plus one role."""

    # No default on purpose: every account must be given a role explicitly.
    role = models.CharField(max_length=16, choices=Role.choices)

    REQUIRED_FIELDS = ["role"]

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="user_role_valid"
            ),
            # "Asha" and "asha" cannot both exist.
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
        ]
