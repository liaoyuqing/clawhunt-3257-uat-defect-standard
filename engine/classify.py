"""严重程度与优先级判定引擎。

判定顺序固定为「阻断 → 严重 → 一般 → 轻微」与「P0 → P1 → P2 → P3」，
首个命中的条件即为结论；末级条件恒真，因此任何缺陷都有唯一结论。
严重程度只由缺陷自身事实决定；优先级在严重程度之上叠加影响用户数与绕行方案。
"""

from __future__ import annotations

from .predicate import evaluate, parse

SEVERITY_ORDER = ("阻断", "严重", "一般", "轻微")
PRIORITY_ORDER = ("P0", "P1", "P2", "P3")

IMPACT_AREAS = ("money", "authz", "data_integrity", "core_flow", "integration", "report", "performance", "ui")
FUNCTIONAL_STATES = ("blocked", "degraded", "intact")
WORKAROUND_STATES = ("none", "partial", "full")
DATA_RISKS = ("none", "loss", "corruption", "exposure")
TOTAL_MEMBER_ORGS = 100


class ClassificationError(ValueError):
    """级别声明或判定过程不合法（顺序错误、无命中、事实字段非法）。"""


def ordered_levels(levels, order, label):
    """校验级别声明顺序；顺序即判定优先级，错序会改变结论。"""
    names = [level.get("name") for level in levels]
    if names != list(order):
        raise ClassificationError(f"{label}级别必须按 {list(order)} 声明，实际为 {names}")
    return levels


def match_first(facts, levels):
    """按声明顺序逐条求值，返回首个命中的级别定义。"""
    for level in levels:
        if evaluate(parse(level["criteria"]), facts):
            return level
    raise ClassificationError("没有任何级别命中：末级判定条件必须恒真")


def validate_facts(facts):
    """校验事实字段的取值范围，返回问题列表（空列表表示合法）。"""
    problems = []
    if not isinstance(facts, dict):
        return ["facts 必须是对象"]
    required = ("impact_area", "functional", "workaround", "affected_orgs", "data_risk", "manual_repair")
    for field in required:
        if field not in facts:
            problems.append(f"缺少事实字段 {field}")
    area = facts.get("impact_area")
    if area is not None and area not in IMPACT_AREAS:
        problems.append(f"impact_area 取值非法：{area!r}，允许 {list(IMPACT_AREAS)}")
    functional = facts.get("functional")
    if functional is not None and functional not in FUNCTIONAL_STATES:
        problems.append(f"functional 取值非法：{functional!r}，允许 {list(FUNCTIONAL_STATES)}")
    workaround = facts.get("workaround")
    if workaround is not None and workaround not in WORKAROUND_STATES:
        problems.append(f"workaround 取值非法：{workaround!r}，允许 {list(WORKAROUND_STATES)}")
    risk = facts.get("data_risk")
    if risk is not None and risk not in DATA_RISKS:
        problems.append(f"data_risk 取值非法：{risk!r}，允许 {list(DATA_RISKS)}")
    orgs = facts.get("affected_orgs")
    if isinstance(orgs, bool) or not isinstance(orgs, int):
        problems.append("affected_orgs 必须是整数")
    elif not 0 <= orgs <= TOTAL_MEMBER_ORGS:
        problems.append(f"affected_orgs 必须在 0..{TOTAL_MEMBER_ORGS} 之间，实际 {orgs}")
    repair = facts.get("manual_repair")
    if not isinstance(repair, bool):
        problems.append("manual_repair 必须是布尔值")
    return problems


def classify(facts, catalog):
    """返回严重程度与优先级的完整推导。catalog 形如 {"severity":..., "priority":...}。"""
    problems = validate_facts(facts)
    if problems:
        raise ClassificationError("；".join(problems))
    severity_levels = ordered_levels(catalog["severity"]["levels"], SEVERITY_ORDER, "严重程度")
    priority_levels = ordered_levels(catalog["priority"]["levels"], PRIORITY_ORDER, "优先级")
    severity = match_first(facts, severity_levels)
    priority_facts = dict(facts)
    priority_facts["severity"] = severity["name"]
    priority = match_first(priority_facts, priority_levels)
    return {
        "severity": severity["name"],
        "severity_id": severity["id"],
        "severity_criteria": severity["criteria"],
        "severity_text": severity.get("criteria_text", ""),
        "priority": priority["name"],
        "priority_criteria": priority["criteria"],
        "priority_text": priority.get("definition", ""),
        "facts": dict(facts),
    }


def priority_for(severity_name, workaround, affected_orgs, catalog):
    """已知严重程度时求优先级：优先级只读 severity / affected_orgs / workaround。"""
    priority_levels = ordered_levels(catalog["priority"]["levels"], PRIORITY_ORDER, "优先级")
    facts = {
        "severity": severity_name,
        "workaround": workaround,
        "affected_orgs": affected_orgs,
        "impact_area": "core_flow",
        "functional": "degraded",
        "data_risk": "none",
        "manual_repair": False,
    }
    return match_first(facts, priority_levels)["name"]


def priority_matrix(catalog):
    """按「严重程度 × 绕行方案」给出优先级速查表；影响家数按 30、50 两个阈值分档。"""
    rows = []
    for severity_name in SEVERITY_ORDER:
        cells = []
        for workaround in WORKAROUND_STATES:
            low = priority_for(severity_name, workaround, 12, catalog)
            mid = priority_for(severity_name, workaround, 45, catalog)
            high = priority_for(severity_name, workaround, 60, catalog)
            if low == mid == high:
                cell = low
            elif low == mid:
                cell = f"<50 家 {low}；≥50 家 {high}"
            else:
                cell = f"<30 家 {low}；≥30 家 {mid}"
            cells.append(cell)
        rows.append({"severity": severity_name, "cells": cells})
    return rows

