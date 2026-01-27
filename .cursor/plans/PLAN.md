---
name: Redesign Dashboard App with APX
overview: Rebuild the intelligent-embedded-dashboard using the APX framework (React + FastAPI) with a backend for context memory (dashboard states and user preferences) and a modern Databricks One-styled frontend with two pages for creating new dashboards and managing existing ones.
todos:
  - id: init-apx
    content: Initialize APX project with stateful template in new-intelligent-embedded-dashboard folder
    status: pending
  - id: backend-models
    content: Create Pydantic models for DashboardState, UserPreference, TableInfo, TableMetadata, ConversationMessage, ConversationSession, AgentResponse, InfusionRequest, MetricsDiscoveryResult
    status: pending
  - id: backend-routes
    content: Implement FastAPI routes for tables, dashboards, permissions, infusion, metrics-discovery, preferences, generate/refine/confirm flow, and conversations
    status: pending
  - id: backend-services
    content: Copy existing Python files from intelligent-embedded-dashboard (AI generator, design infusion, dashboard manager, permissions, metrics discovery, widgets) into services layer
    status: pending
  - id: context-memory
    content: Set up SQLModel tables for dashboard_states, user_preferences, and conversation_history with Lakebase integration
    status: pending
  - id: frontend-new-dashboard
    content: Build New Dashboard page with table selector, permission check, table metadata, AI prompt, reasoning panel with confirm/refine flow, dashboard view, and action bar (Genie, modify, infusion, delete)
    status: pending
  - id: frontend-existing-dashboard
    content: Build Existing Dashboard page with ID input, permission check, dashboard view, action bar with modify, infusion, metrics discovery (all with confirm/refine flow), and delete with confirmation
    status: pending
  - id: shared-components
    content: "Create shared components: DashboardEmbed, ReasoningPanel, ConversationThread, InfusionModal, ModifyModal, MetricsPanel, GenieToggle, PermissionBadge, TableSelector, TableMetadataPanel, DeleteConfirmDialog"
    status: pending
  - id: styling
    content: Apply Databricks One-style theme using shadcn/ui with professional typography and neutral colors
    status: pending
  - id: deployment-config
    content: Configure environment variables and verify Databricks Apps deployment works
    status: pending
isProject: false
---

# Redesign Intelligent Embedded Dashboard with APX

## Architecture Overview

```mermaid
flowchart TB
    subgraph Frontend [React Frontend]
        NewDash[New Dashboard Page]
        ExistDash[Existing Dashboard Page]
        Components[Shared Components]
    end
    
    subgraph Backend [FastAPI Backend]
        API[API Routes]
        Models[Pydantic Models]
        Services[Services Layer]
        Memory[Context Memory]
    end
    
    subgraph External [Databricks Services]
        Lakeview[Lakeview API]
        LLM[LLM Endpoints]
        UC[Unity Catalog]
        Genie[Genie API]
    end
    
    NewDash --> API
    ExistDash --> API
    API --> Services
    Services --> Memory
    Services --> Lakeview
    Services --> LLM
    Services --> UC
    Services --> Genie
```

## Project Initialization

Initialize the APX project in the existing folder:

```bash
cd /Users/christophe.chieu/Documents/FE/new-intelligent-embedded-dashboard
uvx git+https://github.com/databricks-solutions/apx.git init --name intelligent-dashboard --template stateful --assistant cursor .
```

Use the **stateful** template since we need Lakebase integration for context memory.

## Backend Structure

### Models (`src/intelligent_dashboard/backend/models.py`)

Define Pydantic models for:

- `DashboardState`: dashboard_id, name, embed_url, created_at, ui_settings, genie_enabled
- `UserPreference`: user_id, default_theme, default_catalog, default_schema
- `TableInfo`: catalog, schema, table, columns, user_has_permission
- `TableMetadata`: table_description, columns (list of ColumnInfo with name, data_type, comment)
- `ConversationMessage`: role (user/agent), content, reasoning, timestamp, context_type (generation/infusion)
- `ConversationSession`: session_id, user_id, messages[], dashboard_id, status (pending/confirmed/cancelled)
- `AgentResponse`: reasoning, proposed_result, requires_confirmation
- `InfusionRequest`: dashboard_id, mode (image/prompt), content
- `MetricsDiscoveryResult`: widget definitions, calculations, business insights

### API Routes (`src/intelligent_dashboard/backend/router.py`)

| Endpoint | Method | Purpose |

|----------|--------|---------|

| `/api/tables` | GET | List available tables in catalog/schema |

| `/api/tables/{catalog}/{schema}/{table}/permissions` | GET | Check user permission on table |

| `/api/tables/{catalog}/{schema}/{table}/metadata` | GET | Get table description, columns (name, type, comment) |

| `/api/dashboards` | POST | Create new dashboard with AI |

| `/api/dashboards/{id}` | GET | Get dashboard details and embed URL |

| `/api/dashboards/{id}` | DELETE | Delete dashboard |

| `/api/dashboards/{id}/genie` | PATCH | Toggle Genie on/off |

| `/api/dashboards/{id}/infusion` | POST | Apply design infusion |

| `/api/dashboards/{id}/metrics-discovery` | GET | Analyze widgets and return insights |

| `/api/preferences` | GET/PUT | Get/update user preferences |

| `/api/states` | GET | Get saved dashboard states for user |

| `/api/generate` | POST | Generate dashboard config with AI reasoning (no creation yet) |

| `/api/generate/{session_id}/refine` | POST | Refine generation with user feedback |

| `/api/generate/{session_id}/confirm` | POST | Confirm and create the dashboard |

| `/api/infusion/preview` | POST | Generate infusion design with AI reasoning (no apply yet) |

| `/api/infusion/{session_id}/refine` | POST | Refine infusion with user feedback |

| `/api/infusion/{session_id}/confirm` | POST | Confirm and apply design to dashboard |

| `/api/modify` | POST | Generate modification plan with AI reasoning (no apply yet) |

| `/api/modify/{session_id}/refine` | POST | Refine modification with user feedback |

| `/api/modify/{session_id}/confirm` | POST | Confirm and apply modifications to dashboard |

| `/api/conversations/{session_id}` | GET | Get conversation history for a session |

### Services Layer

Copy existing files from intelligent-embedded-dashboard into services folder:

- `dashboard_management_functions/ai_dashboard_generator.py` → `services/`
- `dashboard_management_functions/design_infusion.py` → `services/`
- `dashboard_management_functions/dashboard_manager.py` → `services/`
- `dashboard_management_functions/dashboard_creation.py` → `services/`
- `dashboard_management_functions/dashboard_deployment.py` → `services/`
- `dashboard_management_functions/dashboard_deletion.py` → `services/`
- `dashboard_management_functions/prompt_templates.py` → `services/`
- `utils/query_permission_checker.py` → `services/`
- `utils/table_inspector.py` → `services/`
- `pages/existing_dashboard/metrics_discovery_callbacks.py` → `services/`
- `widgets/*.py` → `services/widgets/`

### Context Memory (SQLModel + Lakebase)

Store in Unity Catalog tables:

- `dashboard_states`: Track created dashboards per user
- `user_preferences`: Store theme and default settings
- `conversation_sessions`: Track agent-user conversations (session_id, user_id, dashboard_id, status)
- `conversation_messages`: Store individual messages (session_id, role, content, reasoning, timestamp, context_type)

## Frontend Structure

### Pages

#### New Dashboard Page (`src/intelligent_dashboard/ui/routes/new-dashboard.tsx`)

Flow:

1. **Catalog/Schema Selector** → Dropdown to select catalog and schema
2. **Table Selector** → List tables, trigger permission check on selection
3. **Permission Status** → Show success/error based on permission check
4. **Table Metadata Panel** (shown on permission success):

   - Table description
   - Columns list with: name, data type, comment
   - Displayed in a collapsible card or table format

5. **AI Prompt Input** → Text area for dashboard description
6. **Generate Button** → Trigger AI generation (does not create yet)
7. **Reasoning Panel** → Shows agent's reasoning:

   - What widgets it will create and why
   - Which columns it selected and why
   - Layout decisions
   - User can: **Confirm** (create dashboard) or **Refine** (add feedback)

8. **Refinement Loop** (if user refines):

   - User adds clarification/correction in prompt
   - Agent re-reasons with updated context
   - Conversation history preserved
   - Repeat until user confirms

9. **Dashboard View** → Embedded iframe once confirmed and created
10. **Action Bar** (visible once dashboard is created):

    - Toggle switch for Genie (enable/disable)
    - Modify Dashboard button (same confirm/refine flow as Existing Dashboard)
    - Infusion Mode button (opens modal - see Infusion Flow below)
    - Delete button (with confirmation dialog)

**Infusion Flow** (same confirm/refine pattern):

1. User provides image or prompt
2. Agent displays reasoning (color choices, font selection, why)
3. User can **Confirm** (apply design) or **Refine** (adjust prompt)
4. Conversation history preserved for refinements
5. Loop until confirmed, then apply to dashboard

#### Existing Dashboard Page (`src/intelligent_dashboard/ui/routes/existing-dashboard.tsx`)

Flow:

1. **Dashboard ID Input** → Text field to enter dashboard ID
2. **Load Button** → Fetch dashboard and check permissions
3. **Permission Status** → Show success/error
4. **Dashboard View** → Embedded iframe
5. **Action Bar**:

   - Toggle switch for Genie
   - Modify Dashboard button (opens prompt input for modifications)
   - Infusion Mode button (follows same confirm/refine flow as New Dashboard)
   - Metrics Discovery button (opens analysis panel)
   - Delete button (with confirmation dialog)

**Modify Dashboard Flow** (same confirm/refine pattern):

1. User enters modification prompt (e.g., "Add a pie chart for customer segments")
2. Agent displays reasoning (what widgets to add/modify/remove and why)
3. User can **Confirm** (apply modifications) or **Refine** (adjust prompt)
4. Conversation history preserved for refinements
5. Loop until confirmed, then update dashboard

Note: Infusion Mode and Modify Dashboard both use the reasoning and confirm/refine pattern.

### Shared Components (`src/intelligent_dashboard/ui/components/`)

- `DashboardEmbed.tsx`: Iframe wrapper for embedded dashboards
- `ReasoningPanel.tsx`: Displays agent reasoning with Confirm/Refine buttons
- `ConversationThread.tsx`: Shows conversation history between user and agent
- `InfusionModal.tsx`: Modal with image upload or prompt input, includes ReasoningPanel for confirm/refine flow
- `ModifyModal.tsx`: Modal for modifying existing dashboard with prompt, includes ReasoningPanel
- `MetricsPanel.tsx`: Expandable panel showing widget definitions and insights
- `GenieToggle.tsx`: Switch component for Genie enable/disable
- `PermissionBadge.tsx`: Status indicator for permission checks
- `TableSelector.tsx`: Searchable table list with permission status
- `TableMetadataPanel.tsx`: Displays table description and columns (name, type, comment) in a collapsible card
- `DeleteConfirmDialog.tsx`: Confirmation dialog before deleting a dashboard

### Styling (Databricks One Design)

Use shadcn/ui components with Databricks-inspired theme:

- Clean, professional typography (no emoticons)
- Neutral color palette with Databricks accent colors
- Card-based layouts with subtle shadows
- Consistent spacing and alignment

## Widget Generation

Copy the widget generators from existing project:

- Copy entire `widgets/` folder → `services/widgets/`
- Used by dashboard creation to generate Lakeview JSON

## Configuration

Environment variables for easy deployment:

- `DATABRICKS_HOST`
- `DATABRICKS_WAREHOUSE_ID`
- `UNITY_CATALOG`
- `UNITY_SCHEMA`
- `LLM_MODEL`
- `VISION_MODEL`

## Deployment

APX provides built-in Databricks Apps deployment:

```bash
databricks bundle deploy -p <profile>
```

The `databricks.yml` and `app.yaml` are auto-generated by APX.

## Copy from Current Project

Copy these files/folders from `intelligent-embedded-dashboard`:

- `widgets/` → `services/widgets/`
- `dashboard_management_functions/` → `services/`
- `utils/query_permission_checker.py` → `services/`
- `utils/table_inspector.py` → `services/`
- `pages/existing_dashboard/metrics_discovery_callbacks.py` → `services/`

No code modifications needed - files are copied as-is and imported by the FastAPI routes.