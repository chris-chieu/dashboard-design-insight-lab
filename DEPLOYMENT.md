# Deploying Intelligent Embedded Dashboard in your workspace

An AI-powered Databricks App that generates AI/BI (Lakeview) dashboards from a natural-language
prompt. A ReAct agent probes your data (cardinality, ranges, null rates) before choosing widgets,
streams its reasoning live, validates every generated query against the warehouse, and stages a
dashboard for review before creating it.

This guide is for an **admin deploying the app for their business users**.

## How it deploys (reusable / bring-your-own infra)

The bundle **does not create** a warehouse or database — you point it at **existing** ones you own.
The app runs as its **service principal** (no personal access token), so you grant that SP access to
the catalogs your business users should build dashboards from.

```
Admin: clone → set 2 values → deploy → grant SP → share app URL
Users: open the app → pick a table → describe the dashboard → review → create.
```

## Prerequisites

- A Databricks workspace with **Unity Catalog**, **Databricks Apps**, and **Lakebase / Database
  Instances** enabled, and **Foundation Model APIs** available in-region (default model
  `databricks-claude-sonnet-4`).
- An existing **SQL warehouse** (serverless recommended) — note its **warehouse id**.
- An existing **Lakebase (Database) instance** — note its **name**. (Create one under
  *Compute → Database Instances*; capacity `CU_1` is fine.)
- **Databricks CLI** authenticated to your workspace:
  `databricks auth login --host https://<your-workspace-host>`

## Deploy

1. **Set the Lakebase instance name** in `app.yml`:
   ```yaml
   - name: DATABRICKS_DATABASE_INSTANCE_NAME
     value: "<your-lakebase-instance-name>"
   ```
   (Optionally adjust `DATABRICKS_LLM_MODEL` and the `USE_*` feature flags.)

2. **Deploy the bundle** with your warehouse id and Lakebase instance name:
   ```bash
   databricks bundle deploy -t standalone \
     --var warehouse_id=<your-warehouse-id> \
     --var database_instance_name=<your-lakebase-instance-name> \
     [--var app_name=<your-app-name>]    # defaults to ddil-app-standalone
   ```

3. **Start the app and deploy the code:**
   ```bash
   APP=ddil-app-standalone   # or your --var app_name
   ME=$(databricks current-user me | sed -n 's/.*"userName": *"\([^"]*\)".*/\1/p')
   databricks apps start "$APP"
   databricks apps deploy "$APP" \
     --source-code-path "/Workspace/Users/$ME/.bundle/ddil-app-standalone/standalone/files/.build"
   ```

4. **Grant the app's service principal access to your data.** Use the helper — it looks up the
   app's service principal and grants it `USE CATALOG, USE SCHEMA, SELECT` on each catalog:
   ```bash
   # dry run (prints the GRANT statements):
   scripts/grant_app_access.sh "$APP" <your-warehouse-id> <catalog> [more catalogs...]
   # execute them:
   scripts/grant_app_access.sh "$APP" <your-warehouse-id> <catalog> --apply
   ```
   The SP only sees catalogs you grant it — this scopes the app's data access. (The public
   `samples` catalog works with no grant, handy for a first smoke test.)

   <details><summary>Manual equivalent</summary>

   ```bash
   databricks apps get "$APP"   # note the service principal application (client) id
   ```
   ```sql
   GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG <your_catalog> TO `<sp-application-id>`;
   ```
   </details>

5. **Give business users access to the app** (workspace UI → the app → *Permissions* → `CAN_USE`),
   then share the app URL (`databricks apps get "$APP"` → `url`).

## Authentication model

- Authenticates as its **service principal** via OAuth credentials Databricks Apps inject
  automatically — **no PAT / secret required**.
- Data visibility = the **SP's Unity Catalog grants** (step 4). All business users of one deployment
  share that scope. Per-user data isolation isn't used: the app relies on Unity Catalog REST APIs
  that require a `unity-catalog` user-API scope which Databricks Apps cannot currently request.

## Configuration (`app.yml`)

| Env var | Purpose |
| --- | --- |
| `DATABRICKS_WAREHOUSE_ID` | Injected from the bound `sql_warehouse` resource — leave as `valueFrom`. |
| `DATABRICKS_DATABASE_INSTANCE_NAME` | **Set this** to your Lakebase instance name. |
| `DATABRICKS_DATABASE_SCHEMA` | Postgres schema for app state (default `ddil_app`). Set a unique value only if **sharing one Lakebase instance across multiple apps**, so each app's service principal owns its own schema. |
| `DATABRICKS_LLM_MODEL` | Foundation model for generation (default `databricks-claude-sonnet-4`). |
| `DATABRICKS_DASHBOARD_PATH` | Workspace path where dashboards are created (default `/Shared`). |
| `USE_REACT_GENERATION` | `true` = data-probing ReAct generator (recommended); `false` = single-shot. |
| `USE_LANGGRAPH_MODIFICATION` | Implementation for the modify flow. |

App state (sessions, dashboard records) lives in the Lakebase schema `ddil_app`, created
automatically on first start.

## Updating

Re-run steps 2–3 after pulling changes. `databricks bundle deploy` uploads files; the `apps deploy`
step restarts the app with the new code.
