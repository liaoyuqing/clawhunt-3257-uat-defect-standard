"""上线闸门判定：输入未关闭缺陷清单，输出允许上线还是阻止上线。

用法：
    python scripts/gate_check.py --defects examples/open-defects-blocked.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.catalog import load_catalog
from engine.gate import evaluate_gate, render_gate


def main(argv=None):
    parser = argparse.ArgumentParser(description="上线闸门判定")
    parser.add_argument("--defects", required=True, help="未关闭缺陷清单 JSON")
    parser.add_argument("--json", default=None, help="把结果另存为 JSON")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    catalog = load_catalog(args.root)
    payload = json.loads(Path(args.defects).read_text(encoding="utf-8"))
    defects = payload["defects"] if isinstance(payload, dict) else payload
    result = evaluate_gate(defects, catalog)
    print(render_gate(result))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result["decision"] == "允许上线" else 1


if __name__ == "__main__":
    sys.exit(main())

