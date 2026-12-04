"""把 catalog 渲染成 Markdown 判定表，保证正文与机器清单不会互相打架。

docs/defect-severity-standard.md 里的判定表放在 GENERATED 标记块内，由
scripts/render_matrix.py --update 写入；校验脚本比对标记块内容，一旦有人手改
正文里的判定表而没同步 catalog，校验直接失败。
"""

from __future__ import annotations

import re

BLOCK_BEGIN = "<!-- BEGIN GENERATED: {} -->"
BLOCK_END = "<!-- END GENERATED: {} -->"
BLOCK_NAMES = ("severity-table", "priority-table", "matrix-table", "example-table", "blocking-table")


def _cell(value):
    """表格单元转义：竖线会截断单元格，换行会破坏表格。"""
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(_cell(item) for item in row) + " |")
    return "\n".join(lines)


def render_severity_table(catalog):
    rows = []
    for level in catalog["severity"]["levels"]:
        rows.append([
            level["id"],
            level["name"],
            level.get("criteria_text", ""),
            "`" + level["criteria"] + "`",
            "、".join(example["id"] for example in level.get("examples", [])),
        ])
    return _table(["编号", "级别", "判定条件", "机器谓词（catalog 原文）", "例子"], rows)


def render_priority_table(catalog):
    rows = []
    for level in catalog["priority"]["levels"]:
        rows.append([
            level["name"],
            "`" + level["criteria"] + "`",
            level.get("response", ""),
            level.get("severity_relation", ""),
            level.get("affected_users_relation", ""),
            level.get("workaround_relation", ""),
        ])
    return _table(["优先级", "判定条件", "响应与时限", "与严重程度的关系", "与影响会员企业数的关系", "与绕行方案的关系"], rows)


def render_blocking_table(catalog):
    rows = []
    for rule in catalog["blocking"]["rules"]:
        rows.append([
            rule["id"],
            rule["level"],
            rule["statement"],
            "可豁免（附条件）" if rule.get("exemptible") else "不可豁免",
            "；".join(rule.get("evidence_required", [])),
        ])
    return _table(["编号", "级别", "触发条件", "豁免", "需要的证据"], rows)


def render_example_table(catalog):
    rows = []
    for level in catalog["severity"]["levels"]:
        for example in level.get("examples", []):
            facts = example["facts"]
            fact_text = "；".join(f"{key}={facts[key]}" for key in ("impact_area", "functional", "workaround", "affected_orgs", "data_risk", "manual_repair"))
            rows.append([
                example["id"],
                level["name"],
                example["scenario"],
                example["actual"],
                fact_text,
                example["expected_severity"] + " / " + example["expected_priority"],
            ])
    return _table(["例子", "级别", "场景", "实际结果", "判定事实", "结论"], rows)


def render_matrix_table(catalog):
    """严重程度 × 绕行方案 → 优先级速查表。"""
    from .classify import priority_matrix

    rows = []
    for row in priority_matrix(catalog):
        rows.append([row["severity"], row["cells"][0], row["cells"][1], row["cells"][2]])
    return _table(["严重程度", "无绕行方案", "部分绕行", "完整绕行"], rows)

_RENDERERS = {
    "severity-table": render_severity_table,
    "priority-table": render_priority_table,
    "matrix-table": render_matrix_table,
    "example-table": render_example_table,
    "blocking-table": render_blocking_table,
}


def render_block(name, catalog):
    return _RENDERERS[name](catalog)


def render_matrix_document(catalog):
    parts = [
        "<!-- 本文件由 scripts/render_matrix.py 从 catalog/*.json 生成；请勿手工编辑。 -->",
        "",
        "# 判定矩阵（机器生成）",
        "",
        "本文件与 `docs/defect-severity-standard.md` 中的三张判定表由同一份 catalog 渲染，",
        "因此「判定条件、级别、例子、闸门」四处不存在手改漂移；改动请改 catalog 后重跑渲染。",
        "",
        "## 严重程度判定表",
        "",
        render_severity_table(catalog),
        "",
        "## 优先级判定表",
        "",
        render_priority_table(catalog),
        "",
        "## 优先级矩阵（严重程度 × 绕行方案）",
        "",
        render_matrix_table(catalog),
        "",
        "## 阻止上线闸门",
        "",
        render_blocking_table(catalog),
        "",
        "## 例子明细",
        "",
        render_example_table(catalog),
        "",
    ]
    return "\n".join(parts)


def _block_pattern(name):
    begin = re.escape(BLOCK_BEGIN.format(name))
    end = re.escape(BLOCK_END.format(name))
    return re.compile("(" + begin + r")(.*?)(" + end + ")", re.S)


def update_blocks(text, catalog, names=None):
    """把生成表写进正文标记块，返回 (新正文, 变化的块名列表)。"""
    changed = []
    current = text
    for name in (names or BLOCK_NAMES):
        pattern = _block_pattern(name)
        match = pattern.search(current)
        if match is None:
            continue
        rendered = render_block(name, catalog)
        replacement = match.group(1) + "\n" + rendered + "\n" + match.group(3)
        if replacement != match.group(0):
            current = current[: match.start()] + replacement + current[match.end() :]
            changed.append(name)
    return current, changed


def stale_blocks(text, catalog, names=None):
    """返回与 catalog 渲染结果不一致（或标记缺失）的块名。"""
    stale = []
    for name in (names or BLOCK_NAMES):
        pattern = _block_pattern(name)
        match = pattern.search(text)
        if match is None:
            stale.append(name)
            continue
        body = match.group(2).strip("\n")
        if body != render_block(name, catalog):
            stale.append(name)
    return stale

