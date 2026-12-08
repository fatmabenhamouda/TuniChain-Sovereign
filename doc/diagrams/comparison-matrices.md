# Architectural comparison matrices — TuniSovereign-Sovereign

These matrices describe the protocols and agent components actually represented in the repository. They are architectural comparisons, not benchmark claims.

## 1. Communication protocol comparison

| Protocol / interface | Main role in this project | Data / interaction style | Strength in this context | Limitation / consideration | Project location |
|---|---|---|---|---|---|
| REST (Django REST Framework) | Authentication, CRUD resources and Darja intent webhook | HTTP requests and JSON responses | Simple, widely supported, suitable for browser/mobile clients | JSON and HTTP request-response overhead; access must be protected with JWT and role permissions | `backend/tunisovereign_core/api_rest.py`, `backend/tunisovereign_config/urls.py` |
| GraphQL (Strawberry) | Query domain data through a typed schema | Client selects fields in a GraphQL query | Flexible queries can avoid over-fetching | Requires query complexity and authorization controls; DataLoader claims must be verified against implementation | `backend/tunisovereign_core/schema_graphql.py` |
| gRPC (Protocol Buffers) | Telemetry ingestion and service-to-service calls | Contract-first binary RPC using proto3 | Compact typed messages and generated client/server stubs | Less directly browser-friendly; schema/stub versions must stay aligned | `protos/tunisovereign.proto`, `grpc_service/` |
| MCP (FastMCP) | Expose quota policy context, allocation and compliance tools to the agent | Named resources, tools and prompts | Gives the agent a structured interface to domain capabilities | Tool availability and server lifecycle are separate runtime concerns | `mcp_server/tunisovereign_mcp.py`, `mcp_server/mcp_client.py` |
| Web3 / JSON-RPC | Submit and read settlement transactions on the EVM ledger | Ethereum JSON-RPC and contract calls | Anchors settlement commitments and returns transaction receipts | Requires an available RPC node, deployed contract and key management | `contracts/web3_zk_client.py`, `contracts/TuniSovereignLedger.sol` |

## 2. Agent and decision-component comparison

| Component | Responsibility | Input | Output | Decision authority / boundary | Project location |
|---|---|---|---|---|---|
| Darja intent parser (Groq / Ollama with rule fallback) | Convert a Darja request into structured intent | Darja text (or transcript after audio transcription) | Governorate and requested units in structured form | Extracts intent; does not approve quota or execute a settlement | `agent/llm_client.py` |
| Telemetry anomaly engine | Detect unusual sensor readings and produce anomaly metrics | Current moisture, temperature, flow and optional history | Anomaly flag, severity, confidence and evaluation metrics | Analytical signal; it does not authorize resource allocation | `backend/tunisovereign_core/ml_anomaly.py` |
| TelemetryAnomalySkill | Provide a skill-level anomaly assessment | Current telemetry values | Human-readable skill report | Complements the ML engine in the workflow | `agent/skills/tunisovereign_skills.py` |
| FastMCP policy tools | Retrieve policy, calculate allocation and validate quota compliance | Governorate, metric, temperature and requested / approved units | Policy context, recommended units and compliance status | Deterministic policy boundary; compliance result controls whether workflow settles | `mcp_server/tunisovereign_mcp.py` |
| LangGraph orchestrator | Coordinate the ordered workflow and one policy correction cycle | Parsed intent, telemetry, MCP results and execution context | Execution trace, final explanation and settlement decision | Orchestrates components; routes compliant requests to settlement and persistent violations to rejection | `agent/langgraph_agent.py` |
| ZKContractSettlementSkill + Web3 client | Prepare a salted commitment and anchor it on-chain | Node, governorate, approved units, quota and thread ID | Commitment hash and transaction receipt | Current implementation uses salted SHA-256 commitment plus on-chain quota checks; it is not a cryptographic ZKP | `agent/skills/tunisovereign_skills.py`, `contracts/web3_zk_client.py`, `contracts/TuniSovereignLedger.sol` |

## 3. Selection rationale

- **REST** is used for user-facing authenticated endpoints and CRUD operations.
- **GraphQL** provides a query-oriented interface when clients need selected fields from related domain data.
- **gRPC** is suited to structured telemetry exchange between services.
- **MCP** standardizes how the agent accesses policy resources and domain tools.
- **Web3 JSON-RPC** is used only for blockchain interaction, not as a replacement for the application API.
- **LangGraph** coordinates the workflow; the parser, ML engine, skills and MCP tools remain separate components with distinct responsibilities.

## 4. Accuracy note

The repository names the receipt model and workflow fields with `ZK`, but the implemented privacy primitive shown in the code is a salted SHA-256 commitment. The Solidity contract checks `allocatedUnits <= maxQuotaUnits` and prevents a commitment hash from being anchored twice. No zero-knowledge proof generation or verification circuit is present in the inspected implementation. Slides and oral explanations must use the accurate term **salted hash commitment**, not claim a cryptographic ZKP.
