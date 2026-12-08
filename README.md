# 🇹🇳 TuniSovereign-AI: Multi-Protocol Django 6, Agentic Swarms, MCP & Zero-Knowledge Blockchain Starter Template

> **Official DS2 Capstone Starter Template (Academic Year 2026–2027)**  
> **Course:** *AI Engineering and Software Architecture in the Era of AI and AI Agents*  
> **Target Audience:** 3rd Year Licence in Business Intelligence (`3-BI`) & Business Information Systems (`3-BIS`)  
> **Institution:** Higher Institute of Management of Tunis (**ISG Tunis**) — University of Tunis  
> **Prepared by:** Chaouki Bayoudhi  
> **Core Stack:** Python 3.12+ (CI/Docker: 3.13) · Django 6 · DRF · Strawberry GraphQL · gRPC (`proto3`) · IsolationForest · FastMCP · LangGraph · Solidity (`Foundry Anvil`) · Web3.py · n8n · Streamlit

## 📅 Key Academic Dates (DS2 2026–2027)

| Milestone | Date & Time | Details |
| :--- | :--- | :--- |
| **Project Kickoff** | **Tuesday, November 10, 2026** | Start of the 4-Week Engineering Schedule |
| **Final Submission Deadline** | **Tuesday, December 8, 2026 at 23:59 (Tunis Time)** | Submit single `.zip` or `.rar` archive to `homework.isg@gmail.com` |
| **In-Class Oral Defenses** | **Wednesday, Dec 9 – Friday, Dec 11, 2026** | Live code walkthrough, parameter modification & individual Q&A |

## 🏗️ System Architecture Overview

**TuniSovereign-AI** is a 6-layer service-oriented and agentic reference architecture designed for Tunisian public-interest infrastructure across interior and coastal governorates (*Kasserine, Sidi Bouzid, Gafsa, Kairouan, Tozeur, Sfax, Béja*).

```text
+---------------------------------------------------------------------------------------------------+
|                   LAYER 6: PROGRAMMATIC COMMAND CENTER & BOUNDARY AUTOMATION                      |
|     Streamlit + Plotly Geospatial Cockpit (Port 8501)  |  n8n Boundary Webhook Workflows (5678)   |
+-------------------------------------------+-------------------------------------------------------+
                                            |
                    REST (JSON) / Strawberry GraphQL (/graphql/) / WebSockets
                                            v
+---------------------------------------------------------------------------------------------------+
|                 LAYER 1: MULTI-PROTOCOL DJANGO 6 CORE & CUSTOM JWT RBAC GATEWAY                   |
|  - StakeholderUser (4 Roles: COOP_MEMBER, REGIONAL_AUDITOR, NATIONAL_ADMIN, AGENT_SERVICE)        |
|  - DRF ViewSets + Custom SimpleJWT Claims (role, governorate, wallet_address)                     |
|  - Strawberry GraphQL Schema + DataLoader Batching (Zero N+1 SQL Queries)                         |
|  - gRPC Binary Servicer (proto3 on Port 50051) <--- Tunisian Diurnal Sensor Simulator (HMAC-SHA)  |
+-------------------+-----------------------------------+-------------------------------------------+
                    |                                   |
                    v                                   v
+---------------------------------------+   +-------------------------------------------------------+
| LAYER 2: DUAL ML ANOMALY & FORECAST   |   | LAYER 3 & 4: STATEFUL LANGGRAPH AGENT + FASTMCP       |
| - IsolationForest + Rolling Z-Score   |   | - Stateful graph (Intake -> MCP Context -> ML -> Gate|
| - Diurnal Semi-Arid / Cold-Chain Sim  |   |   -> Commitment -> Contract Execution)                |
| - Precision / Recall / F1 Harness     |   | - FastMCP Server (@mcp.resource & @mcp.tool)          |
+---------------------------------------+   | - 3 Modular Skills (Darja NLP, Anomaly, ZK Web3)      |
                                            +---------------------------+---------------------------+
                                                                        |
                                                       Web3.py + Salted SHA-256 Witness
                                                                        v
+---------------------------------------------------------------------------------------------------+
|              LAYER 5: SALTED HASH COMMITMENTS & SOLIDITY SMART CONTRACT                |
|  TuniSovereignLedger.sol on Local Foundry Anvil (Port 8545, ChainID 31337) or Polygon Amoy        |
|  Verifies: approved_units <= max_quota on-chain without exposing private citizen/plot coordinates |
+---------------------------------------------------------------------------------------------------+
```

## 📂 Repository Structure

```text
tunisovereign_ds2_starter_template/
├── backend/
│   └── tunisovereign_core/
│       ├── models.py                      # Django users, telemetry, executions & chain receipts
│       ├── api_rest.py                    # DRF ViewSets, custom SimpleJWT claims & Darja webhook
│       ├── schema_graphql.py              # Strawberry GraphQL schema with DataLoader batching
│       └── ml_anomaly.py                  # IsolationForest + Rolling Z-Score & Precision/Recall/F1 harness
├── protos/
│   └── tunisovereign.proto                # Contract-first Protocol Buffers (proto3) specification
├── grpc_service/
│   └── server.py                          # Binary gRPC server (StreamTelemetry & TriggerUrgentAudit)
├── simulator/
│   └── tunisian_simulator.py              # Multi-governorate diurnal telemetry & anomaly stream generator
├── mcp_server/
│   └── tunisovereign_mcp.py               # Official Python FastMCP server (@mcp.resource & @mcp.tool)
├── agent/
│   ├── langgraph_agent.py                 # Stateful LangGraph and PostgreSQL checkpoints
│   ├── llm_client.py                      # Groq/Ollama Darja extraction with rules fallback
│   └── skills/
│       └── tunisovereign_skills.py        # 3 modular skills: DarjaDialectParser, TelemetryAnomaly, ZKSettlement
├── contracts/
│   ├── TuniSovereignLedger.sol            # Solidity ^0.8.20 smart contract enforcing quota compliance
│   ├── deploy_ledger.py                   # Compile and deploy to the configured EVM RPC
│   └── web3_zk_client.py                  # Web3.py signed transaction & salted commitment
├── workflows/
│   └── tunisovereign_n8n_boundary_workflow.json  # Ready-to-import n8n webhook & alert workflow
├── dashboard/
│   └── streamlit_command_center.py        # Interactive Streamlit + Plotly Command-Center Dashboard
├── docker-compose.yml                     # Postgres, Redis, Anvil, deployer, Django API, n8n, UI
├── Dockerfile                             # Python 3.13 container image definition
├── requirements.txt                       # Python dependencies anchored on Django >= 6.0
├── .env.example                           # Environment template for Django, Postgres, Groq/Ollama & Web3
└── LICENSE                                # MIT License
```

## 📐 Architecture documentation

The repository includes editable Mermaid diagrams and the comparison matrices used to justify the architecture:

- [Domain class diagram](doc/diagrams/class-diagram.mmd)
- [End-to-end agent sequence diagram](doc/diagrams/sequence-diagram.mmd)
- [Protocol and agent comparison matrices](doc/diagrams/comparison-matrices.md)
- [Generated Django model diagram](doc/diagrams/models-generated.png)

The class diagram follows the Django domain models. The sequence diagram documents the authenticated Darja-intent workflow from request validation through LangGraph, MCP policy checks, anomaly analysis and optional on-chain settlement.

**Blockchain terminology:** the current implementation anchors a salted SHA-256 hash commitment and checks the quota condition in the Solidity contract. It does not implement a cryptographic zero-knowledge proof (ZKP).

## gRPC authentication boundary

The gRPC service requires `GRPC_INGESTION_HMAC_SECRET` to verify each telemetry packet's HMAC-SHA256 signature over the canonical fields `node_code|governorate|metric_type|value(2 decimals)|iso_timestamp`. The simulator reads the same secret from the environment. Missing configuration fails closed, and invalid signatures are rejected before database writes.

`TriggerUrgentAudit` requires gRPC metadata `authorization: Bearer <GRPC_AUDIT_API_TOKEN>`, validates that the requested node exists, and rejects empty audit reasons. Use a separate high-entropy token. The Compose port is bound to host loopback (`127.0.0.1:50051`); do not expose this plaintext gRPC listener to an untrusted network. For remote deployment, configure TLS/mTLS and rotate credentials through a secret manager.

## Authentication boundary note

SimpleJWT bearer-token authentication is configured for Django REST Framework endpoints. The current `/graphql/` route uses Strawberry's default Django view and therefore relies on Django session authentication; the REST JWT configuration is not automatically applied to that view. The GraphQL resolver enforces role-based data filtering only after Django has populated an authenticated `request.user`. Do not assume a REST bearer token authenticates GraphQL until an explicit JWT bridge and integration tests are added.

## 🚀 Quickstart Guide

### Option A: Containerized Stack with Docker Compose

1. **Copy the environment template:**
   ```bash
   cp .env.example .env
   ```
   Set a real `GROQ_API_KEY`, or choose `AGENT_LLM_PROVIDER=ollama` and ensure the local Ollama model is available. Keep the PostgreSQL checkpoint URI and Anvil RPC aligned with where the API runs. Replace the Django secret and database password. Generate two independent high-entropy secrets for `GRPC_INGESTION_HMAC_SECRET` and `GRPC_AUDIT_API_TOKEN`; never reuse the example placeholders or commit real secrets. `.env.example` includes Anvil's publicly documented first development account key so the local contract deployer can start without extra setup; it is intentionally public and must only be used with the local Anvil chain. Never use it on a public network or with real funds.

2. **Build and launch all services (PostgreSQL, Redis, Anvil, contract deployment, Django API, n8n, and Streamlit):**
   ```bash
   docker compose up --build
   ```
   Compose compiles and deploys the ledger, shares its ABI with the API and dashboard, applies Django migrations, and enables PostgreSQL-backed LangGraph checkpoints.

3. **Access running endpoints:**
   - **Streamlit Command Center:** `http://localhost:8501`
   - **Django API:** `http://localhost:8000`
   - **Foundry Anvil Local EVM RPC:** `http://localhost:8545` (`ChainID: 31337`)
   - **gRPC service:** `localhost:50051` (host loopback only; configure both gRPC secrets first)\n   - **n8n Boundary Workflow Editor:** `http://localhost:5678`

4. **Run the agent endpoint:** authenticate to `/api/auth/login/`, then send a bearer token to `POST /api/v1/darja-intent/` with a registered `node_code` and telemetry values. Active cooperative members, national admins, and the agent service role can execute it. Provide `darja_input` text, or send `audio_base64` to transcribe with Groq Whisper before LLM intent extraction.

5. **Import the n8n boundary workflow:** open n8n at `http://localhost:5678`, choose **Import from File**, and select `workflows/tunisovereign_n8n_boundary_workflow.json`. Activate the imported workflow. Its production webhook URL is `http://localhost:5678/webhook/tunisovereign-boundary-event` (use `http://localhost:5678/webhook-test/tunisovereign-boundary-event` while testing in the editor).

   Send a JSON POST body such as:
   ```json
   { "severity": "CRITICAL", "event_id": "demo-001", "tx_hash": "0x..." }
   ```
   The workflow branches on `body.severity` and returns an HTTP 202 acknowledgement for CRITICAL events or HTTP 200 for other events. This is an event-intake and acknowledgement boundary only: it does not yet send email/SMS, fetch weather, or receive automatic outbound events from Django. The Django code currently has no external-context endpoint or outbound n8n webhook integration.

### Option B: Local Python Virtual Environment (Step-by-Step Verification)

1. **Use Python 3.12 or newer (Python 3.13 is the tested Docker/CI target), then create and activate a virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Compile the Protocol Buffers (`proto3`) schema into Python gRPC stubs:**
   ```bash
   python -m grpc_tools.protoc \
     -I./protos \
     --python_out=./grpc_service \
     --grpc_python_out=./grpc_service \
     ./protos/tunisovereign.proto
   ```

3. **Run the Tunisian Governorate Telemetry Simulator:**
   ```bash
   python simulator/tunisian_simulator.py
   ```

4. **Run the `IsolationForest` ML Anomaly Benchmark (`Precision`, `Recall`, `F1-Score`):**
   ```bash
   python backend/tunisovereign_core/ml_anomaly.py
   ```
   *Sample Output:*
   ```text
   ML Anomaly Evaluation Metrics: {'samples': 500, 'injected_anomalies': 40, 'detected_anomalies': 44, 'precision': 0.9091, 'recall': 1.0, 'f1_score': 0.9524, 'isolation_forest': {'detected_anomalies': 40, 'precision': 1.0, 'recall': 1.0, 'f1_score': 1.0}, 'rolling_z_score': {'detected_anomalies': 34, 'precision': 0.8824, 'recall': 0.75, 'f1_score': 0.8108}, 'combined': {'detected_anomalies': 44, 'precision': 0.9091, 'recall': 1.0, 'f1_score': 0.9524}, 'rolling_window': 24, 'z_score_threshold': 3.0}
   ```

5. **Execute the End-to-End Stateful `LangGraph` Agent + `FastMCP` + ZK Blockchain Settlement Loop:**
   ```bash
   python agent/langgraph_agent.py
   ```
   This direct command expects PostgreSQL and a deployed contract artifact. Use Docker Compose for a complete local stack; it starts Anvil, deploys the contract, and shares the artifact with the API and dashboard.
   *Sample Output:*
   ```text
   [TuniSovereign-AI Agent | Thread ds2-kasserine-2026-001] Parsed Darja request for Kasserine (Node KAS-SBEITLA-PLOT-04). Anomaly status: CRITICAL (confidence=0.841). MCP approved 3200.0 units (<= 4200.0 max quota). Anchored ZK Commitment 0x7b98ec43b497351b... in Tx 0x3f8a901c2d4e6f8a...
   ```

6. **Launch the Interactive Command-Center Cockpit:**
   ```bash
   streamlit run dashboard/streamlit_command_center.py
   ```

## 🌍 The 8 Tunisian National Impact Tracks

Every student group (4 students) implements the unified 6-layer **Django 6** architecture applied to **Track 01 (Default Flagship)** or one of the 8 Tunisian National Impact Tracks:

| Track | Code Name | Tunisian Socio-Economic Domain & Core Mission |
| :---: | :--- | :--- |
| **Track 01** | **TunicChain-Sovereign** *(Flagship)* | Autonomous ZK Water, SONEDE/GDA Aquifer & Agricultural Cooperative Network for Interior Governorates |
| **Track 02** | **PharmaSovereign-TN** | Autonomous ZK Drug Authenticity, PCT Cold-Chain Telemetry & Anti-Shortage Protocol |
| **Track 03** | **TuniRemit-DAO** | Autonomous Diaspora Remittance-to-Capital Swarm & Regional Micro-Syndicate Engine |
| **Track 04** | **Baladiya-Trust** | Participatory Municipal Budgeting, Quadratic Funding & Geo-Verified Public Works Engine |
| **Track 05** | **Tunihara-MedGuard** | Predictive CNAM Subsidized Chronic-Care Medication Guard & Epidemiological Forecaster |
| **Track 06** | **TuniSkill-DID** | Autonomous University-to-Industry Skills-Mismatch Auditor & W3C Verifiable Credential Marketplace |
| **Track 07** | **SolarSouk-STEG** | Autonomous Agrivoltaic & Rooftop Solar Micro-Grid Balancing & ZK Carbon-Credit Cooperative |
| **Track 08** | **SoukElFallah-FairTrade** | Autonomous Olive-Oil, Dates & Cereal Anti-Speculation, Price-Stabilization & Export Traceability |

## 🗓️ Structured 4-Week Engineering Roadmap (Nov 10 – Dec 8, 2026)

- **Week 1 (Nov 10 – Nov 17, 2026) — Multi-Protocol Django 6 Foundation (`REST + GraphQL + gRPC + Auth`):**
  Initialize PostgreSQL/Redis in `docker-compose.yml`, custom `StakeholderUser` (4 roles), UML Class & Sequence Diagrams, custom `SimpleJWT` endpoints, DRF ViewSets, Strawberry GraphQL with `DataLoader`, and `grpcio` telemetry ingestion.
- **Week 2 (Nov 18 – Nov 24, 2026) — ML Anomaly Engine, Custom `FastMCP` Server & Modular Skills:**
  Implement `IsolationForest` + Rolling Statistical Z-Score anomaly detection with Precision/Recall/F1 evaluation, expose domain `@mcp.resource()` and `@mcp.tool()` endpoints via `FastMCP`, and unit-test the 3 modular Agent Skills.
- **Week 3 (Nov 25 – Dec 1, 2026) — Stateful `LangGraph` Agent & Solidity Settlement:**
  Run the ordered intake → MCP policy context → ML verification → policy gate → salted commitment → contract execution graph. Configure Groq (`llama-3.3-70b-versatile`) or local Ollama for Darja intent extraction; invalid or unavailable LLM responses fall back to the deterministic parser. LangGraph checkpoints use PostgreSQL when `AGENT_CHECKPOINT_DB_URI` is set. The authenticated Django webhook loads recent node telemetry, runs the workflow, and stores the execution and verified chain receipt. The ledger checks quota and anchors a salted SHA-256 commitment; this hash commitment is not a cryptographic zero-knowledge proof.
- **Week 4 (Dec 2 – Dec 8, 2026) — Command-Center Dashboard, `n8n` Boundary Automation & Packaging:**
  Connect the live Governorate Map, Telemetry Charts, Agent Trace Console, and On-Chain Verifier in Streamlit/Web UI, import `workflows/tunisovereign_n8n_boundary_workflow.json`, record the 5–10 min `.mp4` demo video, and submit by **Tuesday, December 8, 2026 at 23:59**.

## 📊 20-Point Evaluation Rubric Summary

| Section | Architectural Component | Points |
| :--- | :--- | :---: |
| **1** | **UML Modeling & Architectural Justification** (Class Diagram, Sequence Diagram, Protocol & Agent Comparison Matrices) | **2.50** |
| **2** | **Django 6 Core, Custom JWT RBAC & Multi-Protocol API Layer** (DRF REST + Strawberry GraphQL `DataLoader` + `gRPC` `proto3`) | **4.00** |
| **3** | **ML Anomaly Detection & Forecasting Engine** (`IsolationForest` + Z-Score/Forecasting + Precision/Recall/F1 Benchmark) | **2.50** |
| **4** | **Stateful `LangGraph` Loop, Custom `FastMCP` Server & 3 Modular Agent Skills** | **3.00** |
| **5** | **Blockchain Smart Contract (`TuniSovereignLedger.sol`) & Salted Hash Commitment Layer** | **1.50** |
| **6** | **Programmatic Dashboard, Real-Time Streaming, `n8n` Boundary Automation & Docker Reproducibility** | **1.50** |
| **7** | **Individual Oral Defense, Live Code Walkthrough & Q&A Mastery** | **5.00** |
| **Total** | **DS2 Capstone Total Score** | **20.00** |

## 📬 Submission Instructions

Send a single compressed archive (`.zip` or `.rar`) to **`homework.isg@gmail.com`** before **Tuesday, December 8, 2026 at 23:59 (Tunis Time)** with the subject line:
```text
[DS2 2026-2027 - Track #X] Track Name - [Section: BI1/BI2/BIS1/BIS2] - [Group Number & Members]
```
Your archive must include:
1. Complete executable source code, `docker-compose.yml`, and `README.md`.
2. Presentation slides (`.pptx` and `.pdf`) containing your UML diagrams, architecture diagrams, comparison matrices, screenshots, and F1 evaluation metrics.
3. A 5–10 minute end-to-end demonstration video (`.mp4`).

**Author & Coordinator:** Chaouki Bayoudhi — Higher Institute of Management of Tunis (ISG Tunis), University of Tunis.
