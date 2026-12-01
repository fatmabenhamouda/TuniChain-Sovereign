# Member 2 — Week 3: MCP and LangGraph Integration

## MCP integration

The LangGraph workflow uses `mcp_server/mcp_client.py` over the MCP stdio
protocol. Its context node reads the governorate quota-policy Resource before
ML verification; allocation and policy nodes call the MCP quota Tools.

The client bridge:

1. Starts `mcp_server/tunisovereign_mcp.py` as an MCP stdio server.
2. Opens and initializes a `ClientSession`.
3. Reads a Resource or invokes a registered Tool.
4. Decodes the structured result for the LangGraph node.
5. Closes the server process.

## Current graph flow

```text
START
  -> darja_intake (Groq/Ollama, deterministic fallback)
  -> mcp_context (quota policy Resource)
  -> telemetry_anomaly (IsolationForest + optional rolling history)
  -> mcp_allocation <---------------------------+
  -> policy_gate -- one correction/recalculation-+
       | compliant
       v
     zk_prover (salted SHA-256 commitment)
       -> contract_execution (Web3 transaction + event check)
       -> END
       | still non-compliant
       v
     policy_rejection -> END
```

The graph uses PostgreSQL checkpoints when `AGENT_CHECKPOINT_DB_URI` is set.
The Django endpoint accepts text transcripts or base64 audio; audio is
transcribed with Groq Whisper before intent extraction.
The Django webhook loads recent telemetry, runs the graph, and persists the
agent execution, telemetry/anomaly results, and verified `OnChainZKReceipt`.

## Local execution

```bash
cp .env.example .env
# Set GROQ_API_KEY, or choose AGENT_LLM_PROVIDER=ollama.
docker compose up --build
```

Compose starts PostgreSQL, Anvil, and Redis, deploys the ledger, applies Django
migrations, and runs the API and dashboard. The MCP server is launched by the
client bridge; no manual MCP server process is needed.

## Cryptographic scope

The workflow generates a random-salted SHA-256 commitment and the contract
checks the quota bound before storing it. The current contract does not verify
a cryptographic zero-knowledge proof; the committed private witness is never
included in the transaction.
