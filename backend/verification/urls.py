"""URL routes for the verification app. Joined onto the "api/verification/" prefix.

    GET  /api/verification/holders/   holders who have granted this verifier access
    POST /api/verification/verify/    run the verification (Flow D)
    GET  /api/verification/history/   this verifier's past verifications
    GET  /api/verification/activity/  the signed-in user's activity log (any role)
"""

from django.urls import path

from .views import activity_view, history_view, holders_view, verify_view

urlpatterns = [
    path("holders/", holders_view, name="verification-holders"),
    path("verify/", verify_view, name="verification-verify"),
    path("history/", history_view, name="verification-history"),
    path("activity/", activity_view, name="verification-activity"),
]
