# Local Jarvis Assistant

A local-first personal AI assistant built in staged increments. It uses Ollama on your machine and is designed so the core agent can later be used from a terminal, Streamlit, or web interface.

## Current stage: 7 — end-to-end safety verification

Stage 6 adds plugin-based local desktop automation. Every screen read is Tier 0, known/allowlisted app launches are Tier 1, and all typing, clicking, and window control actions are Tier 2.

## Layout

- `jarvis/core/` — agent orchestration, LLM client, permissions, and memory services.
- `jarvis/interface/` — user interfaces; the terminal REPL will live here.
- `jarvis/tools/` — tool definitions exposed to the agent.
- `jarvis/plugins/` — independently installable desktop application skills.
- `config/settings.yaml` — model, agent, search, memory, and local-path settings.
- `config/permissions.yaml` — editable app/folder allowlists and remembered Tier 1 approvals.
- `data/` — ignored local databases, vector store, and cached pages.
- `logs/` — ignored local permission audit log.

## Setup now

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows PowerShell: .venv\\Scripts\\Activate.ps1
   ```

2. Install the Python packages:

   ```bash
   pip install -r requirements.txt
   ```

3. For Stage 2, install and start [Ollama](https://ollama.com/), then pull the configured model:

   ```bash
   ollama pull llama3.1:8b
   ```

   Choose a different local model by changing `llm.model` in `config/settings.yaml` (for example `phi3:mini` or `mistral:7b`) and pull that tag with Ollama.

4. Start the assistant:

   ```bash
   python -m jarvis
   ```

   The terminal interface streams tokens as Ollama generates them. Type `/quit` or `/exit` to close it. If Ollama is not reachable or the selected model is missing, it prints a specific local remediation command rather than failing with a traceback.

## How Stage 2 is structured

- `jarvis.core.llm.query_llm(prompt, context, tools)` is the single local Ollama boundary. It handles streamed chunks, errors, model settings, and forwards a future tool schema without executing it.
- `jarvis.core.agent.ChatAgent` owns in-memory conversation context and calls the LLM layer. A future UI will use this class instead of talking to Ollama directly.
- `jarvis.interface.terminal` owns only `input`/`print`, so replacing it with a graphical interface will not require a core-agent rewrite.

## Stage 3 safety model

Every future tool must use `@requires_permission(...)` and accept a keyword-only `permission_manager`. The decorator fails closed if a manager is omitted, so a future tool cannot silently skip safety checks.

- **Tier 0:** read-only actions execute without a prompt or audit request.
- **Tier 1:** known app/file actions are explained in plain language and prompted once per session. `yes` is remembered in memory for the active session; `always allow this` also records the specific app or folder in `config/permissions.yaml`.
- **Tier 2:** modifications, messages, purchases, software installation, and application typing/clicking are explained, prompted, and logged every single time. They cannot be permanently allowed.

Permission requests, approvals, denials, and persistent-approval choices append to `logs/permissions-audit.jsonl`. This file is local and ignored by Git. You can directly edit `config/permissions.yaml` to remove remembered permissions at any time.

## Stage 4: self-hosted web access

`web_search(query)` queries the local SearXNG JSON endpoint and returns only title, URL, and snippet. `fetch_page(url)` uses `requests` and BeautifulSoup to remove navigation, scripts, styling, and other boilerplate, returning readable text capped at 12,000 characters. If the static text is sparse, it falls back to headless Playwright rendering. Both are Tier 0 tools and are still passed through `@requires_permission`, which verifies that read-only calls auto-pass without prompting or audit events.

### Start SearXNG manually

1. Change `secret_key` in `docker/searxng/settings.yml` to a long random value.
2. Start the local-only service:

   ```bash
   docker compose -f docker/searxng/docker-compose.yml up -d
   ```

3. Verify the endpoint is available at `http://localhost:8080/search?q=test&format=json`.
4. Install the browser only if a JavaScript-heavy page needs it:

   ```bash
   playwright install chromium
   ```

Fetched pages are cached in `data/cache/pages` for the `search.fetch_cache_hours` value in `config/settings.yaml` (12 hours by default). Delete that directory to force fresh downloads.

## Stage 5: memory and review controls

- Every complete chat message is written to the `conversation_history` SQLite table with its UTC timestamp, role, content, and session ID.
- User-approved facts are embedded and stored in the local ChromaDB collection named in `config/settings.yaml`. Relevant facts are recalled before each answer as read-only Tier 0 context.
- Saving, editing, and deleting facts are Tier 2 actions, so they always require confirmation. Use `/remember <fact>` to save one explicitly.
- Use `/memories` to list saved facts, `/memories edit <id> <replacement fact>` to change one, and `/memories delete <id>` to remove one. Edit/delete operations always prompt.

ChromaDB may download its local embedding model the first time it creates a collection; that is a one-time local setup requirement, not a paid API call.

## Stage 6: desktop automation and app plug-ins

`jarvis/plugins/` holds one module per supported application (`notepad`, `chrome`, and `file_explorer` are included examples). Each declares its app name, expected window title, and platform-specific launch command. Add a module and register it in `jarvis/plugins/registry.py` to support another app without changing the safety or agent core.

- `open_app(app_name)` starts a registered app without a shell. Add its stable name to `allowlisted_apps` in `config/permissions.yaml` to make it a Tier 1 action; otherwise it is Tier 2.
- `read_screen()` makes a local screenshot and runs local Tesseract OCR; it is Tier 0.
- `control_app(app_name, action, target)` focuses the app, calls `read_screen()` first, then types, presses, hotkeys, or clicks. It is Tier 2 every time, even for allowlisted apps.

Install the native **Tesseract OCR** program and put it on `PATH`. On Linux, install `wmctrl` for window focus. On Windows, `pywin32` is installed from `requirements.txt`; on macOS, the built-in `osascript` focus route is used. Desktop automation is intended for an active local graphical session, not a headless server.

## Stage 7: end-to-end workflow test

`research_remember_and_open()` is a small reference orchestration for the task “research a topic, remember the best result, then open an app and type the source.” It performs these steps in order:

1. Tier 0 `web_search` obtains the best local SearXNG result without a prompt.
2. Tier 2 `save_memory` clearly asks before adding that result to long-term memory.
3. `open_app` is Tier 1 only when the app is in `allowlisted_apps`; otherwise it is Tier 2.
4. Tier 2 `control_app` clearly asks before it focuses the application, reads the screen, and types the source.

The orchestration never calls privileged implementation details directly: every step goes through its public permission-decorated tool. The automated test uses deterministic local fakes for SearXNG, ChromaDB, and desktop I/O while asserting the complete search → memory → open → control sequence.

## Native agent loop

The terminal assistant now sends the schemas for the registered tools to Ollama on every turn. Ollama can answer directly, call one or more tools, or ask a clarification question. When it calls a tool, the core agent records the tool result as a `tool` message and asks the model to continue; this repeats for at most `agent.max_tool_steps` (seven by default). Tool schemas are registered centrally, and the dispatcher injects the `PermissionManager` rather than exposing a way for the model to bypass it.

## Later manual dependencies

- **Stage 4:** Docker is needed to host SearXNG, and `playwright install chromium` installs the browser used for JavaScript-heavy pages.
- **Stage 5:** ChromaDB stores embeddings locally. Its embedding model may be downloaded on first use.
- **Stage 6:** install the native Tesseract executable and ensure it is on `PATH`; Windows desktop controls additionally use `pywin32`.

Do not proceed beyond this stage until the scaffold and configuration above look right for your machine.
