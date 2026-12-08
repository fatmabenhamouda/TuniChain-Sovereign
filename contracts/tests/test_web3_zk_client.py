"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import json
from types import SimpleNamespace

import pytest

from contracts import web3_zk_client


def test_commitment_uses_random_salt_by_default():
    first = web3_zk_client.build_zk_salted_commitment("NODE-1", 100, 200)
    second = web3_zk_client.build_zk_salted_commitment("NODE-1", 100, 200)

    assert first.startswith("0x")
    assert len(first) == 66
    assert first != second


def test_commitment_rejects_quota_breach():
    with pytest.raises(ValueError, match="Quota constraint"):
        web3_zk_client.build_zk_salted_commitment("NODE-1", 201, 200)


def test_anchor_submits_transaction_and_verifies_contract_event(monkeypatch, tmp_path):
    tx_hash = SimpleNamespace(hex=lambda: "0x" + "d" * 64)
    submitted = {}

    class FakeAccount:
        address = "0x1111111111111111111111111111111111111111"

        @staticmethod
        def sign_transaction(transaction):
            submitted["transaction"] = transaction
            return SimpleNamespace(raw_transaction=b"signed")

    class FakeFunction:
        def build_transaction(self, transaction):
            submitted["contract_transaction"] = transaction
            return {"data": "anchor"}

    class FakeContract:
        class Functions:
            @staticmethod
            def anchorZKSettlement(*args):
                submitted["contract_args"] = args
                return FakeFunction()

        functions = Functions()
        events = SimpleNamespace(
            SettlementAnchored=lambda: SimpleNamespace(
                process_receipt=lambda receipt: [object()]
            )
        )

    class FakeEth:
        account = SimpleNamespace(from_key=lambda key: FakeAccount())
        chain_id = 31337
        gas_price = 1

        @staticmethod
        def contract(**kwargs):
            submitted["contract"] = kwargs
            return FakeContract()

        @staticmethod
        def get_transaction_count(address):
            return 0

        @staticmethod
        def send_raw_transaction(raw):
            submitted["raw_transaction"] = raw
            return tx_hash

        @staticmethod
        def wait_for_transaction_receipt(transaction_hash, timeout):
            return SimpleNamespace(status=1, blockNumber=44)

    class FakeWeb3:
        eth = FakeEth()

        def __init__(self, provider):
            pass

        @staticmethod
        def HTTPProvider(url, request_kwargs):
            return url

        @staticmethod
        def to_checksum_address(address):
            return address

        @staticmethod
        def is_connected(self=None):
            return True

    monkeypatch.setattr(web3_zk_client, "Web3", FakeWeb3)
    artifact_path = tmp_path / "TuniSovereignLedger.json"
    artifact_path.write_text(
        json.dumps({"abi": [{"name": "anchorZKSettlement"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(web3_zk_client, "ARTIFACT_PATH", artifact_path)
    monkeypatch.setenv("CONTRACT_ADDRESS", "0x2222222222222222222222222222222222222222")
    monkeypatch.setenv("AGENT_PRIVATE_KEY", "0xtest")

    result = web3_zk_client.anchor_commitment_on_anvil(
        node_code="NODE-1",
        governorate="Gafsa",
        agent_thread_id="thread-1",
        approved_units=100,
        max_quota=200,
        commitment_hash="0x" + "a" * 64,
    )

    assert result["tx_hash"] == "0x" + "d" * 64
    assert result["block_number"] == 44
    assert result["is_verified_on_chain"] is True
    assert submitted["raw_transaction"] == b"signed"


@pytest.mark.parametrize(
    ("chain_id", "network_name"),
    [
        (31337, "Anvil local"),
        (80002, "Polygon Amoy"),
        (421614, "Arbitrum Sepolia"),
    ],
)
def test_deployment_accepts_documented_chain_ids(chain_id, network_name):
    web3_zk_client  # Keep this module's imports explicit for the test suite.
    from contracts import deploy_ledger

    deploy_ledger.validate_chain_id(chain_id)
    assert deploy_ledger.SUPPORTED_CHAIN_IDS[chain_id] == network_name


@pytest.mark.parametrize("chain_id", [1, 5, 137, 11155111, 999999])
def test_deployment_rejects_unsupported_chain_ids(chain_id):
    from contracts import deploy_ledger

    with pytest.raises(RuntimeError, match="Unsupported EVM chain ID"):
        deploy_ledger.validate_chain_id(chain_id)
