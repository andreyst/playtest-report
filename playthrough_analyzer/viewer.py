"""Writes the standalone viewer: one HTML file with the data inlined, so it
opens from disk (file://) with no server and no network."""

from __future__ import annotations

import json
from pathlib import Path

TEMPLATE = Path(__file__).parent / "viewer" / "template.html"
MARKER = "/*__DATA__*/null"


def build(out: Path, data: dict) -> None:
    html = TEMPLATE.read_text()
    if MARKER not in html:
        raise RuntimeError("viewer template is missing the data marker")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out.write_text(html.replace(MARKER, payload))
