from django.urls import path

from warehouse.views import (
    DashboardView,
    LoadPalletView,
    MapView,
    ShuttleView,
    UnloadPalletView,
)

# Mounted under /api/ by config/urls.py
urlpatterns = [
    path("map/", MapView.as_view()),
    path("shuttle/", ShuttleView.as_view()),
    path("pallets/", LoadPalletView.as_view()),
    path("pallets/<int:pallet_id>/unload/", UnloadPalletView.as_view()),
    path("dashboard/", DashboardView.as_view()),
]
