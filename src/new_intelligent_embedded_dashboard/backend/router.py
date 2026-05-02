"""
FastAPI Router for Intelligent Embedded Dashboard.

Routes are organized in the `routes/` package:
  - routes/version.py        : /version, /current-user
  - routes/tables.py         : /tables, permissions, metadata
  - routes/dashboards.py     : /dashboards CRUD (create, get, delete)
  - routes/genie.py          : /dashboards/{id}/genie toggle
  - routes/metrics.py        : /dashboards/{id}/metrics-discovery
  - routes/preferences.py    : /preferences, /states
  - routes/generate.py       : /generate flow (new dashboard)
  - routes/infusion.py       : /infusion flow (design theming)
  - routes/modify.py         : /modify flow (dashboard modification)
  - routes/conversations.py  : /conversations history

The original monolithic router is preserved at router_backup.py.
"""

from .routes import api

__all__ = ["api"]
