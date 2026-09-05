"""
The health-check endpoint.

WHAT IS A VIEW?
    A view is a Python function that receives an HTTP request and returns an HTTP response.
    It is the "V" in Django's request cycle:

        browser → URL router → VIEW → (services, database) → response

    This is the simplest possible one, and it exists so that Phase 1 has something real to
    test: if this returns JSON, then Django, DRF, routing and CORS are all working.
"""

from django.conf import settings
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
# Almost every endpoint in this project requires a logged-in user (we set that as the
# default in settings.py). The health check must work BEFORE anyone logs in, so it opts out
# with AllowAny. Being explicit here is deliberate — it makes the exception visible.
@permission_classes([AllowAny])
def health(request):
    """GET /api/health/ — confirms the API is alive and reports how it is configured.

    The two boolean flags let the frontend show a helpful message such as "the contract has
    not been deployed yet" instead of failing with a confusing error later on. We report
    only WHETHER the values are set, never the values themselves — printing the Pinata token
    in an API response would leak a secret.
    """
    return Response({
        "status": "ok",
        "service": "Blockchain Identity Management API",
        "contract_configured": bool(settings.CONTRACT_ADDRESS),
        "ipfs_configured": bool(settings.PINATA_JWT),
    })
