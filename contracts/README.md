# Smart contract development setup

This directory contains `TuniSovereignLedger.sol`. The Foundry project is configured at the repository root in `foundry.toml`; generated build files stay in the ignored `out/` directory.

## Local development

1. Install Foundry using its official installer, then open a new terminal so `forge` and `anvil` are available.
2. Start the local chain from the repository root:

   ```sh
   anvil --host 127.0.0.1 --port 8545 --chain-id 31337
   ```

   For the Docker stack, use `docker compose up anvil-blockchain`; the dashboard reaches it at `http://anvil-blockchain:8545`.
3. Compile the contract from the repository root:

   ```sh
   forge build
   ```

The Anvil accounts and private keys are public test credentials. Use them only on the disposable local chain. Never fund them or reuse their keys on a public network. Keep real credentials out of `.env.example` and source control.

## Django/Web3 settings

Copy `.env.example` to `.env` for local configuration. `WEB3_RPC_URL` points to Anvil, while `CONTRACT_ADDRESS` is filled in after deployment. Week 3 covers deploying the contract and saving/verifying its transaction receipt in Django; this setup intentionally does not claim that a contract has already been deployed.

The ledger rejects allocations above the supplied quota and duplicate commitment hashes. Its Solidity event and public settlement mapping provide the data that the later Django receipt integration can verify.
