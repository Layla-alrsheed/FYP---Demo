"""
Blockchain status endpoint.

    GET /api/blockchain/status/

Notice how thin this is. All the work happens in services.py; the view only turns the result
into a response. That is the point of the service layer — and it is why the guide insists
web3.py must not appear in views.
"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import services


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def status_view(request):
    """Report the state of the blockchain connection.

    Auth       required (any role)
    Response   200 always — including when the blockchain is down

    WHY DOES THIS RETURN 200 EVEN WHEN THE CHAIN IS UNREACHABLE?
        Because the request itself succeeded — we asked a question and got an answer, and the
        answer happens to be "not connected". Returning 500 would make the frontend treat it
        as a broken API and show a generic error, when what the user actually needs to be
        told is "Ganache is not running".

    The UI uses this for the small "Blockchain Information" panel described in the UI brief:
    network, block number, and whether the contract is available.
    """
    return Response(services.get_network_status())
