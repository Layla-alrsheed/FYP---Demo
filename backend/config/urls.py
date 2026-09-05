"""
The root URL router.

HOW DOES A REQUEST FIND ITS VIEW?
    When a request arrives, Django reads this list from top to bottom and uses the first
    pattern that matches the path. `include()` hands the rest of the path to another app's
    urls.py, which keeps each app's routes inside that app instead of piling them all up
    here.

        GET /api/identities/me/
              │        └────────── handled inside identities/urls.py
              └─────────────────── matched here, then forwarded
"""

from django.contrib import admin
from django.urls import include, path

from .views import health

urlpatterns = [
    # The admin site. This is where roles are assigned to wallets.
    path("admin/", admin.site.urls),

    # Phase 1: proves the API responds.
    path("api/health/", health, name="health"),

    # Per-app routes. Each of these files is created in the phase that needs it; they exist
    # now as empty routers so the structure is visible from the start.
    path("api/auth/", include("accounts.urls")),              # Phase 3
    path("api/blockchain/", include("blockchain.urls")),      # Phase 5
    path("api/ipfs/", include("ipfs.urls")),                  # Phase 6
    path("api/identities/", include("identities.urls")),      # Phase 7
    path("api/credentials/", include("credentials.urls")),    # Phase 8, 9
    path("api/verification/", include("verification.urls")),  # Phase 10, 12
]
