# Technical Findings
1. **Docker Volumes (Critical)**: `docker-compose.yml` mounts the entire root directory `.:/app:cached`. This is highly inefficient because it pulls all frontends (with their heavy `node_modules`), docs, and large DB backups into the backend container, increasing memory usage and I/O overhead.
2. **Multiple Frontends (High)**: Presence of 11 frontend applications in `frontend/` creates confusion. Only `blue360platform` and `bluemetrics-web` are the active Aquality Platform components.
3. **Ambiguous Entrypoint (Medium)**: `src/main.py` exists as an old CLI interface, but the actual backend runs via `uvicorn api.main:app` (from `src/api/main.py`). This causes confusion.
4. **Root Pollution (Medium)**: Over 50 files in the root folder, including `temp.bin` (which is likely EPANET binary output), large `.sql` backups (up to 10MB), and markdown files from previous audit iterations.
