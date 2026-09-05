"""
Errors the IPFS service can raise.

Same principle as the blockchain app: the rest of the project should never see a `requests`
exception, and the user should never see one either. Each class carries a `message` that is
safe to display and a `detail` for the server log.
"""


class IPFSError(Exception):
    """Base class — catch this to catch any storage problem."""

    default_message = "The document storage service is currently unavailable."

    def __init__(self, message=None, detail=None):
        self.message = message or self.default_message
        self.detail = detail
        super().__init__(self.message)


class IPFSNotConfigured(IPFSError):
    """PINATA_JWT is missing from .env."""

    default_message = "Document storage is not configured on this server."


class IPFSUploadFailed(IPFSError):
    """The upload was rejected or never arrived."""

    default_message = "The document could not be uploaded. Please try again."


class IPFSRetrievalFailed(IPFSError):
    """The document could not be fetched back from IPFS.

    Worth understanding: IPFS does not guarantee a file stays available. Content survives
    only while some node keeps ("pins") it. Pinata is a pinning service — that is precisely
    what we pay it to do — but a CID that nobody pins can genuinely disappear.
    """

    default_message = "The document could not be retrieved from storage."


class DocumentTooLarge(IPFSError):
    """The upload exceeds the size limit."""

    default_message = "The document is too large. The maximum size is 10 MB."
