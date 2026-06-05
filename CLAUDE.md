# Claude notes — ddil-app

FastAPI backend + React/Vite frontend, packaged as a Databricks App. Bundle name is `ddil-app`. Default Databricks target workspace: `https://fe-vm-vdm-christophe-chieu.cloud.databricks.com` (profile `fe-vm-vdm-christophe-chieu`).

## Layout

- `src/new_intelligent_embedded_dashboard/backend/`
  - `app.py` — FastAPI entrypoint; mounted under `conf.api_prefix`.
  - `routes/` — one file per concern: `version`, `tables`, `dashboards`, `genie`, `metrics`, `preferences`, `generate`, `infusion`, `modify`, `conversations`. Wiring is in `routes/__init__.py`.
  - `services/` — domain logic. Notable: `ai_dashboard_generator.py` (LLM → dashboard config), `dashboard_manager.py` (Lakeview create/update/delete), `dashboard_modification/` (LangGraph state machine when `USE_LANGGRAPH_MODIFICATION=true`), `widgets/` (per-widget config builders + `_utils.sanitize_widget_name`), `db_service.py` (CRUD over SQLModel tables).
  - `db_tables.py` — SQLModel tables in Lakebase schema `ddil_app`: `dashboard_states`, `user_preferences`, `conversation_sessions`, `conversation_messages`. Tables are auto-created via `runtime.initialize_models()`.
  - `runtime.py` — `rt` singleton. `rt.ws` (PAT client), `rt.ws_sp` (service-principal OAuth), `rt.llm_client` (OpenAI-compatible against Databricks foundation models), `rt.get_session()` (SQLModel session).
  - `dependencies.py` — FastAPI deps: `get_obo_ws`, `get_llm_client`, `get_session`.
  - `router_backup.py` — historical, ignore.
- `src/new_intelligent_embedded_dashboard/ui/`
  - `routes/_sidebar/new-dashboard.tsx` — main page; owns generate/infusion/modify state and `dashboardRefreshSignal` to remount the embed iframe.
  - `components/dashboard/` — `DashboardEmbed`, `ActionBar`, `ReasoningPanel`, `TableSelector`, etc.
  - `lib/api.ts` — orval-generated; do not edit. Use raw `axios.get/post` for ad-hoc endpoints.
- `app.yml` — Databricks Apps runtime config (uvicorn command, env vars).
- `databricks.yml` — bundle: declares the `ddil-app` app + `ddil-app-db` Lakebase instance + `sql_warehouse` + `secret`. Required var: `warehouse_id`.

## Session/conversation state

All conversation-session state is in Lakebase — **never** an in-memory dict. The pattern in every route that uses it: `db_service.create_conversation_session(...)`, `get_conversation_session`, `update_conversation_session`, `add_user_message`, `add_agent_message`, `confirm_session`, `cancel_session`. `ConversationSessionTable.dashboard_id` is a FK to `DashboardStateTable.dashboard_id`, so call `db_service.get_or_create_dashboard_state(...)` *before* setting `dashboard_id` on a session.

## Generate / infusion / modify flow

- **Generate**: `POST /generate` runs the LLM and stages a `dashboard_config` in the session (no Lakeview write). `POST /generate/{id}/confirm` reads the staged config and calls `DashboardManager.create_dashboard(...)`. `apply=False` just cancels the session — nothing to clean up. The `USE_REACT_GENERATION` env var picks the implementation: when `true`, `services.dashboard_generation.generate_dashboard_react` runs a ReAct agent (hand-rolled tool-calling loop over `rt.llm_client`) that probes the real table — `table_overview`, `profile_column`, `run_query` via `statement_execution`, capped by a ~10-query budget — before choosing widgets; when `false` (default) the legacy single-shot `ai_dashboard_generator.generate_dashboard_background` runs. **Both paths emit the same `ai_suggestion` dict and converge on `ai_dashboard_generator.build_dashboard_from_suggestion`**, which owns all widget-builder + layout logic. The ReAct path's reason→act→observe steps are returned in `AgentResponse.context_trace` for the `ReasoningPanel`. `POST /generate/stream` is an SSE variant (`text/event-stream`) that streams those steps **live** while the agent runs: it runs the (sync) generator in a worker thread, bridges trace entries to an `asyncio.Queue` via `generate_dashboard_react(on_event=...)` + `loop.call_soon_threadsafe`, and emits `session`/`step`/`done`/`error` events (`done` carries the same payload as `/generate`). The header `X-Accel-Buffering: no` is required to defeat the Apps proxy buffering. The frontend (`new-dashboard.tsx`) consumes it with `fetch` + `ReadableStream` and renders the live trace in the "generating" view; it falls back to the blocking `POST /generate` if the stream fails. `/generate` and `/generate/stream` share `_prepare_generation`/`_run_generation`/`_finalize_generation` helpers.
- **Infusion**: `POST /infusion/preview` analyzes; `POST /infusion/{id}/confirm` writes `uiSettings` to the dashboard via `lakeview.update`.
- **Modify**: `POST /modify` analyzes (LangGraph or legacy); `POST /modify/{id}/confirm` applies. The `USE_LANGGRAPH_MODIFICATION` env var picks the implementation.

After any of those confirm endpoints succeed, the frontend bumps `dashboardRefreshSignal` so `DashboardEmbed` reloads the iframe. `handleGenieToggle` does the same.

## SDK gotchas

- `databricks.sdk` ≥ 0.74 changed `lakeview.create()` and `lakeview.update()` to take a `Dashboard` object, not loose kwargs. Always `from databricks.sdk.service.dashboards import Dashboard` and wrap.
- Widget `name` fields must match `[a-zA-Z0-9_-]+`. Always run column-derived names through `services.widgets._utils.sanitize_widget_name` (column names like `"insurance type"` will fail Lakeview validation otherwise).
- LLM JSON parsing: use `services.ai_dashboard_generator._parse_json_response()` — the model sometimes wraps output in ```` ```json ```` fences. Bumped `max_tokens` to 4000; lower truncates JSON mid-response.

## Deploy

- Profile `fe-vm-vdm-christophe-chieu` is the right one for the target workspace. Env vars `DATABRICKS_HOST` / `DATABRICKS_TOKEN` override the profile, so always prefix CLI calls with `unset DATABRICKS_HOST DATABRICKS_TOKEN;`.
- Local PyPI is blocked (Jamf `/etc/hosts` maps `pypi.org` → `127.0.0.1`). Run builds with `UV_OFFLINE=1` so uv falls back to `~/.cache/uv/`. If a new dep isn't cached, the build will fail — get on a VPN that exempts PyPI.
- `databricks bundle deploy` uploads files but **does not restart the app**. Always follow with:
  ```
  databricks apps deploy ddil-app --source-code-path "/Workspace/Users/<email>/.bundle/ddil-app/dev/files/.build" -p fe-vm-vdm-christophe-chieu
  ```
- Standard deploy command:
  ```
  cd <repo-root> && unset DATABRICKS_HOST DATABRICKS_TOKEN && UV_OFFLINE=1 \
    databricks bundle deploy -t dev --var warehouse_id=92c59e15a0fdb8f0 \
    -p fe-vm-vdm-christophe-chieu
  ```
- Workers in `app.yml` are at 2. Safe because session state is in Lakebase; if you ever add in-process state, drop to 1 first.

## Things that look like bugs but aren't

- `routes/_shared.py` does not exist — it was the in-memory session store and was deleted during the Lakebase migration. If you see imports from it, that's stale code (e.g., in `router_backup.py`).
- `ui/lib/api.ts` is generated by orval. Don't hand-edit; ad-hoc calls use raw axios.
