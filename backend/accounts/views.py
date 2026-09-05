"""
Authentication endpoints.

    GET  /api/auth/nonce/?wallet_address=0x...   ask for a challenge to sign
    POST /api/auth/login/                        submit the signature, receive a JWT
    GET  /api/auth/me/                           who am I? (requires the JWT)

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

from .serializers import LoginSerializer, NonceRequestSerializer, UserSerializer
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
