# Master AI Agents & Skills Configuration

This workspace is powered by an extensive library of modular AI Skills. 

## For all AI Agents (OpenCode, Codex, Roo, Cline, Cursor, Antigravity)

1. **Skills Directory**: All active skills for this project are located in the `.agents/skills/` directory.
2. **Behavior**: Before generating code or planning a feature, you MUST scan `.agents/skills/` for relevant skills based on the user's prompt. 
3. **Execution**: If a skill matches the user's intent (e.g., they ask for a FastAPI endpoint and there is a `fastapi-python` skill), you MUST read the `SKILL.md` file inside that skill folder and adhere strictly to its instructions, templates, and constraints.

## Pre-configured MCP Servers
Your environment is connected to multiple MCP Servers (Postgres, Docker, Playwright, Fetch, Git, GitHub, Codebase Memory). Use them proactively to index code, run tests in Docker, execute SQL schemas, and search the web for recent documentation.
