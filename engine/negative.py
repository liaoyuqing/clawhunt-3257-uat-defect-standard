"""反向对照样本：把 catalog 逐项故意改坏，验证校验器确实会变红。

每个样本声明「期望被哪条检查拦下」。校验脚本 --self-test-negative 会把
样本逐个喂给同一个 validate()，只有每个样本都命中期望的错误码才算通过——
这证明校验器不是永远返回 PASS 的摆设。
"""

from __future__ import annotations


def _level(catalog, name):
    for level in catalog["severity"]["levels"]:
        if level["name"] == name:
            return level
    raise KeyError(f"没有级别 {name}")


def _example(catalog, example_id):
    for level in catalog["severity"]["levels"]:
        for example in level.get("examples") or []:
            if example["id"] == example_id:
                return example
    raise KeyError(f"没有例子 {example_id}")


def _priority(catalog, name):
    for level in catalog["priority"]["levels"]:
        if level["name"] == name:
            return level
    raise KeyError(f"没有优先级 {name}")


def build_mutations(catalog):
    """返回 [{name, expected, apply}]，apply 接收深拷贝后的 catalog。"""

    def drop_one_minor_example(cat):
        _level(cat, "轻微")["examples"].pop()
        return cat

    def wrong_severity(cat):
        _example(cat, "B1")["facts"] = {
            "impact_area": "ui",
            "functional": "intact",
            "workaround": "none",
            "affected_orgs": 1,
            "data_risk": "none",
            "manual_repair": False,
        }
        return cat

    def wrong_priority(cat):
        _example(cat, "M1")["expected_priority"] = "P0"
        return cat

    def drop_p3(cat):
        cat["priority"]["levels"] = [level for level in cat["priority"]["levels"] if level["name"] != "P3"]
        return cat

    def blank_priority_relation(cat):
        _priority(cat, "P2")["workaround_relation"] = ""
        return cat

    def drop_blocker_rules(cat):
        cat["blocking"]["rules"] = [rule for rule in cat["blocking"]["rules"] if rule.get("level") != "阻断"]
        return cat

    def exempt_severe(cat):
        cat["blocking"]["exemptible_levels"] = ["一般", "轻微", "严重"]
        return cat

    def broken_predicate(cat):
        _level(cat, "阻断")["criteria"] = "impact_area =="
        return cat

    def unknown_field(cat):
        _level(cat, "阻断")["criteria"] = "affectd_area == 'money'"
        return cat

    def missing_scenario(cat):
        del _example(cat, "B1")["scenario"]
        return cat

    def rename_level(cat):
        _level(cat, "阻断")["name"] = "Blocker"
        return cat

    def swap_levels(cat):
        levels = cat["severity"]["levels"]
        levels[1], levels[2] = levels[2], levels[1]
        return cat

    def leak_key_prefix(cat):
        _example(cat, "B1")["title"] = "报价单金额错误" + "（临时密钥 " + "cp" + "h_demo_123456）"
        return cat

    def unknown_blocking_level(cat):
        for rule in cat["blocking"]["rules"]:
            if rule["id"] == "B-03":
                rule["level"] = "灾难"
        return cat

    def not_fictional(cat):
        _example(cat, "B2")["fictional"] = False
        return cat

    return [
        {"name": "删除「轻微」的一个例子", "expected": "E_EXAMPLE_COUNT", "apply": drop_one_minor_example},
        {"name": "把阻断例子的事实改成观感问题", "expected": "E_SEVERITY_MISMATCH", "apply": wrong_severity},
        {"name": "把一般例子的优先级改成 P0", "expected": "E_PRIORITY_MISMATCH", "apply": wrong_priority},
        {"name": "删除 P3 优先级", "expected": "E_PRIORITY_SET", "apply": drop_p3},
        {"name": "清空 P2 的绕行方案关系", "expected": "E_PRIORITY_RELATION", "apply": blank_priority_relation},
        {"name": "删除所有阻断级闸门规则", "expected": "E_BLOCKING_BLOCKER", "apply": drop_blocker_rules},
        {"name": "把「严重」列入可带缺陷上线", "expected": "E_BLOCKING_EXEMPT", "apply": exempt_severe},
        {"name": "判定条件写坏（缺右操作数）", "expected": "E_PREDICATE_PARSE", "apply": broken_predicate},
        {"name": "判定条件引用拼错的字段", "expected": "E_PREDICATE_EVAL", "apply": unknown_field},
        {"name": "例子缺少场景字段", "expected": "E_EXAMPLE_FIELDS", "apply": missing_scenario},
        {"name": "把「阻断」改名为 Blocker", "expected": "E_LEVEL_SET", "apply": rename_level},
        {"name": "调换「严重」与「一般」的声明顺序", "expected": "E_LEVEL_ORDER", "apply": swap_levels},
        {"name": "例子标题写入平台密钥前缀", "expected": "E_SECRET_SCAN", "apply": leak_key_prefix},
        {"name": "闸门规则引用不存在的级别", "expected": "E_BLOCKING_LEVEL_UNKNOWN", "apply": unknown_blocking_level},
        {"name": "例子取消虚构标记", "expected": "E_EXAMPLE_FICTIONAL", "apply": not_fictional},
    ]

