"""Compile and deploy TuniSovereignLedger to the configured EVM RPC.

Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)
"""

import json
import os
from pathlib import Path
import time

import solcx
from dotenv import load_dotenv
from web3 import Web3


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

SUPPORTED_CHAIN_IDS = {
    31337: "Anvil local",
    80002: "Polygon Amoy",
    421614: "Arbitrum Sepolia",
}


def validate_chain_id(chain_id: int) -> None:
    """Prevent deployment to networks not explicitly supported by this project."""
    if chain_id not in SUPPORTED_CHAIN_IDS:
        supported = ", ".join(
            f"{name} ({supported_id})"
            for supported_id, name in SUPPORTED_CHAIN_IDS.items()
        )
        raise RuntimeError(
            f"Unsupported EVM chain ID {chain_id}. "
            f"Supported networks: {supported}."
        )


def deploy() -> str:
    rpc_url = os.getenv("WEB3_RPC_URL", "http://localhost:8545")
    private_key = os.getenv("AGENT_PRIVATE_KEY", "").strip()
    if not private_key:
        raise RuntimeError("Set AGENT_PRIVATE_KEY in .env before deploying")

    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 15}))
    for attempt in range(60):
        if w3.is_connected():
            break
        if attempt == 59:
            raise ConnectionError(f"Could not connect to the EVM RPC at {rpc_url}")
        time.sleep(1)

    validate_chain_id(w3.eth.chain_id)

    version = "0.8.20"
    if version not in solcx.get_installed_solc_versions():
        solcx.install_solc(version)
    source_path = ROOT / "contracts" / "TuniSovereignLedger.sol"
    compiled = solcx.compile_source(
        source_path.read_text(encoding="utf-8"),
        output_values=["abi", "bin"],
        solc_version=version,
    )
    _, contract_interface = next(iter(compiled.items()))

    account = w3.eth.account.from_key(private_key)
    factory = w3.eth.contract(
        abi=contract_interface["abi"], bytecode=contract_interface["bin"]
    )
    transaction = factory.constructor().build_transaction(
        {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "chainId": w3.eth.chain_id,
            "gas": 3_000_000,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    if receipt.status != 1 or not receipt.contractAddress:
        raise RuntimeError(f"Contract deployment failed: {tx_hash.hex()}")

    artifact_path = ROOT / "contracts" / "build" / "TuniSovereignLedger.json"
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(
        json.dumps(
            {
                "contractName": "TuniSovereignLedger",
                "compilerVersion": version,
                "abi": contract_interface["abi"],
                "bytecode": contract_interface["bin"],
                "address": Web3.to_checksum_address(receipt.contractAddress),
                "chainId": w3.eth.chain_id,
                "deploymentTx": tx_hash.hex(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"CONTRACT_ADDRESS={Web3.to_checksum_address(receipt.contractAddress)}")
    print(f"DEPLOYMENT_TX={tx_hash.hex()}")
    print(f"CHAIN_ID={w3.eth.chain_id}")
    print(f"Artifact: {artifact_path}")
    return Web3.to_checksum_address(receipt.contractAddress)


if __name__ == "__main__":
    deploy()
