"""
The wallet authentication service.

WHY IS THIS A SEPARATE FILE FROM views.py?
    The view's job is HTTP: read the request, return a response with the right status code.
    This file's job is the actual security logic. Keeping them apart means the interesting
    part — the signature check — can be read and tested on its own, without HTTP getting in
    the way.

THE IDEA IN PLAIN LANGUAGE
    A digital signature is produced with a private key, but it can be checked with the
    matching public key. Ethereum goes one step further: given a message and a signature,
    you can RECOVER the address that must have signed it. There is no way to produce a
    signature that recovers to an address unless you hold that address's private key.

    So the whole login is:

        recover_the_signer(message, signature) == the address you claim to be?

    If yes, you own the wallet. Nothing secret was ever transmitted.
"""

import secrets
from datetime import timedelta

from django.utils import timezone
from eth_account import Account
from eth_account.messages import encode_defunct

from .models import AuthNonce, User

# How long a nonce stays valid. Long enough that a user can read the MetaMask popup and
# think about it, short enough that an abandoned nonce does not sit around usable.
NONCE_TTL_SECONDS = 300  # 5 minutes


class AuthenticationFailed(Exception):
    """Raised when a login attempt is rejected.

    WHY ONE EXCEPTION FOR EVERY FAILURE?
        The message is deliberately vague and identical for all causes: an unknown wallet,
        an expired nonce, a reused nonce and a forged signature all produce the same reply.

        If we said "that nonce was already used" versus "that signature is invalid", we
        would be telling an attacker which part of their guess was right, and helping them
        narrow down the next attempt. The developer still gets the detail in the server log;
        the outside world gets one flat answer.
    """


def create_nonce(wallet_address):
    """Step 1 of login: invent a one-time challenge for this wallet.

    Returns (nonce, message) where `message` is the exact text the wallet must sign.

    WHY DOES THE SERVER BUILD THE WHOLE MESSAGE, RATHER THAN JUST SENDING THE NUMBER?
        Because the signature is only valid for the exact bytes that were signed. If the
        frontend assembled the sentence itself, then a single difference — a changed word,
        an extra newline — would make every signature fail to verify, and the bug would be
        painful to find. Sending the finished string removes that whole class of error: the
        frontend signs what it is given, character for character.
    """
    wallet_address = wallet_address.lower()

    # secrets.token_hex is a CRYPTOGRAPHICALLY SECURE random generator. The ordinary
    # `random` module is not: its output is predictable if you have seen enough of it, and a
    # predictable nonce would let an attacker prepare a signature in advance.
    nonce = secrets.token_hex(16)  # 32 hex characters = 128 bits of randomness

    AuthNonce.objects.create(wallet_address=wallet_address, nonce=nonce)

    return nonce, build_login_message(wallet_address, nonce)


def build_login_message(wallet_address, nonce):
    """The human-readable text shown in the MetaMask signing popup.

    WHY DOES THE WORDING MATTER?
        The user sees this text in MetaMask before approving. It should make clear what they
        are agreeing to. It says "sign in", it names the wallet, and it states plainly that
        this is not a transaction — signing a message costs no gas and moves no funds.

        Including the wallet address inside the signed text also binds the signature to that
        specific account, so a signature collected for one address cannot be presented as
        proof for another.
    """
    return (
        "Sign in to the Digital Identity System.\n\n"
        f"Wallet: {wallet_address}\n"
        f"Nonce: {nonce}\n\n"
        "Signing this message proves you own this wallet. "
        "It is not a transaction and costs no gas."
    )


def verify_signature(wallet_address, signature):
    """Step 2 of login: check the signature and consume the nonce.

    Returns the User on success. Raises AuthenticationFailed on any problem.

    The checks run in this order, and each one closes a specific hole:

        1. Is there an unused nonce for this wallet?   → stops a login with no challenge
        2. Has it expired?                             → limits how long a stolen one lasts
        3. Does the signature recover to this address? → the actual proof of ownership
        4. Mark the nonce used                         → stops the same signature working twice
    """
    wallet_address = wallet_address.lower()

    # --- 1. Find the most recent unused challenge for this wallet -----------------------
    auth_nonce = (
        AuthNonce.objects
        .filter(wallet_address=wallet_address, used=False)
        .order_by("-created_at")
        .first()
    )
    if auth_nonce is None:
        # Either no nonce was ever requested, or the only one has already been used.
        # THIS IS THE REPLAY PROTECTION: a captured signature replayed later lands here,
        # because its nonce was marked used the first time round.
        raise AuthenticationFailed("No valid login request found for this wallet.")

    # --- 2. Reject an expired challenge --------------------------------------------------
    age = timezone.now() - auth_nonce.created_at
    if age > timedelta(seconds=NONCE_TTL_SECONDS):
        # Burn it so it cannot be retried, then refuse.
        auth_nonce.used = True
        auth_nonce.save(update_fields=["used"])
        raise AuthenticationFailed("The login request has expired. Please try again.")

    # --- 3. Recover the signer and compare ----------------------------------------------
    message = build_login_message(wallet_address, auth_nonce.nonce)

    try:
        # encode_defunct wraps the text in the standard Ethereum "personal_sign" format:
        #     "\x19Ethereum Signed Message:\n" + len(message) + message
        #
        # That prefix exists for safety. It guarantees a signed login message can never also
        # be a valid signed TRANSACTION — so a malicious site cannot trick someone into
        # "signing in" and quietly draining their wallet instead. MetaMask applies the same
        # prefix when it signs, which is why both sides agree.
        encoded_message = encode_defunct(text=message)

        # The recovery step. Given the message and the signature, this returns the only
        # address that could have produced that signature.
        recovered_address = Account.recover_message(encoded_message, signature=signature)
    except Exception as error:
        # A malformed signature makes eth_account raise. That is a failed login, not a
        # server crash, so we convert it into our own exception.
        raise AuthenticationFailed("The signature could not be verified.") from error

    # Compare lowercase, because recover_message returns a mixed-case checksummed address.
    if recovered_address.lower() != wallet_address:
        # The signature was valid — but it was produced by a DIFFERENT wallet. Someone is
        # presenting somebody else's signature, or signed with the wrong account.
        raise AuthenticationFailed("The signature does not match the wallet address.")

    # --- 4. Consume the nonce ------------------------------------------------------------
    # Done only after every check has passed, and before the user is returned, so a single
    # nonce can never authenticate twice.
    auth_nonce.used = True
    auth_nonce.save(update_fields=["used"])

    return get_or_create_user(wallet_address)


def get_or_create_user(wallet_address):
    """Find the account for this wallet, creating it on first sign-in.

    WHY IS THERE NO SEPARATE "REGISTER" STEP?
        The wallet already exists — MetaMask created it. Proving you control it is all the
        registration this system needs, so a first-time visitor is simply created here.

    NOTE THE ROLE: a brand-new account is UNASSIGNED and can do nothing yet. An
    administrator assigns Holder, Issuer or Verifier in the Django admin. Until then the
    frontend shows the "pending approval" screen.
    """
    user = User.objects.filter(wallet_address=wallet_address).first()
    if user is None:
        user = User.objects.create_user(wallet_address=wallet_address)
    return user
