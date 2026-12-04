"""catalog 文件路径与读取，供各脚本共用。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEVERITY_FILE = "catalog/severity-levels.json"
PRIORITY_FILE = "catalog/priority-levels.json"
BLOCKING_FILE = "catalog/blocking-rules.json"
BOUNDARY_FILE = "catalog/boundary-cases.json"
STANDARD_DOC = "docs/defect-severity-standard.md"
BLOCKING_DOC = "docs/release-blocking.md"
MATRIX_DOC = "docs/generated/defect-matrix.md"


def load_catalog(root=ROOT):
    """读取四个 catalog 文件，返回引擎直接可用的字典。"""
    root = Path(root)
    payload = {}
    for key, rel in (
        ("severity", SEVERITY_FILE),
        ("priority", PRIORITY_FILE),
        ("blocking", BLOCKING_FILE),
        ("boundary", BOUNDARY_FILE),
    ):
        payload[key] = json.loads((root / rel).read_text(encoding="utf-8"))
    return payload

