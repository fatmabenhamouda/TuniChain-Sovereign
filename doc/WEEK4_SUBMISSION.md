# Week 4 final submission pack

**Submission deadline:** Tuesday, 8 December 2026, 23:59 Africa/Tunis  
**Project:** TuniChain-Sovereign  
**Archive destination:** course submission address listed in the project brief.

## Deliverables in this repository

- Programmatic Streamlit command center: `dashboard/streamlit_command_center.py`
- Docker Compose stack: `docker-compose.yml`
- n8n boundary alert workflow: `workflows/tunisovereign_n8n_boundary_workflow.json`
- UML class diagram: `doc/diagrams/class-diagram.mmd`
- Sequence diagram source: `doc/diagrams/sequence-diagram.mmd`
- Agent settlement sequence: `doc/diagrams/agent-settlement-sequence.mmd`
- Week 4 demonstration run sheet: `doc/WEEK4_DEMO_SCRIPT.md`
- This packaging and submission checklist.

The map shows governorate reference points and never plots private node coordinates. Demo mode uses synthetic readings. Live mode needs a Django JWT and a running compose stack. The GraphQL endpoint also requires a JWT and scopes cooperative data by role. The ledger stores a salted SHA-256 commitment and quota witness, and restricts settlement writes to its owner or authorized verifier addresses. It does not implement a cryptographic zero-knowledge proof.

## Prepare and submit

1. Copy `.env.example` to `.env`, then set the database password and a working Groq key or Ollama provider. Do not include `.env` in the archive.
2. Start the stack with `docker compose up --build` and open the dashboard on port 8501.
3. In n8n at port 5678, complete first-run owner setup if prompted. Import `workflows/tunisovereign_n8n_boundary_workflow.json` through the n8n editor, then activate **TuniSovereign Boundary Alert Intake**. Confirm its production webhook path is `/webhook/tunisovereign-boundary-alert`.
4. Follow `doc/WEEK4_DEMO_SCRIPT.md` and record a 5–10 minute MP4. Add the finished recording as `submission/demo.mp4`.
5. Export the presentation from the slide outline in `doc/WEEK4_PRESENTATION_OUTLINE.md` to PDF or PPTX and add it as `submission/presentation.pdf` or `submission/presentation.pptx`.
6. Start from a clean project copy and create the archive, excluding `.git`, `.env`, caches, virtual environments, generated build output, and local secrets. Include source, docs, diagrams, workflow JSON, demo video, and presentation.
7. Open the archive and confirm the demo and presentation files are present before submitting it before the deadline.

## Final handoff status

The source implementation, workflow definition, UML source diagrams, demo run sheet, and presentation outline are in the repository. The MP4 recording and exported presentation are external capture/export steps and are not fabricated in this package. Add them under `submission/` before creating the final archive.
