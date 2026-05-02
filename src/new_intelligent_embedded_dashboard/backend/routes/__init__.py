"""
Route modules for the Intelligent Embedded Dashboard API.

Structure:
  - version.py        : /version, /current-user
  - tables.py         : /tables, permissions, metadata
  - dashboards.py     : /dashboards CRUD (create, get, delete)
  - genie.py          : /dashboards/{id}/genie toggle
  - metrics.py        : /dashboards/{id}/metrics-discovery
  - preferences.py    : /preferences, /states
  - generate.py       : /generate flow (new dashboard)
  - infusion.py       : /infusion flow (design theming)
  - modify.py         : /modify flow (dashboard modification)
  - conversations.py  : /conversations history
"""

from fastapi import APIRouter

from ..config import conf
from . import (
    version,
    tables,
    dashboards,
    genie,
    metrics,
    preferences,
    generate,
    infusion,
    modify,
    conversations,
)

api = APIRouter(prefix=conf.api_prefix)

api.include_router(version.router)
api.include_router(tables.router)
api.include_router(dashboards.router)
api.include_router(genie.router)
api.include_router(metrics.router)
api.include_router(preferences.router)
api.include_router(generate.router)
api.include_router(infusion.router)
api.include_router(modify.router)
api.include_router(conversations.router)
