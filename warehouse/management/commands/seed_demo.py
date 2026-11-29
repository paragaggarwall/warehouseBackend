import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Role, User
from warehouse.models import Pallet
from warehouse.sample_data import create_sample_history

ACCOUNTS = [
    (Role.ADMIN, "EVAL_ADMIN"),
    (Role.AUDITOR, "EVAL_AUDITOR"),
    (Role.TECHNICIAN, "EVAL_TECHNICIAN"),
]


class Command(BaseCommand):
    help = (
        "Create or update the demo accounts from the EVAL_* variables, and add sample "
        "pallet history if there are no pallets yet. Safe to repeat."
    )

    def handle(self, *args, **options):
        accounts = self._read_accounts()  # validate everything before writing anything
        with transaction.atomic():
            users = {
                role: self._upsert(role, username, password)
                for role, username, password in accounts
            }
            # Only an untouched warehouse gets sample data, so real records are never changed.
            added_history = not Pallet.objects.exists()
            if added_history:
                create_sample_history(users[Role.TECHNICIAN])
        self.stdout.write(self.style.SUCCESS("Demo accounts are ready."))
        self.stdout.write(
            "Added sample pallet history." if added_history else "Pallets exist; left unchanged."
        )

    def _read_accounts(self):
        names = [f"{prefix}_{field}" for _, prefix in ACCOUNTS for field in ("USERNAME", "PASSWORD")]
        missing = [name for name in names if not os.environ.get(name)]
        if missing:
            raise CommandError(f"Missing environment variables: {', '.join(missing)}")

        accounts = []
        for role, prefix in ACCOUNTS:
            username = os.environ[f"{prefix}_USERNAME"]
            password = os.environ[f"{prefix}_PASSWORD"]
            try:
                User._meta.get_field("username").clean(username, None)
                validate_password(password)
            except ValidationError as error:
                # Report the rule that failed, never the password.
                raise CommandError(f"{prefix}_*: {' '.join(error.messages)}") from None
            accounts.append((role, username, password))

        if len({username.lower() for _, username, _ in accounts}) != len(accounts):
            raise CommandError("The three demo usernames must be different.")
        return accounts

    def _upsert(self, role, username, password):
        user = User.objects.filter(username__iexact=username).first()
        is_new = user is None
        user = user or User()
        password_changed = is_new or not user.check_password(password)

        user.username = username
        user.role = role
        user.is_active = True
        if password_changed:
            user.set_password(password)
        user.save()

        # A new password ends old sessions. An unchanged one keeps them across redeploys.
        if password_changed and not is_new:
            user.auth_token_set.all().delete()
        return user
