"""Shared helper for the HTML report renderers."""

from __future__ import annotations

import html
from typing import Any


def escape_report_text(value: Any) -> Any:
    """Return a copy of a report payload whose text is safe to place in HTML.

    Report payloads carry free text (names, comments, action points). Renderers call this once on
    entry, so every value they interpolate prints literally and no call site has to remember to.
    Text is therefore already escaped inside a renderer: do not escape it again, and compare
    values such as ``"<1 month"`` in their escaped form.
    """
    if isinstance(value, str):
        return html.escape(value)
    if isinstance(value, dict):
        return {escape_report_text(key): escape_report_text(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [escape_report_text(item) for item in value]
    return value
