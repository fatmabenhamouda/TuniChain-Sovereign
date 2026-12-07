# Final presentation outline

Export this outline as a 7-slide deck for the oral defense. Use the existing editable Mermaid diagrams in `doc/diagrams/` as diagram sources.

1. **TuniChain-Sovereign** — Tunisian cooperative water monitoring and accountable allocation. Include team/course details.
2. **The operating problem** — fragmented sensor data, slow anomaly escalation, and the need to audit quota decisions. State the project scope and distinguish implemented functions from future integrations.
3. **Architecture** — six layers from Django multi-protocol ingress to Streamlit and n8n. Show service boundaries and the local Anvil network.
4. **Data model and agent loop** — include the class diagram and `doc/diagrams/agent-settlement-sequence.mmd`.
5. **Programmatic command center** — map, live telemetry/anomaly series, agent trace console, and transaction verifier. Label demo data as synthetic wherever shown.
6. **Technology comparison** — editable table comparing REST, GraphQL, and gRPC by payload/consumer/strength; compare rule fallback with LLM parsing by availability/interpretation; compare off-chain recommendation with on-chain receipt by role/auditability. Keep claims qualitative unless measurements are produced during the demo.
7. **Boundary automation, limits, and next steps** — n8n severity workflow, recording evidence, current constraints, and deployment steps. Disclose that the ledger anchors a salted SHA-256 commitment and quota witness rather than a cryptographic zero-knowledge proof.

## Source material

- `README.md` for project scope and architecture.
- `doc/diagrams/class-diagram.mmd` for the Django domain model.
- `doc/diagrams/sequence-diagram.mmd` for the registration example.
- `doc/diagrams/agent-settlement-sequence.mmd` for the dashboard-to-ledger flow.
- `doc/WEEK4_DEMO_SCRIPT.md` for a live walkthrough sequence.
