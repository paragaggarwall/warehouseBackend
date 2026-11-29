import hashlib
from collections.abc import Mapping

from rest_framework.throttling import SimpleRateThrottle


class LoginRateThrottle(SimpleRateThrottle):
    """Limit login attempts per username.

    Keyed on the username because client IP headers behind a proxy can be spoofed.
    Trade-off: someone can temporarily block another person's login.
    Counts live in process memory, so they reset when the server restarts.
    """

    scope = "login"

    def get_cache_key(self, request, view):
        data = request.data if isinstance(request.data, Mapping) else {}
        username = str(data.get("username", "")).strip().lower()
        ident = hashlib.sha256(username.encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}
