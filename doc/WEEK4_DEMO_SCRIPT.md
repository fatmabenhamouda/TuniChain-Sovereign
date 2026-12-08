# End-to-end demo run sheet (target: 7 minutes)

## Before recording

- Start the project with `docker compose up --build` and wait for the API, database, contract deployer, dashboard, and n8n services.
- Activate the imported n8n workflow in the n8n editor. Verify the production webhook path is `tunisovereign-boundary-alert`.
- Sign in to the dashboard with an account permitted to execute agent settlements and a registered node code. Confirm the account has cooperative membership or the national admin / agent service role.
- Keep API keys, passwords, and private keys off screen. Use a local Anvil chain for the recording.

## Recording sequence

1. **Opening and architecture (0:00–0:45).** Name the water-cooperative use case. Show the six-layer project architecture and the roles of Django, the anomaly engine, LangGraph/MCP, the ledger, Streamlit, and n8n.
2. **Governorate map (0:45–1:35).** Open the command center and point out the governorate reference markers. Explain that the map avoids plot-level coordinates. If the database is empty, use demo mode and say the readings are synthetic.
3. **Telemetry and anomaly timeline (1:35–2:35).** Select moisture, temperature, and flow. Show the recent series, node filtering, and persisted anomaly event table. Distinguish synthetic demo data from API data.
4. **Darja agent (2:35–4:30).** In live mode, enter the prepared Darja request for a registered node and run the loop. Show parsed intent, anomaly assessment, MCP allocation, policy gate, skills trace, and final explanation. If voice transcription is configured, submit a short voice note; otherwise demonstrate text input.
5. **Boundary automation (4:30–5:20).** For a high or critical agent result, show the dashboard forwarding the payload to n8n. Open the n8n execution and show the severity branch plus the recorded node, summary, and transaction reference. Do not claim that an external SMS/email channel sends messages unless one has been configured.
6. **Ledger verification (5:20–6:15).** Show the transaction hash, commitment, block, and the dashboard's RPC verification. State clearly that the current commitment is salted SHA-256 with a quota witness, not a cryptographic ZK proof.
7. **Close (6:15–7:00).** Recap what the demonstration ran end to end and name any integrations that require credentials or external services.

## Capture notes

Keep the screen at readable zoom, narrate what is live versus simulated, and avoid showing credentials. Record 5–10 minutes, export MP4, play the exported file once to check audio and legibility, then save it to `submission/demo.mp4`.
