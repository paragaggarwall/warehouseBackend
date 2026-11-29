from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import ASCIIUsernameValidator
from rest_framework import serializers

from accounts.models import Role, User

# Admins can hand out only these roles.
ASSIGNABLE_ROLES = [Role.AUDITOR, Role.TECHNICIAN]


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer):
    """The public shape of a user. The password hash is never listed here."""

    class Meta:
        model = User
        fields = ["id", "username", "role"]


class ManagedUserSerializer(serializers.ModelSerializer):
    """What an admin sees in user administration."""

    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "date_joined"]


class NewPasswordField(serializers.CharField):
    """Applies AUTH_PASSWORD_VALIDATORS. Spaces are rejected, not silently trimmed."""

    def __init__(self, **kwargs):
        super().__init__(
            write_only=True, trim_whitespace=False, validators=[validate_password], **kwargs
        )


class RoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES)


class SetPasswordSerializer(serializers.Serializer):
    password = NewPasswordField()


class CreateUserSerializer(RoleSerializer):
    username = serializers.CharField(
        min_length=3, max_length=150, validators=[ASCIIUsernameValidator()]
    )
    password = NewPasswordField()
