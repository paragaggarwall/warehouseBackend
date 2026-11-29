from django.urls import include, path

from config.views import health

urlpatterns = [
    path("health/", health),
    path("api/auth/", include("accounts.urls")),
    path("api/users/", include("accounts.user_urls")),
    path("api/", include("warehouse.urls")),
]
