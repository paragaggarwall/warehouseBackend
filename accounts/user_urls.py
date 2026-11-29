from django.urls import path

from accounts.user_views import (
    DeactivateUserView,
    SetPasswordView,
    UserDetailView,
    UserListCreateView,
)

# Mounted under /api/users/ by config/urls.py
urlpatterns = [
    path("", UserListCreateView.as_view()),
    path("<int:user_id>/", UserDetailView.as_view()),
    path("<int:user_id>/set-password/", SetPasswordView.as_view()),
    path("<int:user_id>/deactivate/", DeactivateUserView.as_view()),
]
