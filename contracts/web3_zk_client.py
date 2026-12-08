"""Web3.py client for real TuniSovereignLedger commitment transactions.

Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)
"""

import hashlib
import json
import os
import secrets
from pathlib import Path

from web3 import Web3


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_PATH = REPOSITORY_ROOT / "contracts" / "build" / "TuniSovereignLedger.json"


def build_zk_salted_commitment(
    node_code: str,
    approved_units: float,
    max_quota: float,
    salt: str | None = None,
) -> str:
    """Build a salted SHA-256 quota commitment (not a zero-knowledge proof)."""
    if approved_units > max_quota:
        raise ValueError(
            f"Quota constraint violated: approved_units ({approved_units}) "
            f"> max_quota ({max_quota})"
        )
    salt = salt or secrets.token_hex(32)
    witness = f"{node_code}|{approved_units:.2f}|{max_quota:.2f}|{salt}"
    return "0x" + hashlib.sha256(witness.encode("utf-8")).hexdigest()


def _load_contract_artifact() -> dict:
    if not ARTIFACT_PATH.is_file():
        raise RuntimeError(
            "Contract artifact is missing. Run `python contracts/deploy_ledger.py` "
            "to compile and deploy TuniSovereignLedger first."
        )
    with ARTIFACT_PATH.open(encoding="utf-8") as artifact_file:
        artifact = json.load(artifact_file)
    if not artifact.get("abi"):
        raise RuntimeError("Contract artifact does not contain an ABI")
    return artifact


def anchor_commitment_on_anvil(
    node_code: str,
    governorate: str,
    agent_thread_id: str,
    approved_units: float,
    max_quota: float,
    commitment_hash: str | None = None,
) -> dict:
    """Submit and confirm a real transaction to the deployed ledger contract."""
    if approved_units > max_quota:
        raise ValueError("Quota constraint violated before contract execution")
    rpc_url = os.getenv("WEB3_RPC_URL", "http://localhost:8545")
    private_key = os.getenv("AGENT_PRIVATE_KEY", "").strip()
    if not private_key:
        raise RuntimeError("AGENT_PRIVATE_KEY must be configured")

    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 15}))
    if not w3.is_connected():
        raise ConnectionError(f"Could not connect to the EVM RPC at {rpc_url}")
    artifact = _load_contract_artifact()
    contract_address = (
        os.getenv("CONTRACT_ADDRESS", "").strip()
        or artifact.get("address", "").strip()
    )
    if not contract_address:
        raise RuntimeError(
            "CONTRACT_ADDRESS is unset and no deployed address exists in the artifact"
        )
    artifact_address = artifact.get("address")
    if artifact_address and Web3.to_checksum_address(artifact_address) != Web3.to_checksum_address(contract_address):
        raise RuntimeError(
            "CONTRACT_ADDRESS does not match the address in the compiled deployment artifact"
        )
    account = w3.eth.account.from_key(private_key)
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(contract_address),
        abi=artifact["abi"],
    )

    commitment_hash = commitment_hash or build_zk_salted_commitment(
        node_code, approved_units, max_quota
    )
    if not commitment_hash.startswith("0x") or len(commitment_hash) != 66:
        raise ValueError("commitment_hash must be a 32-byte 0x-prefixed hex string")
    allocated_units = int(round(approved_units))
    max_quota_units = int(round(max_quota))
    transaction = contract.functions.anchorZKSettlement(
        bytes.fromhex(commitment_hash[2:]),
        governorate,
        agent_thread_id,
        allocated_units,
        max_quota_units,
    ).build_transaction(
        {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "chainId": w3.eth.chain_id,
            "gas": 500_000,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    if receipt.status != 1:
        raise RuntimeError(f"Settlement transaction reverted: {tx_hash.hex()}")

    events = contract.events.SettlementAnchored().process_receipt(receipt)
    if not events:
        raise RuntimeError("Transaction succeeded without SettlementAnchored event")

    return {
        "zk_commitment_hash": commitment_hash,
        "tx_hash": tx_hash.hex(),
        "block_number": receipt.blockNumber,
        "network": f"EVM (ChainID {w3.eth.chain_id})",
        "contract_address": Web3.to_checksum_address(contract_address),
        "is_verified_on_chain": True,
        "public_inputs": {
            "governorate": governorate,
            "approved_units": approved_units,
            "max_quota": max_quota,
            "range_check_passed": allocated_units <= max_quota_units,
        },
    }
