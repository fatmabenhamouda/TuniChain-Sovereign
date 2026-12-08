// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "../TuniSovereignLedger.sol";

contract TuniSovereignLedgerTest {
    TuniSovereignLedger private ledger;

    function setUp() public {
        ledger = new TuniSovereignLedger();
    }

    function testStoresSettlementAndVerifierAddress() public {
        bytes32 commitment = keccak256("settlement-1");

        ledger.anchorZKSettlement(
            commitment,
            "Kasserine",
            "thread-1",
            120,
            200
        );

        (
            bytes32 storedHash,
            string memory governorate,
            string memory threadId,
            uint256 allocatedUnits,
            uint256 maxQuotaUnits,
            uint256 timestamp,
            address verifierAgent
        ) = ledger.settlements(commitment);

        require(storedHash == commitment, "commitment hash mismatch");
        require(
            keccak256(bytes(governorate)) == keccak256(bytes("Kasserine")),
            "governorate mismatch"
        );
        require(
            keccak256(bytes(threadId)) == keccak256(bytes("thread-1")),
            "thread id mismatch"
        );
        require(allocatedUnits == 120, "allocated units mismatch");
        require(maxQuotaUnits == 200, "quota mismatch");
        require(timestamp > 0, "timestamp not recorded");
        require(verifierAgent == address(this), "verifier address mismatch");
        require(ledger.settlementHashes(0) == commitment, "hash index mismatch");
    }

    function testRejectsQuotaBreach() public {
        bytes32 commitment = keccak256("over-quota");

        (bool success, ) = address(ledger).call(
            abi.encodeWithSelector(
                ledger.anchorZKSettlement.selector,
                commitment,
                "Kasserine",
                "thread-over-quota",
                201,
                200
            )
        );

        require(!success, "quota breach should revert");
        (,,,,, uint256 timestamp, ) = ledger.settlements(commitment);
        require(timestamp == 0, "rejected settlement must not be stored");
    }

    function testRejectsDuplicateCommitment() public {
        bytes32 commitment = keccak256("duplicate");

        ledger.anchorZKSettlement(
            commitment,
            "Gafsa",
            "thread-first",
            80,
            100
        );

        (bool success, ) = address(ledger).call(
            abi.encodeWithSelector(
                ledger.anchorZKSettlement.selector,
                commitment,
                "Gafsa",
                "thread-second",
                70,
                100
            )
        );

        require(!success, "duplicate commitment should revert");
        (,, string memory storedThreadId, , , , ) = ledger.settlements(commitment);
        require(
            keccak256(bytes(storedThreadId)) == keccak256(bytes("thread-first")),
            "duplicate attempt must not overwrite the original settlement"
        );
    }
}
