# Final submission folder

Place the two exported presentation files and the recorded demonstration in this folder before creating the archive:

- `presentation.pptx` — editable slide deck.
- `presentation.pdf` — PDF export of the same deck (if required by the instructor).
- `demo.mp4` — 5–10 minute end-to-end recording.

## Recording checklist

1. Start the local stack with `docker compose up --build`.
2. Confirm the API, database, contract deployer, dashboard and n8n are ready.
3. Import `workflows/tunisovereign_n8n_boundary_workflow.json` in n8n and activate **TuniSovereign Boundary Alert Intake**.
4. Use a registered node and an account with the required role for live agent execution.
5. Show the governorate reference map, telemetry/anomaly view, agent trace, boundary workflow execution and transaction receipt.
6. Clearly label synthetic demo readings. Do not expose credentials or private keys.
7. Play the exported MP4 once to check audio and readability.

## Archive safety

Include the source code, README, Docker Compose file, workflow JSON, UML diagram sources, demo run sheet, presentation and video. Exclude `.git/`, `.env`, virtual environments, caches, generated build output, credentials and private keys.

## Technical claims to preserve

- The ledger currently anchors a salted SHA-256 commitment and quota witness; it is **not** a cryptographic zero-knowledge proof.
- The n8n workflow definition is provided as JSON, but it must be imported and activated for a live run. The editor/webhook port is bound to `127.0.0.1:5678` and is intended for local access only.
- The gRPC listener uses plaintext gRPC and is bound to host loopback in the supplied Compose configuration. Configure TLS/mTLS before remote deployment.
- CI validation of tests and Compose configuration does not, by itself, prove that every external integration is running end to end.

Before submission, confirm that `presentation.pptx`, `presentation.pdf` (if required), and `demo.mp4` are actually present in this directory and open correctly.
