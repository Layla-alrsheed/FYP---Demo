// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title IdentityManagement
 * @notice The trust anchor for the Blockchain-Based Personal Digital Identity Management
 *         System (FYP prototype).
 *
 * WHAT IS A SMART CONTRACT?
 *     A program stored on the blockchain. Once deployed its code cannot be changed, and
 *     every change it makes to its stored data is permanent and publicly auditable. That is
 *     precisely why the trust-critical facts of this project live here rather than in
 *     SQLite: a database row can be edited by anyone with server access, this cannot.
 *
 * WHAT THIS CONTRACT STORES
 *     - which addresses have registered an identity, and the fingerprint of their document
 *     - which addresses are authorized to issue credentials
 *     - the fingerprint of every issued credential
 *     - who has permission to verify whom, and until when
 *
 * WHAT IT DELIBERATELY DOES NOT STORE
 *     Any personal data. Names, documents and credential contents never touch the chain.
 *     Only SHA-256 hashes and IPFS references do. Everything written here is PUBLIC and
 *     PERMANENT, so putting personal data on-chain would destroy the privacy the project
 *     is built to protect.
 *
 * WHAT IT CANNOT DO
 *     A contract has no network access. It cannot download a file from IPFS and it cannot
 *     compute SHA-256 over one. So the hash COMPARISON happens in Django; the contract's
 *     job is to be the tamper-proof place the trusted hash is STORED. Students must be able
 *     to explain this distinction — the thesis's Flow D diagram draws it the other way, and
 *     it is the most likely question in a viva.
 */
contract IdentityManagement {
    // -----------------------------------------------------------------------------------
    // Data structures
    // -----------------------------------------------------------------------------------

    /**
     * @dev One registered identity.
     *
     * WHY bytes32 FOR THE HASH RATHER THAN string?
     *     A SHA-256 digest is exactly 32 bytes. bytes32 is a fixed-size type that fits it
     *     precisely, costs far less gas than a string, and makes an impossible value
     *     (a hash of the wrong length) unrepresentable. A string would allow anything.
     *
     * WHY IS THE CID A string?
     *     An IPFS CID is text of variable length, so it genuinely needs a string.
     */
    struct Identity {
        bytes32 documentHash;  // SHA-256 of the identity document
        string ipfsCid;        // where the document is stored off-chain
        uint256 registeredAt;  // block timestamp of registration
        bool exists;           // see the note below on why this flag is needed
    }

    /**
     * @dev One credential issued by an authorized issuer to a holder.
     */
    struct Credential {
        bytes32 credentialHash;  // SHA-256 of the credential document
        string ipfsCid;
        address issuer;          // who issued it — recorded so it cannot be disputed later
        uint256 issuedAt;
        bool revoked;            // an issuer can invalidate a credential after issuing it
    }

    // -----------------------------------------------------------------------------------
    // State
    // -----------------------------------------------------------------------------------

    /**
     * WHAT IS A mapping?
     *     A key–value store, like a Python dictionary. The crucial difference: in Solidity
     *     EVERY possible key already "exists" and returns a zero-filled value. There is no
     *     such thing as a missing key.
     *
     *     That is exactly why Identity has an `exists` flag. Reading identities[someRandom]
     *     returns a struct full of zeros rather than an error, so without the flag we could
     *     not tell "never registered" apart from "registered with a zero hash".
     */
    mapping(address => Identity) private identities;

    /// @dev Which addresses may call issueCredential. Managed by the contract owner.
    mapping(address => bool) public authorizedIssuers;

    /// @dev All credentials held by an address, in the order they were issued.
    mapping(address => Credential[]) private credentials;

    /**
     * @dev holder => verifier => the unix time their access expires.
     *
     * WHY STORE AN EXPIRY TIMESTAMP RATHER THAN A true/false FLAG?
     *     Because access in this system is time-limited by design (the "selective,
     *     time-bounded disclosure" in Chapter 3 of the thesis). Storing the moment it ends
     *     means access lapses on its own even if the holder never gets round to revoking
     *     it. A zero here means no access at all — which is also what revoking sets it to.
     */
    mapping(address => mapping(address => uint256)) private accessExpiry;

    /**
     * @dev The address that deployed the contract. Only it may authorize issuers.
     *
     * `immutable` means the value is fixed at deployment and can never change afterwards,
     * and it is cheaper to read than ordinary storage.
     */
    address public immutable owner;

    // -----------------------------------------------------------------------------------
    // Events
    // -----------------------------------------------------------------------------------

    /**
     * WHAT IS AN EVENT AND WHY DOES THIS PROJECT NEED THEM?
     *     An event is a log entry written into the transaction receipt. Contracts cannot
     *     call out to an application, so events are how a contract announces "this
     *     happened". Django reads them to build the audit log in Phase 12.
     *
     *     Events are much cheaper than storage, and they are permanent and ordered — which
     *     makes them ideal evidence for an audit trail.
     *
     * WHAT IS `indexed`?
     *     Marking a parameter indexed lets an application search for it, e.g. "every
     *     AccessGranted event where holder == 0x71a3...". Without it you would have to
     *     fetch every event and filter them yourself. Solidity allows at most three.
     */
    event IdentityRegistered(address indexed holder, bytes32 documentHash, string ipfsCid, uint256 timestamp);
    event CredentialIssued(address indexed holder, address indexed issuer, uint256 credentialId, bytes32 credentialHash, string ipfsCid);
    event CredentialRevoked(address indexed holder, address indexed issuer, uint256 credentialId);
    event AccessGranted(address indexed holder, address indexed verifier, uint256 expiresAt);
    event AccessRevoked(address indexed holder, address indexed verifier);
    event IssuerAdded(address indexed issuer);
    event IssuerRemoved(address indexed issuer);

    // -----------------------------------------------------------------------------------
    // Modifiers
    // -----------------------------------------------------------------------------------

    /**
     * WHAT IS A MODIFIER?
     *     Reusable code that runs BEFORE a function body. The `_;` marks where the
     *     function's own code is inserted. If the require fails, the function never runs.
     *
     * WHAT IS `require`?
     *     A guard. If the condition is false the whole transaction is REVERTED: every state
     *     change is undone as though it never happened, and the message is returned to the
     *     caller. This is how a contract enforces its rules — there is no way to sneak past
     *     a require.
     *
     * WHAT IS `msg.sender`?
     *     The address that sent this transaction. It cannot be faked: the Ethereum network
     *     derives it from the transaction's signature, so claiming to be someone else would
     *     require their private key. This single property is what makes on-chain access
     *     control trustworthy.
     */
    modifier onlyOwner() {
        require(msg.sender == owner, "Only the contract owner can do this");
        _;
    }

    modifier onlyAuthorizedIssuer() {
        // THE SECURITY RULE AT THE HEART OF CREDENTIAL ISSUANCE.
        // An unauthorized address calling issueCredential is rejected here, on-chain, where
        // no amount of tampering with our server or database can bypass it.
        require(authorizedIssuers[msg.sender], "Caller is not an authorized issuer");
        _;
    }

    modifier onlyRegistered() {
        require(identities[msg.sender].exists, "Identity is not registered");
        _;
    }

    // -----------------------------------------------------------------------------------
    // Constructor
    // -----------------------------------------------------------------------------------

    /**
     * @notice Runs exactly once, when the contract is deployed, and never again.
     *
     * Whoever deploys becomes the owner. In this prototype that is the first Ganache
     * account, and it is the only address that can authorize issuers — which models a real
     * system where some trusted body decides which organizations may issue credentials.
     */
    constructor() {
        owner = msg.sender;
    }

    // -----------------------------------------------------------------------------------
    // Flow A — identity registration
    // -----------------------------------------------------------------------------------

    /**
     * @notice Anchor the fingerprint of your identity document on the blockchain.
     * @param documentHash SHA-256 of the document (computed by Django)
     * @param ipfsCid      where the document is stored on IPFS
     *
     * WHO CAN CALL IT?      Anyone, for themselves only.
     * WHAT STATE CHANGES?   identities[msg.sender] is created.
     * WHAT RULE IS ENFORCED?
     *     You can only register YOURSELF. Notice there is no `holder` parameter — the
     *     identity is always recorded against msg.sender. That makes registering an
     *     identity on someone else's behalf structurally impossible, rather than merely
     *     forbidden. This is self-sovereign identity expressed in code.
     * WHAT EVENT?           IdentityRegistered
     */
    function registerIdentity(bytes32 documentHash, string calldata ipfsCid) external {
        require(!identities[msg.sender].exists, "Identity already registered");
        require(documentHash != bytes32(0), "Document hash is required");
        require(bytes(ipfsCid).length > 0, "IPFS CID is required");

        identities[msg.sender] = Identity({
            documentHash: documentHash,
            ipfsCid: ipfsCid,
            // block.timestamp is the time of the block containing this transaction, set by
            // the network rather than by the caller — so it cannot be back-dated.
            registeredAt: block.timestamp,
            exists: true
        });

        emit IdentityRegistered(msg.sender, documentHash, ipfsCid, block.timestamp);
    }

    /**
     * @notice Read an identity record.
     *
     * WHY IS THIS `view`, AND WHY DOES THAT MATTER?
     *     `view` promises the function changes nothing. Such a call is answered by reading
     *     one node's local copy of the chain — it needs no transaction, costs no gas, and
     *     returns instantly. Django uses these constantly during verification.
     *
     *     Students should be able to explain the difference: writing (registerIdentity)
     *     needs a signed transaction, gas, and a wait for mining; reading (this) does not.
     */
    function getIdentity(address holder)
        external
        view
        returns (bytes32 documentHash, string memory ipfsCid, uint256 registeredAt, bool exists)
    {
        Identity storage identity = identities[holder];
        return (identity.documentHash, identity.ipfsCid, identity.registeredAt, identity.exists);
    }

    function isRegistered(address holder) external view returns (bool) {
        return identities[holder].exists;
    }

    // -----------------------------------------------------------------------------------
    // Issuer administration
    // -----------------------------------------------------------------------------------

    /**
     * @notice Authorize an address to issue credentials.
     * @dev Only the contract owner. This is the registry of trusted issuers the thesis
     *      requires ("Only registered issuers shall be permitted to issue credentials").
     */
    function addIssuer(address issuer) external onlyOwner {
        require(issuer != address(0), "Issuer address is required");
        require(!authorizedIssuers[issuer], "Issuer is already authorized");

        authorizedIssuers[issuer] = true;
        emit IssuerAdded(issuer);
    }

    /**
     * @notice Withdraw an issuer's authorization.
     *
     * IMPORTANT AND WORTH EXPLAINING: this stops them issuing anything NEW. Credentials
     * they already issued remain anchored, because the blockchain is append-only — history
     * cannot be rewritten. To invalidate an existing credential you revoke that credential,
     * which is a separate action.
     */
    function removeIssuer(address issuer) external onlyOwner {
        require(authorizedIssuers[issuer], "Issuer is not authorized");

        authorizedIssuers[issuer] = false;
        emit IssuerRemoved(issuer);
    }

    // -----------------------------------------------------------------------------------
    // Flow B — credential issuance
    // -----------------------------------------------------------------------------------

    /**
     * @notice Anchor a credential issued to a holder.
     * @return credentialId the index of the new credential in that holder's list
     *
     * WHO CAN CALL IT?      Only an authorized issuer (enforced by the modifier).
     * WHAT STATE CHANGES?   A Credential is appended to credentials[holder].
     * WHAT RULES?
     *     - the caller must be an authorized issuer
     *     - the holder must have registered an identity first (there is nothing to attach
     *       a credential to otherwise)
     * WHAT EVENT?           CredentialIssued
     *
     * NOTE the issuer is recorded as msg.sender, not as a parameter. An issuer therefore
     * cannot issue a credential while claiming it came from a different organization.
     */
    function issueCredential(address holder, bytes32 credentialHash, string calldata ipfsCid)
        external
        onlyAuthorizedIssuer
        returns (uint256 credentialId)
    {
        require(identities[holder].exists, "Holder identity is not registered");
        require(credentialHash != bytes32(0), "Credential hash is required");
        require(bytes(ipfsCid).length > 0, "IPFS CID is required");

        credentials[holder].push(Credential({
            credentialHash: credentialHash,
            ipfsCid: ipfsCid,
            issuer: msg.sender,
            issuedAt: block.timestamp,
            revoked: false
        }));

        // The new item's index is one less than the new length.
        credentialId = credentials[holder].length - 1;

        emit CredentialIssued(holder, msg.sender, credentialId, credentialHash, ipfsCid);
    }

    /**
     * @notice Mark a credential invalid.
     * @dev Only the issuer that created it may revoke it — a university cannot revoke a
     *      credential issued by a different organization. This produces the
     *      CREDENTIAL_REVOKED verification result in Phase 10.
     */
    function revokeCredential(address holder, uint256 credentialId) external {
        require(credentialId < credentials[holder].length, "Credential does not exist");

        Credential storage credential = credentials[holder][credentialId];
        require(credential.issuer == msg.sender, "Only the issuing issuer can revoke");
        require(!credential.revoked, "Credential is already revoked");

        credential.revoked = true;
        emit CredentialRevoked(holder, msg.sender, credentialId);
    }

    function getCredentialCount(address holder) external view returns (uint256) {
        return credentials[holder].length;
    }

    /**
     * @notice Read one credential.
     * @dev This is the trusted hash Django compares against during verification.
     */
    function getCredential(address holder, uint256 credentialId)
        external
        view
        returns (bytes32 credentialHash, string memory ipfsCid, address issuer, uint256 issuedAt, bool revoked)
    {
        require(credentialId < credentials[holder].length, "Credential does not exist");

        Credential storage credential = credentials[holder][credentialId];
        return (
            credential.credentialHash,
            credential.ipfsCid,
            credential.issuer,
            credential.issuedAt,
            credential.revoked
        );
    }

    // -----------------------------------------------------------------------------------
    // Flows C and E — granting and revoking access
    // -----------------------------------------------------------------------------------

    /**
     * @notice Allow a verifier to verify you, for a limited time.
     * @param durationSeconds how long the permission should last from now
     *
     * WHO CAN CALL IT?      A registered holder, for their own identity only.
     * WHAT STATE CHANGES?   accessExpiry[msg.sender][verifier] is set.
     * WHAT RULES?
     *     - you must have a registered identity
     *     - the verifier cannot be the zero address or yourself
     *     - the duration must be positive, so "access" can never mean already-expired
     * WHAT EVENT?           AccessGranted
     *
     * THIS FUNCTION IS THE PROJECT'S CENTRAL CLAIM IN CODE. Because the permission is keyed
     * on msg.sender, only the identity's own owner can hand out access to it. No
     * administrator, no server, and no one holding our database can grant access to someone
     * else's identity.
     *
     * Calling it again for the same verifier overwrites the expiry, which is how "extend"
     * and "shorten" both work without extra functions.
     */
    function grantAccess(address verifier, uint256 durationSeconds) external onlyRegistered {
        require(verifier != address(0), "Verifier address is required");
        require(verifier != msg.sender, "You cannot grant access to yourself");
        require(durationSeconds > 0, "Duration must be greater than zero");

        uint256 expiresAt = block.timestamp + durationSeconds;
        accessExpiry[msg.sender][verifier] = expiresAt;

        emit AccessGranted(msg.sender, verifier, expiresAt);
    }

    /**
     * @notice Withdraw a verifier's access immediately.
     *
     * Setting the expiry to zero means hasAccess() returns false from the very next block.
     * The holder does not need anyone's permission or cooperation to do this — which is the
     * revocation guarantee the FYP has to demonstrate (Flow E).
     */
    function revokeAccess(address verifier) external {
        require(accessExpiry[msg.sender][verifier] != 0, "No access to revoke");

        accessExpiry[msg.sender][verifier] = 0;
        emit AccessRevoked(msg.sender, verifier);
    }

    /**
     * @notice Does this verifier currently have permission to verify this holder?
     *
     * THIS IS THE FUNCTION DJANGO CALLS FIRST DURING VERIFICATION, before fetching anything
     * from IPFS. A verifier without permission must learn nothing at all about the holder —
     * not even whether their document is valid.
     *
     * The single comparison below covers BOTH failure cases at once:
     *     - revoked  → the expiry was set to 0, and 0 is never > block.timestamp
     *     - expired  → the expiry is in the past
     *     - never granted → the mapping default is 0, same as revoked
     *
     * A note on block.timestamp: a miner can nudge it by a few seconds, so it is not
     * suitable for anything needing second-level precision. Our access windows are days
     * long, so this is not a concern here — but students should know the limitation.
     */
    function hasAccess(address holder, address verifier) external view returns (bool) {
        return accessExpiry[holder][verifier] > block.timestamp;
    }

    /**
     * @notice When a verifier's access expires (0 means none).
     * @dev Used by the UI to show the "Expires" column.
     */
    function getAccessExpiry(address holder, address verifier) external view returns (uint256) {
        return accessExpiry[holder][verifier];
    }
}
