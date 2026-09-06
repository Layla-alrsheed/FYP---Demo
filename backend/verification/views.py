"""
Verification endpoints — Flow D.

    GET  /api/verification/holders/   holders who have granted this verifier access
    POST /api/verification/verify/    run the verification
    GET  /api/verification/history/   what this verifier has verified before
    GET  /api/verification/activity/  the signed-in user's activity log (any role)
"""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsVerifier

from .serializers import (
    ActivitySerializer,
    HolderOptionSerializer,
    VerificationRecordSerializer,
    VerifyRequestSerializer,
)
from .services import (
    VerificationUnavailable,
    get_activity,
    get_history,
    get_verifiable_holders,
    verify,
)

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsVerifier])
def holders_view(request):
    """Holders who have granted this verifier access.

    Auth      required   Role  VERIFIER
    Response  200 { "holders": [ { wallet_address, short_address, display_name } ] }

    Every entry is confirmed against the CONTRACT, not just our AccessGrant table, so a
    holder who has revoked access or whose grant has expired never appears here.
    """
    holders = get_verifiable_holders(request.user)

    return Response({"holders": HolderOptionSerializer(holders, many=True).data})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsVerifier])
def verify_view(request):
    """Run the verification.

    Request   POST { "holder_address": "0x…", "credential_id": 3 }
    Auth      required   Role  VERIFIER
    Response  200 { result, verified, reason, ... }
              400 invalid input
              503 the chain or storage is unreachable

    WHY DOES A FAILED VERIFICATION RETURN 200 AND NOT AN ERROR CODE?
        Because the request succeeded. The verifier asked a question and got an answer, and
        "not verified" is a perfectly good answer. Returning 4xx would make the frontend's
        error handling fire and show "something went wrong", when what must appear is a clear,
        deliberate ✕ NOT VERIFIED result — one of the most important screens in the project.

        503 is different: that means we could not run the check at all. Reporting an
        unreachable blockchain as "not verified" would be a false accusation against a
        document that may be perfectly genuine.
    """
    serializer = VerifyRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": "Enter a valid wallet address.", "errors": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data

    try:
        outcome = verify(
            verifier=request.user,
            holder_address=data["holder_address"],
            credential_id=data.get("credential_id"),
        )
    except VerificationUnavailable as error:
        logger.error("Verification could not run: %s", error.detail)
        return Response({"message": error.message}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    response = {
        "result": outcome.result,
        "verified": outcome.verified,
        "reason": outcome.reason,
        "holder_address": data["holder_address"],
        **outcome.details,
    }

    if outcome.credential:
        response["credential_type"] = outcome.credential.credential_type
        response["issuer_name"] = outcome.credential.issuer.display_name
        response["issuer_type"] = outcome.credential.issuer.organization_type_label
        # The holder's own name. It is only ever rendered on a SUCCESSFUL result — a failed
        # verification deliberately reveals nothing about the holder — and the verifier
        # reaches this point only because the holder granted them access.
        response["holder_name"] = outcome.credential.holder.display_name

    return Response(response)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsVerifier])
def history_view(request):
    """This verifier's past verifications.

    Auth      required   Role  VERIFIER
    Response  200 { "verifications": [...], "total": n, "verified_count": n }

    Failures are included deliberately. A rejected verification is evidence too — "this
    document did not match its blockchain hash" is exactly what a verifier might need to show
    later. The counts feed the verifier dashboard, and come from this same query so no number
    on screen is invented.
    """
    records = get_history(request.user)

    return Response({
        "verifications": VerificationRecordSerializer(records, many=True).data,
        "total": records.count(),
        "verified_count": records.filter(result="VERIFIED").count(),
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def activity_view(request):
    """The signed-in user's activity log.

    Auth      required   Role  any — every role has a history worth reading
    Query     ?limit=5   optional, for the "Recent activity" card on a dashboard
    Response  200 { "activity": [...], "total": n }

    Returns entries where the user is the actor OR the target, because both are things they
    have a right to know about. A holder therefore sees every verification attempt made
    against them — which is the specific complaint about centralized systems that Chapter 1
    of the thesis raises, answered.

    Each entry is described from the READER's point of view: the same event reads as "You
    verified Ahmed" to a verifier and "Company B verified your identity" to the holder.
    """
    limit = request.query_params.get("limit")
    try:
        limit = int(limit) if limit else None
    except ValueError:
        limit = None

    entries = get_activity(request.user, limit=limit)

    return Response({
        "activity": ActivitySerializer(
            entries, many=True, context={"user": request.user}
        ).data,
        # The unlimited count, so a dashboard can say "showing 5 of 23".
        "total": get_activity(request.user).count(),
    })
