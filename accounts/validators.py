from django.core.exceptions import ValidationError

MIN_LENGTH = 12
MAX_LENGTH = 128


class PasswordRulesValidator:
    """The brief's password rule: 12-128 characters with no whitespace."""

    def validate(self, password, user=None):
        if not MIN_LENGTH <= len(password) <= MAX_LENGTH or any(c.isspace() for c in password):
            raise ValidationError(self.get_help_text(), code="password_rules")

    def get_help_text(self):
        return f"Password must be {MIN_LENGTH}-{MAX_LENGTH} characters with no whitespace."
