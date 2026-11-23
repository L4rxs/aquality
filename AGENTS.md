# Master AI Agents & Skills Configuration

> **Plan de trabajo vigente:** antes de empezar cualquier tarea de evolución del producto, lee `docs/proximos-pasos/PLAN_MAESTRO.md` (fases, reglas, decisiones ya tomadas y estado). Si el usuario pide "la siguiente fase", es la primera `pendiente` de su tabla con las dependencias cumplidas.

This workspace is powered by an extensive library of modular AI Skills. 

## For all AI Agents (OpenCode, Codex, Roo, Cline, Cursor, Antigravity)

1. **Skills Directory**: All active skills for this project are located in the `.agents/skills/` directory.
2. **Behavior**: Before generating code or planning a feature, you MUST scan `.agents/skills/` for relevant skills based on the user's prompt. 
3. **Execution**: If a skill matches the user's intent (e.g., they ask for a FastAPI endpoint and there is a `fastapi-python` skill), you MUST read the `SKILL.md` file inside that skill folder and adhere strictly to its instructions, templates, and constraints.

## Pre-configured MCP Servers
Your environment is connected to multiple MCP Servers (Postgres, Docker, Playwright, Fetch, Git, GitHub, Codebase Memory). Use them proactively to index code, run tests in Docker, execute SQL schemas, and search the web for recent documentation.

## Frontend Development Workflow Rules
- **Fast Live Development (HMR)**: Whenever code in `frontend/blue360platform/src` is modified, do NOT execute full heavy Docker container image rebuilds (`docker compose up --build`). Instead, leverage live dev mode (`npm run dev`) or fast isolated reload so UI changes update instantly (~0.2s) in the browser without freezing the system or rebuilding Python/IA containers.

