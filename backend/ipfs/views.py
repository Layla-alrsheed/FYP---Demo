"""
Storage status endpoint.

    GET /api/ipfs/status/

Deliberately mirrors /api/blockchain/status/. The two external services the project depends
on — the chain and the storage — report themselves the same way, so the frontend can treat
them identically and a student setting the project up has one place to check each.
"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import services


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def status_view(request):
    """Report whether document storage is configured and reachable.

    Auth       required (any role)
    Response   200 always — including when storage is down, because an outage is exactly
               the information this endpoint exists to deliver

    This makes a real request to Pinata, so it is slower than a plain database call. It is
    used on setup and diagnostic screens, not on every page load.
    """
    return Response(services.get_storage_status())
