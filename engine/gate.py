"""上线准入闸门：把「阻止上线的缺陷条件」变成可执行判定。

输入是未关闭缺陷清单（每条含 id/title/facts，可选 waiver），输出是
「阻止上线 / 允许上线」、命中的闸门规则、被豁免的条目与技术债清单。
严重程度一律由引擎重算，不采信缺陷单上自报的等级。
"""

from __future__ import annotations

from .classify import SEVERITY_ORDER, classify
from .predicate import evaluate, parse

BLOCKED = "阻止上线"
ALLOWED = "允许上线"
MAX_WAIVER_DAYS = 7


def _severity_of(defect, catalog):
    return classify(defect["facts"], catalog)["severity"]


def _waiver_check(defect, rule):
    """豁免只在规则声明可豁免、且豁免信息完整且在期限内时成立。"""
    if not rule.get("exemptible", False):
        return False, "该规则不可豁免"
    waiver = defect.get("waiver") or {}
    if not waiver.get("approved"):
        return False, "无已批准的豁免"
    days = waiver.get("expires_in_days")
    if isinstance(days, bool) or not isinstance(days, int):
        return False, "豁免缺少修复期限（整数天数）"
    if days < 0 or days > MAX_WAIVER_DAYS:
        return False, f"豁免期限 {days} 天超出上限 {MAX_WAIVER_DAYS} 天"
    if not waiver.get("workaround_case"):
        return False, "豁免缺少绕行方案验收用例编号"
    approver = waiver.get("approved_by") or "验收负责人"
    return True, f"{approver} 已批准，{days} 天内修复，绕行用例 {waiver.get('workaround_case')}"


def evaluate_gate(open_defects, catalog):
    """返回闸门判定结果；open_defects 为未关闭缺陷列表。"""
    blocking = catalog["blocking"]
    rules = blocking["rules"]
    counts = {name: 0 for name in SEVERITY_ORDER}
    classified = []
    for defect in open_defects:
        info = classify(defect["facts"], catalog)
        counts[info["severity"]] += 1
        classified.append({
            "id": defect.get("id"),
            "title": defect.get("title", ""),
            "severity": info["severity"],
            "priority": info["priority"],
            "facts": defect["facts"],
            "waiver": defect.get("waiver"),
        })

    blocking_hits = []
    waived_hits = []
    aggregates = []
    for rule in rules:
        predicate = rule.get("predicate")
        if predicate:
            for item in classified:
                facts = dict(item["facts"])
                facts["severity"] = item["severity"]
                if not evaluate(parse(predicate), facts):
                    continue
                ok, note = _waiver_check(item, rule)
                entry = {
                    "rule": rule["id"],
                    "rule_level": rule.get("level"),
                    "defect": item["id"],
                    "title": item["title"],
                    "severity": item["severity"],
                    "priority": item["priority"],
                    "action": rule.get("action", BLOCKED),
                    "waived": ok,
                    "note": note,
                }
                (waived_hits if ok else blocking_hits).append(entry)
        aggregate = rule.get("aggregate")
        if aggregate:
            level = aggregate.get("level")
            threshold = aggregate.get("threshold", 0)
            actual = counts.get(level, 0)
            triggered = actual > threshold
            aggregates.append({
                "rule": rule["id"],
                "level": level,
                "count": actual,
                "threshold": threshold,
                "triggered": triggered,
                "action": rule.get("action", BLOCKED),
            })
            if triggered:
                blocking_hits.append({
                    "rule": rule["id"],
                    "rule_level": rule.get("level"),
                    "defect": None,
                    "title": f"{level}级未关闭缺陷 {actual} 条，超过阈值 {threshold}",
                    "severity": level,
                    "priority": None,
                    "action": rule.get("action", BLOCKED),
                    "waived": False,
                    "note": rule.get("statement", ""),
                })

    debt_levels = set(blocking.get("exemptible_levels", []))
    debt = [
        {
            "defect": item["id"],
            "severity": item["severity"],
            "priority": item["priority"],
            "title": item["title"],
        }
        for item in classified
        if item["severity"] in debt_levels
    ]

    decision = BLOCKED if blocking_hits else ALLOWED
    return {
        "decision": decision,
        "blocking": blocking_hits,
        "waived": waived_hits,
        "debt": debt,
        "aggregates": aggregates,
        "counts": counts,
        "total_open": len(classified),
    }


def render_gate(result):
    """把闸门结果渲染成便于粘贴进上线评审记录的文本。"""
    lines = []
    lines.append(f"上线结论：{result['decision']}")
    lines.append(f"未关闭缺陷：{result['total_open']} 条" + "（" + "、".join(f"{k} {v}" for k, v in result["counts"].items()) + "）")
    if result["blocking"]:
        lines.append("命中阻止上线规则：")
        for hit in result["blocking"]:
            lines.append(f"- {hit['rule']}（{hit['action']}）缺陷 {hit['defect'] or '（汇总）'}：{hit['title']}｜{hit['note']}")
    else:
        lines.append("未命中任何阻止上线规则。")
    if result["waived"]:
        lines.append("已豁免（仍需在上线记录中登记）：")
        for hit in result["waived"]:
            lines.append(f"- {hit['rule']} 缺陷 {hit['defect']}：{hit['note']}")
    if result["debt"]:
        lines.append("可带缺陷上线，需登记技术债：")
        for item in result["debt"]:
            lines.append(f"- {item['defect']}（{item['severity']} / {item['priority']}）：{item['title']}")
    return "\n".join(lines)

