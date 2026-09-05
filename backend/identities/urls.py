"""URL routes for the identities app. Joined onto the "api/identities/" prefix.

    POST /api/identities/prepare/
    POST /api/identities/register/
    GET  /api/identities/me/
"""

from django.urls import path

from .views import me_view, prepare_view, register_view

urlpatterns = [
    path("prepare/", prepare_view, name="identity-prepare"),
    path("register/", register_view, name="identity-register"),
    path("me/", me_view, name="identity-me"),
]
