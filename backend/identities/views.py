"""
Identity endpoints — Flow A.

    POST /api/identities/prepare/    upload a document, get back a hash and a CID
    POST /api/identities/register/   report the transaction, Django verifies and saves
    GET  /api/identities/me/         the signed-in holder's identity

Note how little happens in this file. Validation lives in serializers.py, the real work in
services.py. A view's job is HTTP: read the request, call the right service, choose a status
code.
"""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsHolder
from ipfs.exceptions import IPFSError

from .serializers import (
    ConfirmRegistrationSerializer,
    IdentitySerializer,
    PrepareRegistrationSerializer,
)
from .services import RegistrationError, confirm_registration, get_identity_for, prepare_registration

logger = logging.getLogger(__name__)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsHolder])
# The default parser expects JSON. A file upload arrives as multipart/form-data, so this
# view needs a different one.
@parser_classes([MultiPartParser])
def prepare_view(request):
    """Step 1: hash the document and store it on IPFS.

    Request     POST /api/identities/prepare/   (multipart)
                document=<file>, document_type="National ID"
    Auth        required
    Role        HOLDER
    Response    200 { "document_hash": "...", "ipfs_cid": "Qm..." }
                400 invalid file, or an identity already exists
                503 IPFS unavailable

    The frontend then passes these two values to the contract through MetaMask.

    NOTHING IS SAVED HERE. The user has not approved anything yet, so there is no identity
    to record — only a hash and a CID they may choose to anchor.
    """
    serializer = PrepareRegistrationSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = prepare_registration(
            user=request.user,
            document=serializer.validated_data["document"],
            document_type=serializer.validated_data.get("document_type", ""),
        )
    except RegistrationError as error:
        logger.info("Prepare refused for %s: %s", request.user.wallet_address, error.detail)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)
    except IPFSError as error:
        # 503 rather than 500: the fault is in a service we depend on, not in our code, and
        # the request is worth retrying.
        logger.error("IPFS failure during prepare: %s", error.detail)
        return Response({"message": error.message}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    return Response(result)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsHolder])
def register_view(request):
    """Step 3: verify the transaction on-chain and save the identity.

    Request     POST /api/identities/register/
                { document_hash, ipfs_cid, transaction_hash, document_type }
    Auth        required
    Role        HOLDER
    Response    201 the created identity
                400 the transaction could not be confirmed, or does not match

    EVERY VALUE IN THAT BODY IS A CLAIM MADE BY THE BROWSER. The service checks each one
    against the blockchain before writing anything — see services.confirm_registration.
    """
    serializer = ConfirmRegistrationSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data

    try:
        identity = confirm_registration(
            user=request.user,
            document_hash=data["document_hash"],
            ipfs_cid=data["ipfs_cid"],
            transaction_hash=data["transaction_hash"],
            document_type=data.get("document_type", ""),
        )
    except RegistrationError as error:
        logger.warning("Registration refused for %s: %s", request.user.wallet_address, error.detail)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)

    return Response(IdentitySerializer(identity).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    """The signed-in user's identity, for the Identity page and the dashboard.

    Auth        required
    Role        any — an Issuer or Verifier may also have registered an identity
    Response    200 { "identity": {...} } or { "identity": null }

    WHY RETURN 200 WITH null INSTEAD OF 404?
        "You have not registered yet" is a normal state, not an error — it is what every new
        user sees. A 404 would make the frontend's error handling fire and show a failure
        message, when the correct response is the "No identity registered" empty state.
    """
    identity = get_identity_for(request.user)

    return Response({
        "identity": IdentitySerializer(identity).data if identity else None
    })


def _first_error(serializer):
    """Pull one readable sentence out of DRF's nested error structure.

    DRF returns {"document": ["The file appears to be empty."]}. The UI wants a single
    sentence, so we take the first message rather than showing the raw structure. The full
    `errors` object is still included in the response for developers.
    """
    for messages in serializer.errors.values():
        if isinstance(messages, list) and messages:
            return str(messages[0])
    return "The information sent was not valid."
