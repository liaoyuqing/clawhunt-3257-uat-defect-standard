"""catalog 校验器：把「四类级别 → 判定条件 → 例子」做成机器可校验的清单。

检查项：级别与顺序、每级 ≥2 个例子、例子事实与声明是否一致（用谓词引擎重算）、
优先级与严重程度/影响家数/绕行的关系字段、阻止上线闸门是否覆盖阻断级、
正文判定表是否与 catalog 漂移、密钥与本机地址卫生。

用法：
    python scripts/validate_catalog.py                 # 校验当前仓库
    python scripts/validate_catalog.py --json out.json # 另存机器可读结果
    python scripts/validate_catalog.py --self-test-negative  # 反向对照：故意改坏必须变红
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.classify import (
    PRIORITY_ORDER,
    SEVERITY_ORDER,
    ClassificationError,
    classify,
    ordered_levels,
    priority_matrix,
    validate_facts,
)
from engine.predicate import (
    PredicateEvalError,
    PredicateSyntaxError,
    evaluate,
    parse,
)
from engine.render import (
    render_matrix_document,
    stale_blocks,
)

from engine.catalog import (
    BLOCKING_DOC,
    MATRIX_DOC,
    ROOT,
    STANDARD_DOC,
    load_catalog,
)

EXAMPLE_FIELDS = (
    "id", "title", "scenario", "module", "trace_steps", "actual", "expected",
    "facts", "expected_severity", "expected_priority", "why_not_neighbour", "fictional",
)
BOUNDARY_EXTRA = ("rationale",)
BOUNDARY_FIELDS = tuple(f for f in EXAMPLE_FIELDS if f != "why_not_neighbour") + BOUNDARY_EXTRA
LEVEL_FIELDS = ("id", "name", "definition", "criteria", "criteria_text", "handling")
PRIORITY_FIELDS = (
    "name", "definition", "criteria", "criteria_text", "response",
    "severity_relation", "affected_users_relation", "workaround_relation", "examples",
)


class ValidationError:
    def __init__(self, code, where, message):
        self.code = code
        self.where = where
        self.message = message

    def as_dict(self):
        return {"code": self.code, "where": self.where, "message": self.message}

    def __str__(self):
        return f"[{self.code}] {self.where}: {self.message}"



def _need(mapping, key, code, where, errors):
    """取必填字段；缺失时记录错误并返回 None。"""
    value = mapping.get(key) if isinstance(mapping, dict) else None
    if value is None or (isinstance(value, (str, list, dict)) and len(value) == 0):
        errors.append(ValidationError(code, where, f"缺少或为空的字段：{key}"))
    return value


def _check_predicate(text, code_parse, code_eval, where, errors, probe=None):
    """解析谓词；给了 probe 就顺带求值一次，暴露字段拼写错误。"""
    if not isinstance(text, str):
        errors.append(ValidationError(code_parse, where, "判定条件必须是字符串"))
        return None
    try:
        node = parse(text)
    except PredicateSyntaxError as exc:
        errors.append(ValidationError(code_parse, where, str(exc)))
        return None
    if probe is not None:
        try:
            evaluate(node, probe)
        except PredicateEvalError as exc:
            errors.append(ValidationError(code_eval, where, str(exc)))
            return None
    return node


def _check_example(example, level_name, catalog, where, errors, required=EXAMPLE_FIELDS):
    """校验单个例子的字段、虚构标记、等级归属，并重算严重程度与优先级。"""
    for field in required:
        _need(example, field, "E_EXAMPLE_FIELDS", where, errors)
    if example.get("fictional") is not True:
        errors.append(ValidationError("E_EXAMPLE_FICTIONAL", where, "例子必须标记 fictional=true，交付只用虚构数据"))
    if level_name is not None and example.get("expected_severity") != level_name:
        errors.append(ValidationError(
            "E_LEVEL_OWNERSHIP",
            where,
            f"例子声明为 {example.get('expected_severity')!r}，却挂在 {level_name!r} 级别下",
        ))
    facts = example.get("facts")
    if not isinstance(facts, dict):
        errors.append(ValidationError("E_EXAMPLE_FACTS", where, "facts 必须是对象"))
        return None
    problems = validate_facts(facts)
    for problem in problems:
        errors.append(ValidationError("E_EXAMPLE_FACTS", where, problem))
    if problems:
        return None
    try:
        info = classify(facts, catalog)
    except PredicateSyntaxError as exc:
        errors.append(ValidationError("E_PREDICATE_PARSE", where, str(exc)))
        return None
    except PredicateEvalError as exc:
        errors.append(ValidationError("E_PREDICATE_EVAL", where, str(exc)))
        return None
    except ClassificationError as exc:
        errors.append(ValidationError("E_CLASSIFY", where, str(exc)))
        return None
    declared_severity = example.get("expected_severity")
    declared_priority = example.get("expected_priority")
    if declared_severity is not None and declared_severity != info["severity"]:
        errors.append(ValidationError(
            "E_SEVERITY_MISMATCH",
            where,
            f"声明严重程度 {declared_severity!r}，但引擎按判定条件算出 {info['severity']!r}（命中 {info['severity_id']}）",
        ))
    if declared_priority is not None and declared_priority != info["priority"]:
        errors.append(ValidationError(
            "E_PRIORITY_MISMATCH",
            where,
            f"声明优先级 {declared_priority!r}，但引擎算出 {info['priority']!r}",
        ))
    return info


def _check_severity(catalog, errors):
    """四级严重程度：顺序、字段、谓词、例子数量与一致性。"""
    levels = catalog["severity"].get("levels") or []
    try:
        ordered_levels(levels, SEVERITY_ORDER, "严重程度")
    except ClassificationError as exc:
        names = [level.get("name") for level in levels]
        if names != list(SEVERITY_ORDER) and set(names) == set(SEVERITY_ORDER):
            errors.append(ValidationError("E_LEVEL_ORDER", "catalog/severity-levels.json", str(exc)))
        else:
            errors.append(ValidationError("E_LEVEL_SET", "catalog/severity-levels.json", str(exc)))
    vector = {
        "impact_area": "ui", "functional": "intact", "workaround": "none",
        "affected_orgs": 1, "data_risk": "none", "manual_repair": False,
    }
    for index, level in enumerate(levels):
        where = f"catalog/severity-levels.json#levels[{index}]"
        for field in LEVEL_FIELDS:
            _need(level, field, "E_LEVEL_FIELDS", where, errors)
        _check_predicate(
            level.get("criteria"), "E_PREDICATE_PARSE", "E_PREDICATE_EVAL", where, errors, probe=vector
        )
        examples = level.get("examples") or []
        if len(examples) < 2:
            errors.append(ValidationError(
                "E_EXAMPLE_COUNT",
                where,
                f"{level.get('name')!r} 级只有 {len(examples)} 个例子，每级至少 2 个",
            ))
    if levels and levels[-1].get("criteria") != "true":
        errors.append(ValidationError("E_LEVEL_LAST", "catalog/severity-levels.json", "末级（轻微）的判定条件必须恒真（true）"))


def _check_priority(catalog, errors, example_ids):
    """P0–P3：顺序、与严重程度/影响家数/绕行的关系字段、例子覆盖。"""
    levels = catalog["priority"].get("levels") or []
    try:
        ordered_levels(levels, PRIORITY_ORDER, "优先级")
    except ClassificationError as exc:
        names = [level.get("name") for level in levels]
        if names != list(PRIORITY_ORDER) and set(names) == set(PRIORITY_ORDER):
            errors.append(ValidationError("E_PRIORITY_ORDER", "catalog/priority-levels.json", str(exc)))
        else:
            errors.append(ValidationError("E_PRIORITY_SET", "catalog/priority-levels.json", str(exc)))
    probe = {
        "severity": "阻断", "workaround": "none", "affected_orgs": 100,
        "impact_area": "ui", "functional": "intact", "data_risk": "none", "manual_repair": False,
    }
    for index, level in enumerate(levels):
        where = f"catalog/priority-levels.json#levels[{index}]"
        for field in PRIORITY_FIELDS:
            _need(level, field, "E_PRIORITY_FIELDS", where, errors)
        for relation in ("severity_relation", "affected_users_relation", "workaround_relation"):
            if not str(level.get(relation, "")).strip():
                errors.append(ValidationError(
                    "E_PRIORITY_RELATION",
                    where,
                    f"{level.get('name')!r} 缺少 {relation}：优先级必须写明与严重程度、影响用户数、绕行方案的关系",
                ))
        _check_predicate(level.get("criteria"), "E_PREDICATE_PARSE", "E_PREDICATE_EVAL", where, errors, probe=probe)
    covered = set()
    for level in levels:
        covered.update(level.get("examples") or [])
    for priority_name in PRIORITY_ORDER:
        if not any(example_id in covered for example_id in _example_priority_ids(catalog, priority_name)):
            errors.append(ValidationError(
                "E_PRIORITY_UNCOVERED",
                "catalog/priority-levels.json",
                f"优先级 {priority_name} 没有任何例子覆盖",
            ))
    for example_id in covered:
        if example_id not in example_ids:
            errors.append(ValidationError(
                "E_PRIORITY_EXAMPLE_UNKNOWN",
                "catalog/priority-levels.json",
                f"优先级表引用了不存在的例子 {example_id!r}",
            ))


def _example_priority_ids(catalog, priority_name):
    """返回声明为该优先级的例子编号集合（含边界用例）。"""
    found = []
    for level in catalog["severity"].get("levels", []):
        for example in level.get("examples", []):
            if example.get("expected_priority") == priority_name:
                found.append(example.get("id"))
    for case in catalog["boundary"].get("cases", []):
        if case.get("expected_priority") == priority_name:
            found.append(case.get("id"))
    return found


def _check_blocking(catalog, errors, examples_by_id):
    """阻止上线闸门：覆盖阻断级、不可豁免红线、规则级别与谓词自洽。"""
    blocking = catalog["blocking"]
    rules = blocking.get("rules") or []
    if not rules:
        errors.append(ValidationError("E_BLOCKING_RULES", "catalog/blocking-rules.json", "没有任何闸门规则"))
        return
    known = set(SEVERITY_ORDER) | set(PRIORITY_ORDER)
    actions = set((blocking.get("decision_labels") or {}).values())
    blocker_ok = False
    for index, rule in enumerate(rules):
        where = f"catalog/blocking-rules.json#rules[{rule.get('id', index)}]"
        for field in ("id", "level", "action", "statement", "evidence_required"):
            _need(rule, field, "E_BLOCKING_FIELDS", where, errors)
        level = rule.get("level")
        if level not in known:
            errors.append(ValidationError("E_BLOCKING_LEVEL_UNKNOWN", where, f"规则级别 {level!r} 不在严重程度或优先级名称中"))
        if rule.get("action") not in actions:
            errors.append(ValidationError("E_BLOCKING_ACTION", where, f"处置动作 {rule.get('action')!r} 不是声明的结论标签"))
        if "exemptible" not in rule:
            errors.append(ValidationError("E_BLOCKING_FIELDS", where, "缺少 exemptible 字段（是否可豁免）"))
        if level == "阻断" and rule.get("exemptible") is False and rule.get("action") in actions:
            blocker_ok = True
        predicate = rule.get("predicate")
        if predicate:
            node = _check_predicate(predicate, "E_PREDICATE_PARSE", "E_PREDICATE_EVAL", where, errors)
            if node is not None and level in SEVERITY_ORDER:
                for example_id, info in examples_by_id.items():
                    facts = dict(info["facts"])
                    facts["severity"] = info["severity"]
                    if not evaluate(node, facts):
                        continue
                    if info["severity"] != level:
                        errors.append(ValidationError(
                            "E_BLOCKING_CONSISTENCY",
                            where,
                            f"规则命中例子 {example_id}，但该例子的严重程度是 {info['severity']} 而非 {level}",
                        ))
        aggregate = rule.get("aggregate")
        if aggregate:
            if aggregate.get("type") != "count_level":
                errors.append(ValidationError("E_BLOCKING_AGGREGATE", where, "汇总规则只支持 count_level"))
            if aggregate.get("level") not in SEVERITY_ORDER:
                errors.append(ValidationError("E_BLOCKING_LEVEL_UNKNOWN", where, "汇总规则必须按严重程度计数"))
            threshold = aggregate.get("threshold")
            if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold < 1:
                errors.append(ValidationError("E_BLOCKING_AGGREGATE", where, "阈值必须是正整数"))
    if not blocker_ok:
        errors.append(ValidationError(
            "E_BLOCKING_BLOCKER",
            "catalog/blocking-rules.json",
            "缺少一条不可豁免、处置为阻止上线、级别为阻断的闸门规则",
        ))
    exemptible = set(blocking.get("exemptible_levels") or [])
    allowed = {"一般", "轻微"}
    if not exemptible <= allowed:
        errors.append(ValidationError("E_BLOCKING_EXEMPT", "catalog/blocking-rules.json", f"可带缺陷上线的级别只能是 {sorted(allowed)}，实际 {sorted(exemptible)}"))
    areas = set(blocking.get("never_exemptible_areas") or [])
    required_areas = {"money", "authz", "data_integrity"}
    if not required_areas <= areas:
        errors.append(ValidationError("E_BLOCKING_AREAS", "catalog/blocking-rules.json", f"领域红线必须包含 {sorted(required_areas)}，实际 {sorted(areas)}"))


def _check_boundary(catalog, errors, example_ids):
    """边界用例：字段完整、结论可复算、编号不重复。"""
    cases = catalog["boundary"].get("cases") or []
    if not cases:
        errors.append(ValidationError("E_BOUNDARY_EMPTY", "catalog/boundary-cases.json", "没有边界用例"))
    infos = {}
    for index, case in enumerate(cases):
        where = f"catalog/boundary-cases.json#cases[{case.get('id', index)}]"
        info = _check_example(case, None, catalog, where, errors, required=BOUNDARY_FIELDS)
        case_id = case.get("id")
        if case_id in example_ids:
            errors.append(ValidationError("E_EXAMPLE_UNIQUE", where, f"边界用例编号 {case_id!r} 与标准例子重复"))
        if info is not None:
            infos[case_id] = info
    return infos


def _check_docs(catalog, root, errors, example_ids):
    """正文：标记块是否与 catalog 同步、AC 锚点是否齐全、生成文件是否最新。"""
    root = Path(root)
    standard = root / STANDARD_DOC
    release = root / BLOCKING_DOC
    for path in (standard, release):
        if not path.exists():
            errors.append(ValidationError("E_DOC_MISSING", path.name, "正文文件不存在"))
    if standard.exists():
        text = standard.read_text(encoding="utf-8")
        try:
            stale = stale_blocks(
                text, catalog, ("severity-table", "priority-table", "matrix-table", "example-table")
            )
        except Exception as exc:  # catalog 被改坏时，正文校验不能让整份报告崩掉
            stale = []
            errors.append(ValidationError(
                "E_DOC_BLOCK_STALE", STANDARD_DOC, f"当前 catalog 无法渲染正文表格：{exc}"
            ))
        for name in stale:
            errors.append(ValidationError(
                "E_DOC_BLOCK_STALE",
                STANDARD_DOC,
                f"生成表 {name!r} 与 catalog 渲染结果不一致（手改正文会出现这种漂移）",
            ))
        for level in catalog["severity"].get("levels", []):
            anchor = f"<!-- ac1:level:{level.get('name')} -->"
            if anchor not in text:
                errors.append(ValidationError("E_DOC_ANCHOR", STANDARD_DOC, f"缺少级别锚点 {anchor}"))
        for example_id in example_ids:
            anchor = f"<!-- ac1:example:{example_id} -->"
            if anchor not in text:
                errors.append(ValidationError("E_DOC_ANCHOR", STANDARD_DOC, f"缺少例子锚点 {anchor}"))
        for level in catalog["priority"].get("levels", []):
            anchor = f"<!-- ac2:priority:{level.get('name')} -->"
            if anchor not in text:
                errors.append(ValidationError("E_DOC_ANCHOR", STANDARD_DOC, f"缺少优先级锚点 {anchor}"))
    if release.exists():
        text = release.read_text(encoding="utf-8")
        try:
            stale = stale_blocks(text, catalog, ("blocking-table",))
        except Exception as exc:
            stale = []
            errors.append(ValidationError(
                "E_DOC_BLOCK_STALE", BLOCKING_DOC, f"当前 catalog 无法渲染闸门表格：{exc}"
            ))
        for name in stale:
            errors.append(ValidationError(
                "E_DOC_BLOCK_STALE",
                BLOCKING_DOC,
                f"生成表 {name!r} 与 catalog 渲染结果不一致",
            ))
        for rule in catalog["blocking"].get("rules", []):
            anchor = f"<!-- ac3:rule:{rule.get('id')} -->"
            if anchor not in text:
                errors.append(ValidationError("E_DOC_ANCHOR", BLOCKING_DOC, f"缺少闸门规则锚点 {anchor}"))
    matrix = root / MATRIX_DOC
    if not matrix.exists():
        errors.append(ValidationError("E_MATRIX_MISSING", MATRIX_DOC, "生成文件不存在，先跑 scripts/render_matrix.py --update"))
    else:
        try:
            expected = render_matrix_document(catalog)
        except Exception as exc:
            expected = None
            errors.append(ValidationError(
                "E_MATRIX_STALE", MATRIX_DOC, f"当前 catalog 无法渲染判定矩阵：{exc}"
            ))
        if expected is not None and matrix.read_text(encoding="utf-8") != expected:
            errors.append(ValidationError("E_MATRIX_STALE", MATRIX_DOC, "生成文件与 catalog 不一致，先跑 scripts/render_matrix.py --update"))


def _hygiene_targets(root):
    """卫生检查范围：交付正文、生成文件与 catalog。"""
    root = Path(root)
    targets = [root / "README.md"]
    for pattern in ("docs/*.md", "docs/generated/*.md", "catalog/*.json"):
        targets.extend(sorted(root.glob(pattern)))
    return [path for path in targets if path.is_file()]


def _check_hygiene(root, errors, catalog=None):
    """扫平台密钥前缀、令牌前缀、本机地址、裸 IP 与 40 位提交号。"""
    key_prefixes = (("cp" + "h_", "平台密钥前缀"), ("gh" + "o_", "代码托管令牌前缀"), ("gh" + "p_", "代码托管令牌前缀"))
    local_hosts = (("local" + "host", "本机地址"), ("127." + "0.0.1", "本机回环地址"))
    hex40 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{40}(?![0-9a-fA-F])")
    ipv4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
    bearer = "Bear" + "er "
    targets = []
    for path in _hygiene_targets(root):
        targets.append((path.relative_to(Path(root)).as_posix(), path.read_text(encoding="utf-8")))
    if catalog is not None:
        targets.append(("catalog/*.json（内存内容）", json.dumps(catalog, ensure_ascii=False)))
    for relative, text in targets:
        for needle, label in key_prefixes:
            if needle in text:
                errors.append(ValidationError("E_SECRET_SCAN", relative, f"命中{label}，交付物不得包含任何凭据"))
        for needle, label in local_hosts:
            if needle in text:
                errors.append(ValidationError("E_SECRET_SCAN", relative, f"命中{label}，文档只写命令不写本机地址"))
        if bearer in text:
            errors.append(ValidationError("E_SECRET_SCAN", relative, "命中请求头凭据写法，交付物不得包含"))
        if hex40.search(text):
            errors.append(ValidationError("E_SECRET_SCAN", relative, "出现 40 位提交号，正文与文档一律用短号"))
        match = ipv4.search(text)
        if match:
            errors.append(ValidationError("E_SECRET_SCAN", relative, f"出现裸 IP：{match.group(0)}"))


def _check_example_index(catalog, errors):
    """跑严重程度与例子检查，返回 {例子编号: 判定结果}。"""
    _check_severity(catalog, errors)
    index = {}
    for level in catalog["severity"].get("levels", []):
        for example in level.get("examples") or []:
            where = f"catalog/severity-levels.json#examples[{example.get('id')}]"
            info = _check_example(example, level.get("name"), catalog, where, errors)
            if info is not None:
                index[example.get("id")] = info
    return index


def validate(catalog, root=ROOT):
    """跑全部检查，返回 (errors, stats)。"""
    errors = []
    examples_by_id = _check_example_index(catalog, errors)
    example_ids = set(examples_by_id)
    _check_priority(catalog, errors, example_ids)
    _check_blocking(catalog, errors, examples_by_id)
    _check_boundary(catalog, errors, example_ids)
    _check_docs(catalog, root, errors, example_ids)
    _check_hygiene(root, errors, catalog)
    stats = {
        "levels": len(catalog["severity"].get("levels") or []),
        "examples": len(example_ids),
        "per_level": {level.get("name"): len(level.get("examples") or []) for level in catalog["severity"].get("levels", [])},
        "priorities": len(catalog["priority"].get("levels") or []),
        "boundary": len(catalog["boundary"].get("cases") or []),
        "blocking_rules": len(catalog["blocking"].get("rules") or []),
        "matrix": _safe_matrix(catalog),
    }
    return errors, stats


def _safe_matrix(catalog):
    """结构被改坏时矩阵渲染会抛错；统计信息退化为空列表，不影响已收集的错误。"""
    try:
        return priority_matrix(catalog)
    except Exception:
        return []


def _print_report(errors, stats):
    per_level = "、".join(f"{name} {count}" for name, count in stats["per_level"].items())
    print(f"[catalog] 严重程度 {stats['levels']} 级 / 例子 {stats['examples']} 个（{per_level}）")
    print(f"[catalog] 优先级 {stats['priorities']} 级 / 边界用例 {stats['boundary']} 个 / 闸门规则 {stats['blocking_rules']} 条")
    print("[matrix] 严重程度 × 绕行方案（影响 12 家 / 45 家 / 60 家三档）：")
    for row in stats["matrix"]:
        print(f"         {row['severity']}: " + " | ".join(row["cells"]))
    if errors:
        print(f"[result] FAIL：{len(errors)} 个问题")
        for error in errors:
            print(f"         {error}")
        return 1
    print("[result] PASS：级别、条件、例子、优先级、闸门与正文全部一致")
    return 0


def _self_test_negative(catalog, root):
    """把 catalog 逐项故意改坏，确认每处都能被对应检查拦下。"""
    from engine.negative import build_mutations

    mutations = build_mutations(catalog)
    print(f"[negative] {len(mutations)} 个故意篡改样本，逐个期望变红：")
    failures = 0
    for mutation in mutations:
        broken = mutation["apply"](copy.deepcopy(catalog))
        try:
            broken_errors, _ = validate(broken, root)
        except Exception as exc:  # 校验器本身崩掉也算没拦住，必须报出来
            failures += 1
            print(f"         ERROR {mutation['name']}：校验器抛出 {type(exc).__name__}: {exc}")
            continue
        codes = {error.code for error in broken_errors}
        expected = mutation["expected"]
        red = expected in codes
        if not red:
            failures += 1
        mark = "RED  " if red else "MISS "
        print(f"         {mark} {mutation['name']}：期望 {expected}，实际 {','.join(sorted(codes)) or '无错误'}")
    if failures:
        print(f"[negative] FAIL：{failures} 个篡改样本没有被拦下")
        return 1
    print(f"[negative] PASS：{len(mutations)}/{len(mutations)} 全部按预期变红")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="校验缺陷判定标准 catalog")
    parser.add_argument("--root", default=str(ROOT), help="仓库根目录")
    parser.add_argument("--json", default=None, help="把结果写成 JSON")
    parser.add_argument("--self-test-negative", action="store_true", help="反向对照：故意改坏必须变红")
    args = parser.parse_args(argv)
    root = Path(args.root)
    catalog = load_catalog(root)
    errors, stats = validate(catalog, root)
    code = _print_report(errors, stats)
    if args.self_test_negative:
        code = max(code, _self_test_negative(catalog, root))
    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {"ok": not errors, "errors": [error.as_dict() for error in errors], "stats": stats},
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
    return code


if __name__ == "__main__":
    sys.exit(main())

