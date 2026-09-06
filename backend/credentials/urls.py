"""URL routes for the credentials app. Joined onto the "api/credentials/" prefix.

    GET  /api/credentials/            the signed-in user's credentials
    GET  /api/credentials/holders/    registered holders (issuer only)
    POST /api/credentials/prepare/    build + hash + store (issuer only)
    POST /api/credentials/issue/      verify + save (issuer only)
    GET  /api/credentials/issued/     what this issuer has issued

    GET  /api/credentials/verifiers/  verifiers a holder can grant access to
    GET  /api/credentials/access/     the holder's access grants
    POST /api/credentials/access/     record a grant after MetaMask confirms it
    POST /api/credentials/access/revoke/  record a revocation (Flow E)
"""

from django.urls import path

from .views import (
    access_view,
    holders_view,
    issue_view,
    issued_credentials_view,
    my_credentials_view,
    prepare_view,
    revoke_access_view,
    verifiers_view,
)

urlpatterns = [
    path("", my_credentials_view, name="credential-list"),
    path("holders/", holders_view, name="credential-holders"),
    path("prepare/", prepare_view, name="credential-prepare"),
    path("issue/", issue_view, name="credential-issue"),
    path("issued/", issued_credentials_view, name="credential-issued"),
    path("verifiers/", verifiers_view, name="access-verifiers"),
    path("access/", access_view, name="access-list"),
    path("access/revoke/", revoke_access_view, name="access-revoke"),
]
