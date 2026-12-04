"""测试共用：加载校验脚本与固定样例。"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from engine.catalog import ROOT


def load_validator():
    path = ROOT / "scripts" / "validate_catalog.py"
    spec = importlib.util.spec_from_file_location("catalog_validator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_defects(name):
    path = Path(ROOT) / "examples" / name
    return json.loads(path.read_text(encoding="utf-8"))["defects"]
