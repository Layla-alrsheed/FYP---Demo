"""
Credential endpoints — Flow B.

    GET  /api/credentials/holders/   registered holders an issuer can issue to
    POST /api/credentials/prepare/   build, hash and store the credential
    POST /api/credentials/issue/     verify the transaction and signature, then save
    GET  /api/credentials/           the signed-in holder's credentials
    GET  /api/credentials/issued/    what the signed-in issuer has issued
"""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsHolder, IsIssuer
from ipfs.exceptions import IPFSError

from .serializers import (
    ConfirmIssuanceSerializer,
    CredentialSerializer,
    HolderSummarySerializer,
    PrepareCredentialSerializer,
)
from .services import (
    IssuanceError,
    confirm_issuance,
    get_credentials_for_holder,
    get_credentials_issued_by,
    get_registered_holders,
    prepare_credential,
)

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsIssuer])
def holders_view(request):
    """Registered holders, for the issuer's selection list.

    Auth      required   Role  ISSUER
    Response  200 { "holders": [ { wallet_address, short_address, display_name } ] }

    Only wallet addresses and optional display names are returned — never anyone's document
    hash, CID or credentials. An issuer needs to know WHO they can issue to, and nothing
    more about them.
    """
    holders = get_registered_holders()

    return Response({"holders": HolderSummarySerializer(holders, many=True).data})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsIssuer])
def prepare_view(request):
    """Step 1: build the credential, hash it, store it on IPFS.

    Auth      required   Role  ISSUER
    Response  200 { credential_hash, ipfs_cid, signing_message, credential }
              400 not authorized on-chain, or the holder is not registered
              503 IPFS unavailable

    `signing_message` is the exact text MetaMask must sign. It comes from the server so the
    frontend cannot accidentally sign something slightly different — a signature is only
    valid for the precise bytes that were signed.

    Nothing is saved here; the issuer has approved nothing yet.
    """
    serializer = PrepareCredentialSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data

    try:
        result = prepare_credential(
            issuer=request.user,
            holder_address=data["holder_address"],
            credential_type=data["credential_type"],
            credential_data=data.get("credential_data") or {},
        )
    except IssuanceError as error:
        logger.info("Credential prepare refused: %s", error.detail or error.message)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)
    except IPFSError as error:
        logger.error("IPFS failure during credential prepare: %s", error.detail)
        return Response({"message": error.message}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    return Response(result)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsIssuer])
def issue_view(request):
    """Step 3: verify the transaction and the signature, then save.

    Auth      required   Role  ISSUER
    Response  201 the created credential
              400 any check failed

    Five checks run in services.confirm_issuance, and none of them trusts the browser:
    the transaction succeeded; it came from this issuer's wallet; the contract's own event
    says which credential was created and for whom; the anchored hash and CID match; and the
    signature recovers to this issuer, who is authorized on-chain.
    """
    serializer = ConfirmIssuanceSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data

    try:
        credential = confirm_issuance(
            issuer=request.user,
            holder_address=data["holder_address"],
            credential_type=data["credential_type"],
            credential_data=data.get("credential_data") or {},
            credential_hash=data["credential_hash"],
            ipfs_cid=data["ipfs_cid"],
            signature=data["signature"],
            transaction_hash=data["transaction_hash"],
        )
    except IssuanceError as error:
        logger.warning("Issuance refused for %s: %s", request.user.wallet_address, error.detail)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)

    return Response(CredentialSerializer(credential).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_credentials_view(request):
    """The signed-in user's own credentials.

    Auth      required   Role  any (a user sees only their own)
    Response  200 { "credentials": [...] }

    The queryset is filtered by request.user, so there is no way to ask for someone else's
    credentials — the endpoint takes no holder parameter at all.
    """
    credentials = get_credentials_for_holder(request.user)

    return Response({"credentials": CredentialSerializer(credentials, many=True).data})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsIssuer])
def issued_credentials_view(request):
    """What this issuer has issued — their accountability record.

    Auth      required   Role  ISSUER
    Response  200 { "credentials": [...], "holder_count": n }
    """
    credentials = get_credentials_issued_by(request.user)

    return Response({
        "credentials": CredentialSerializer(credentials, many=True).data,
        # Real counts for the issuer dashboard. The UI brief forbids invented statistics, so
        # these come from the same queries the tables use.
        "holder_count": get_registered_holders().count(),
        "issued_count": credentials.count(),
    })


def _first_error(serializer):
    """One readable sentence out of DRF's nested error structure."""
    for messages in serializer.errors.values():
        if isinstance(messages, list) and messages:
            return str(messages[0])
    return "The information sent was not valid."
