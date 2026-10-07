"""
Authentication endpoints.

    GET  /api/auth/nonce/?wallet_address=0x...   ask for a challenge to sign
    POST /api/auth/login/                        submit the signature, receive a JWT
    GET  /api/auth/me/                           who am I? (requires the JWT)
    PUT  /api/auth/profile/                      save my name / institution
    POST /api/auth/request-role/                 ask to be given a role

WHAT DOES A VIEW DO HERE?
    Very little on purpose. It reads the request, hands the work to serializers.py
    (validation) and services.py (the cryptography), and turns the result into a response
    with the right status code. All the interesting logic lives in those two files.
"""

import logging

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User
from .serializers import (
    LoginSerializer,
    NonceRequestSerializer,
    ProfileSerializer,
    RoleRequestSerializer,
    UserSerializer,
)
from .services import AuthenticationFailed, create_nonce, verify_signature

# The developer's channel. Detailed reasons for a rejection go here, never to the browser.
logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])   # must work before anyone is logged in
def nonce_view(request):
    """Step 1: hand out a one-time challenge for a wallet to sign.

    Request     GET /api/auth/nonce/?wallet_address=0x71a3...
    Auth        none
    Response    200 { "nonce": "a1b2...", "message": "Sign in to the Digital..." }
                400 { "message": "Enter a valid Ethereum wallet address..." }

    IS IT SAFE THAT ANYONE CAN CALL THIS?
        Yes. A nonce is a random number with no secret in it. Holding one gets you nothing —
        you still cannot produce a signature for it without the wallet's private key. Its
        only purpose is to make each login attempt unique.
    """
    serializer = NonceRequestSerializer(data=request.query_params)
    if not serializer.is_valid():
        return Response(
            {"message": "Enter a valid Ethereum wallet address."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    wallet_address = serializer.validated_data["wallet_address"]
    nonce, message = create_nonce(wallet_address)

    # `message` is the exact text the frontend must pass to MetaMask, unchanged.
    return Response({"nonce": nonce, "message": message})


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    """Step 2: verify the signature and issue a JWT.

    Request     POST /api/auth/login/
                { "wallet_address": "0x71a3...", "signature": "0x..." }
    Auth        none
    Response    200 { "access": "...", "refresh": "...", "user": {...} }
                400 invalid input
                401 the signature did not verify

    WHY RETURN A TOKEN INSTEAD OF ASKING FOR A SIGNATURE EVERY TIME?
        Because MetaMask would pop up on every single request, which is unusable. Signing
        happens once; the JWT then proves the user is who they say they are for the next
        hour. The token is sent as "Authorization: Bearer <token>" on later requests.

    WHAT IS IN THE JWT, AND WHY IS THAT SAFE?
        A user id and an expiry, signed with the server's SECRET_KEY. It is signed, not
        encrypted — anyone can read it — so it deliberately holds nothing secret. Editing it
        (say, to claim another user's id) breaks the signature and Django rejects it.
    """
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": "A wallet address and a signature are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    wallet_address = serializer.validated_data["wallet_address"]
    signature = serializer.validated_data["signature"]

    try:
        user = verify_signature(wallet_address, signature)
    except AuthenticationFailed as error:
        # The specific reason is logged for us...
        logger.warning("Login rejected for %s: %s", wallet_address, error)
        # ...and the browser gets one flat message, so a failed attempt reveals nothing
        # about WHICH check failed.
        return Response(
            {"message": "Wallet verification failed. Please try connecting again."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    # RefreshToken.for_user builds the pair: a short-lived access token used on every
    # request, and a longer-lived refresh token used to obtain a new access token.
    refresh = RefreshToken.for_user(user)

    return Response({
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    """Return the signed-in user.

    Request     GET /api/auth/me/    with "Authorization: Bearer <access token>"
    Response    200 { "id": 1, "wallet_address": "0x...", "role": "HOLDER", ... }
                401 missing, expired or tampered token

    WHY DOES THE FRONTEND NEED THIS IF IT ALREADY SAVED THE USER AT LOGIN?
        Because the saved copy goes stale. If an administrator changes someone's role from
        UNASSIGNED to HOLDER, the browser would still be holding the old value. Re-reading
        it from the server on startup keeps the two in step.

    `request.user` is filled in by SimpleJWT: it read the header, checked the signature and
    the expiry, and looked up the matching account. If any of that failed, this code never
    runs — IsAuthenticated returns 401 first.
    """
    return Response(UserSerializer(request.user).data)


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def profile_view(request):
    """Save the signed-in user's name (Holder) or institution (Issuer / Verifier).

    Request     PUT /api/auth/profile/
                Holder              { "first_name": "Sara", "last_name": "Ahmed" }
                Issuer / Verifier   { "organization_name": "Ministry of Health",
                                      "organization_type": "GOVERNMENT" }
    Auth        required
    Response    200 the updated user object, in the same shape /api/auth/me/ returns
                400 { "errors": { "first_name": "Enter your first name." } }

    WHY DOES THIS EXIST?
        Assigning a role answers "what may this wallet do", but not "who is it". Until the
        user says, every screen can only show 0x71a3...9a92 — which is unreadable, and
        useless to a Verifier being asked to trust an issuer. So immediately after a role is
        assigned, the frontend opens a dialog and posts the answer here.

    WHY PUT AND NOT POST?
        PUT means "make the profile look like this". Sending the same body twice leaves the
        account in exactly the same state — the property called IDEMPOTENCE. That is the
        honest verb for an update, and it also means a user editing their name later reuses
        this same endpoint instead of needing a second one.

    WHICH FIELDS ARE REQUIRED DEPENDS ON THE ROLE, and the role is read from `request.user`
    — the account the JWT proves. It is deliberately NOT read from the request body: a user
    could put anything there, and would then be choosing which rules to be judged by.
    """
    serializer = ProfileSerializer(data=request.data, role=request.user.role)

    if not serializer.is_valid():
        return Response(
            {
                "message": "Please check the details you entered.",
                "errors": serializer.errors,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = request.user

    # setattr over the validated data rather than four assignments: the serializer has
    # already decided exactly which fields are allowed through for this role, including
    # blanking the ones that do not apply.
    for field, value in serializer.validated_data.items():
        setattr(user, field, value)

    # The flag the frontend uses to stop showing the dialog. Set here, after validation
    # passed, so a rejected submission never marks the profile as done.
    user.profile_completed = True

    # save() also calls sync_display_name(), so display_name is rebuilt from these fields.
    user.save()

    logger.info("Profile updated for %s (%s)", user.wallet_address, user.role)

    return Response(UserSerializer(user).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def request_role_view(request):
    """Let the signed-in user ask to be given a role.

    Request     POST /api/auth/request-role/
                Holder              { "requested_role": "HOLDER",
                                      "first_name": "Sara", "last_name": "Ahmed" }
                Issuer / Verifier   { "requested_role": "ISSUER",
                                      "organization_name": "Ministry of Health",
                                      "organization_type": "GOVERNMENT" }
    Auth        required (any role — though in practice only UNASSIGNED users call it)
    Response    200 { "status": "pending", "message": "...", "requested_role": "HOLDER" }
                400 { "message": "..." }

    THE POINT OF THIS ENDPOINT
        It separates CHOOSING from GRANTING. The user says which role fits them — that is
        information the administrator would otherwise have to guess — but the role is NOT
        granted here. The administrator still approves or rejects it in the Django admin,
        which is what keeps "the admin assigns roles" true.

    WHY REFUSE IF THE USER ALREADY HAS A ROLE?
        Because a role is not something a user should be able to change at will. If they
        could, a Holder could promote themselves to Issuer and start issuing credentials,
        and the whole point of separating the two would be lost. Changing a role once
        granted is deliberately an administrative action, not a self-service one.

    WHY REFUSE A SECOND PENDING REQUEST?
        So the admin's review queue cannot be filled with duplicates. One outstanding
        request at a time keeps the queue meaningful.

    WHY IS THE ROLE READ FROM THE BODY BUT THE USER IS NOT?
        The user is taken from `request.user`, which the JWT proves — a caller cannot claim
        to be somebody else. The ROLE, by contrast, is exactly what the caller is being
        asked to choose, so it has to come from the request.
    """
    user = request.user

    # -- already has a role ---------------------------------------------------------------
    # An assigned role is not self-service. If a user wants to change it, that is a
    # conversation with the administrator, not an API call.
    if user.role != User.Role.UNASSIGNED:
        return Response(
            {"message": "You already have a role. You cannot submit a new request."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # -- a request is already waiting -----------------------------------------------------
    if user.has_pending_role_request():
        return Response(
            {"message": "You already have a pending request. Please wait for review."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # -- the request itself ---------------------------------------------------------------
    serializer = RoleRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {
                "message": "Choose a valid role (Holder, Issuer, Verifier).",
                "errors": serializer.errors,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data
    user.requested_role = data["requested_role"]
    user.role_request_status = User.RoleRequestStatus.PENDING

    # Save the name with the request so the admin can see it.
    user.first_name = data["first_name"]
    user.last_name = data["last_name"]
    user.organization_name = data["organization_name"]
    user.organization_type = data["organization_type"]
    user.profile_completed = True

    user.save(update_fields=[
        "requested_role", "role_request_status",
        "first_name", "last_name", "organization_name", "organization_type",
        "profile_completed", "display_name",
    ])

    logger.info(
        "Role request: %s asked to be %s",
        user.wallet_address,
        user.requested_role,
    )

    return Response({
        "status": "pending",
        "message": "Your request has been submitted. It will be reviewed by an administrator.",
        "requested_role": user.requested_role,
    })