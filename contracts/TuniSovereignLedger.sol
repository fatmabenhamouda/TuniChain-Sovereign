// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract TuniSovereignLedger {
    address public immutable owner;
    mapping(address => bool) public authorizedVerifiers;

    struct VerifiedSettlement {
        bytes32 zkCommitmentHash;
        string governorate;
        string agentThreadId;
        uint256 allocatedUnits;
        uint256 maxQuotaUnits;
        uint256 timestamp;
        address verifierAgent;
    }

    mapping(bytes32 => VerifiedSettlement) public settlements;
    bytes32[] public settlementHashes;

    event SettlementAnchored(
        bytes32 indexed zkCommitmentHash,
        string governorate,
        string agentThreadId,
        uint256 allocatedUnits,
        uint256 timestamp
    );

    event VerifierAuthorizationUpdated(address indexed verifier, bool authorized);

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner");
        _;
    }

    modifier onlyVerifier() {
        require(msg.sender == owner || authorizedVerifiers[msg.sender], "Unauthorized verifier");
        _;
    }

    function setVerifierAuthorization(address verifier, bool authorized) external onlyOwner {
        require(verifier != address(0), "Invalid verifier address");
        authorizedVerifiers[verifier] = authorized;
        emit VerifierAuthorizationUpdated(verifier, authorized);
    }

    function anchorZKSettlement(
        bytes32 _zkCommitmentHash,
        string calldata _governorate,
        string calldata _agentThreadId,
        uint256 _allocatedUnits,
        uint256 _maxQuotaUnits
    ) external onlyVerifier {
        require(_allocatedUnits <= _maxQuotaUnits, "Quota breach rejected by smart contract");
        require(settlements[_zkCommitmentHash].timestamp == 0, "Commitment already anchored");

        settlements[_zkCommitmentHash] = VerifiedSettlement({
            zkCommitmentHash: _zkCommitmentHash,
            governorate: _governorate,
            agentThreadId: _agentThreadId,
            allocatedUnits: _allocatedUnits,
            maxQuotaUnits: _maxQuotaUnits,
            timestamp: block.timestamp,
            verifierAgent: msg.sender
        });
        settlementHashes.push(_zkCommitmentHash);
        emit SettlementAnchored(_zkCommitmentHash, _governorate, _agentThreadId, _allocatedUnits, block.timestamp);
    }
}
