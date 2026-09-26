"""URL routes for the accounts app.

These are joined onto the "api/auth/" prefix set in config/urls.py, so the full paths are:

    GET  /api/auth/nonce/
    POST /api/auth/login/
    GET  /api/auth/me/
    PUT  /api/auth/profile/
    POST /api/auth/request-role/
"""

from django.urls import path

from .views import (
    login_view,
    me_view,
    nonce_view,
    profile_view,
    request_role_view,
)

urlpatterns = [
    path("nonce/", nonce_view, name="auth-nonce"),
    path("login/", login_view, name="auth-login"),
    path("me/", me_view, name="auth-me"),
    path("profile/", profile_view, name="auth-profile"),
    path("request-role/", request_role_view, name="auth-request-role"),
]