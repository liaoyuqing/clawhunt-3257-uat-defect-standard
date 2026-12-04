"""对单条缺陷给出严重程度与优先级推导。

两种输入：
    python scripts/classify_defect.py --example B1        # 取 catalog 里的标准例子
    python scripts/classify_defect.py --facts facts.json  # 自定义事实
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
from engine.classify import ClassificationError, classify
from engine.predicate import PredicateEvalError


def find_example(catalog, example_id):
    for level in catalog["severity"]["levels"]:
        for example in level.get("examples") or []:
            if example["id"] == example_id:
                return example
    for case in catalog["boundary"].get("cases") or []:
        if case["id"] == example_id:
            return case
    raise KeyError(f"catalog 里没有例子 {example_id}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="单条缺陷判定")
    parser.add_argument("--example", default=None)
    parser.add_argument("--facts", default=None)
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    catalog = load_catalog(args.root)
    if args.example:
        example = find_example(catalog, args.example)
        facts = example["facts"]
        label = f"{example['id']} {example['title']}"
    elif args.facts:
        facts = json.loads(Path(args.facts).read_text(encoding="utf-8"))
        label = "自定义事实"
    else:
        parser.error("需要 --example 或 --facts")
        return 2
    try:
        info = classify(facts, catalog)
    except (ClassificationError, PredicateEvalError) as exc:
        print(f"[classify] 无法判定：{exc}")
        return 1
    print(f"[classify] {label}")
    print(f"          事实：{json.dumps(facts, ensure_ascii=False)}")
    print(f"          严重程度：{info['severity']}（命中 {info['severity_id']}：{info['severity_criteria']}）")
    print(f"          优先级：{info['priority']}（命中条件：{info['priority_criteria']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

