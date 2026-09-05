"""URL routes for the ipfs app. Joined onto the "api/ipfs/" prefix."""

from django.urls import path

from .views import status_view

urlpatterns = [
    path("status/", status_view, name="ipfs-status"),
]
