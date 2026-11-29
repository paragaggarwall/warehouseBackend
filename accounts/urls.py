from django.urls import path
from knox.views import LogoutView

from accounts.views import LoginView, MeView

urlpatterns = [
    path("login/", LoginView.as_view()),
    path("logout/", LogoutView.as_view()),  # deletes only the token used for the request
    path("me/", MeView.as_view()),
]
