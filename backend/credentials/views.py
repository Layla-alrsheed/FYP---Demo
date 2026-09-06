"""
Credential endpoints — Flow B.

    GET  /api/credentials/holders/   registered holders an issuer can issue to
    POST /api/credentials/prepare/   build, hash and store the credential
    POST /api/credentials/issue/     verify the transaction and signature, then save
    GET  /api/credentials/           the signed-in holder's credentials
    GET  /api/credentials/issued/    what the signed-in issuer has issued

    GET  /api/credentials/verifiers/ verifiers a holder can grant access to
    GET  /api/credentials/access/    the holder's access grants
    POST /api/credentials/access/    record a grant after MetaMask confirms it
    POST /api/credentials/access/revoke/  record a revocation (Flow E)
"""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsHolder, IsIssuer
from ipfs.exceptions import IPFSError

from .access import (
    AccessError,
    confirm_grant,
    confirm_revoke,
    get_grants_for_holder,
    get_verifiers,
)
from .serializers import (
    AccessGrantSerializer,
    ConfirmGrantSerializer,
    ConfirmIssuanceSerializer,
    CredentialSerializer,
    HolderSummarySerializer,
    PrepareCredentialSerializer,
    VerifierSummarySerializer,
)
from .services import (
    IssuanceError,
    confirm_issuance,
    get_revocation_status,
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
    credentials = list(get_credentials_for_holder(request.user))

    return Response({
        "credentials": CredentialSerializer(
            credentials, many=True,
            # The status shown must be the CHAIN's, because an issuer revokes by sending a
            # transaction straight to the contract and our row is never told.
            context={"revocation_status": get_revocation_status(credentials)},
        ).data
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsIssuer])
def issued_credentials_view(request):
    """What this issuer has issued — their accountability record.

    Auth      required   Role  ISSUER
    Response  200 { "credentials": [...], "holder_count": n }
    """
    credentials = list(get_credentials_issued_by(request.user))

    return Response({
        "credentials": CredentialSerializer(
            credentials, many=True,
            context={"revocation_status": get_revocation_status(credentials)},
        ).data,
        # Real counts for the issuer dashboard. The UI brief forbids invented statistics, so
        # these come from the same queries the tables use.
        "holder_count": get_registered_holders().count(),
        "issued_count": len(credentials),
    })


def _first_error(serializer):
    """One readable sentence out of DRF's nested error structure."""
    for messages in serializer.errors.values():
        if isinstance(messages, list) and messages:
            return str(messages[0])
    return "The information sent was not valid."


# ---------------------------------------------------------------------------------------
# Access control — Flow C (Phase 9)
# ---------------------------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([IsAuthenticated, IsHolder])
def verifiers_view(request):
    """Verifiers the holder can grant access to.

    Auth      required   Role  HOLDER
    Response  200 { "verifiers": [ { wallet_address, short_address, display_name } ] }

    Only addresses and display names — a holder does not need, and does not get, anything
    else about a verifier.
    """
    return Response({"verifiers": VerifierSummarySerializer(get_verifiers(), many=True).data})


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsHolder])
def access_view(request):
    """List the holder's access grants, or record a new one.

    GET   200 { "grants": [...] }
    POST  { verifier_address, transaction_hash }  ->  201 the grant
          400 any check failed

    WHY IS THERE NO `duration` FIELD ON THE POST?
        Because Django reads the expiry from the contract's own AccessGranted event. The
        holder picks a duration in the UI and MetaMask sends it to the contract, but if we
        accepted that number back from the browser, a modified frontend could tell us "1 day"
        while the chain recorded ten years — and the Access page would display a comforting
        lie. The contract's word is the only one worth recording.
    """
    if request.method == "GET":
        grants = get_grants_for_holder(request.user)
        return Response({"grants": AccessGrantSerializer(grants, many=True).data})

    serializer = ConfirmGrantSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        grant = confirm_grant(
            holder=request.user,
            verifier_address=serializer.validated_data["verifier_address"],
            transaction_hash=serializer.validated_data["transaction_hash"],
        )
    except AccessError as error:
        logger.warning("Grant refused for %s: %s", request.user.wallet_address, error.detail)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)

    return Response(AccessGrantSerializer(grant).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsHolder])
def revoke_access_view(request):
    """Record a revocation after MetaMask has confirmed it — Flow E.

    Request   POST { verifier_address, transaction_hash }
    Auth      required   Role  HOLDER
    Response  200 the updated grant
              400 any check failed

    WHY THE HOLDER, AND ONLY THE HOLDER
        The contract keys permissions on msg.sender, so only the identity's owner can
        withdraw access to it. They need nobody's cooperation — not the verifier's, not an
        administrator's, not ours. Being able to take a permission back, unilaterally and
        immediately, is what makes granting it mean anything.

    THE CHECK THAT MATTERS MOST here is the last one in confirm_revoke: that hasAccess() now
    returns False. Recording a revocation that did not really take effect would show the
    holder a reassuring "Revoked" while the verifier could still verify them — the worst
    failure this flow could have, because the holder would believe they were protected.
    """
    serializer = ConfirmGrantSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": _first_error(serializer), "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        grant = confirm_revoke(
            holder=request.user,
            verifier_address=serializer.validated_data["verifier_address"],
            transaction_hash=serializer.validated_data["transaction_hash"],
        )
    except AccessError as error:
        logger.warning("Revoke refused for %s: %s", request.user.wallet_address, error.detail)
        return Response({"message": error.message}, status=status.HTTP_400_BAD_REQUEST)

    return Response(AccessGrantSerializer(grant).data)
