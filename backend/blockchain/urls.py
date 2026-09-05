"""URL routes for the blockchain app. Joined onto the "api/blockchain/" prefix."""

from django.urls import path

from .views import status_view

urlpatterns = [
    path("status/", status_view, name="blockchain-status"),
]
