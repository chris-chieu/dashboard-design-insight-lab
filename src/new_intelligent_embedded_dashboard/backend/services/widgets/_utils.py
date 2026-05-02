"""Internal helpers for widget builders."""

import re

_NAME_INVALID_CHARS = re.compile(r"[^a-zA-Z0-9_-]+")


def sanitize_widget_name(name: str, max_length: int = 63) -> str:
    """Coerce a string into a valid Databricks resource name (alphanumeric, _, -)."""
    cleaned = _NAME_INVALID_CHARS.sub("_", name).strip("_-")
    if not cleaned:
        cleaned = "widget"
    return cleaned[:max_length]
