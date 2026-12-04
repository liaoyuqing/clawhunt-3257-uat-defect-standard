"""闸门：三份样例、豁免有效期、手填等级与汇总阈值。"""

import unittest

from engine.catalog import load_catalog
from engine.gate import ALLOWED, BLOCKED, evaluate_gate
from tests._support import load_defects

CATALOG = load_catalog()


def defect(defect_id, **facts):
    base = {
        "impact_area": "ui",
        "functional": "intact",
        "workaround": "none",
        "affected_orgs": 10,
        "data_risk": "none",
        "manual_repair": False,
    }
    base.update(facts)
    return {"id": defect_id, "title": defect_id, "facts": base}


class GateTest(unittest.TestCase):
    def test_blocked_sample_blocks(self):
        result = evaluate_gate(load_defects("open-defects-blocked.json"), CATALOG)
        self.assertEqual(result["decision"], BLOCKED)
        rules = {hit["rule"] for hit in result["blocking"]}
        self.assertTrue({"B-01", "B-03", "B-04"}.issubset(rules), rules)

    def test_allowed_sample_allows_with_debt(self):
        result = evaluate_gate(load_defects("open-defects-allowed.json"), CATALOG)
        self.assertEqual(result["decision"], ALLOWED)
        self.assertEqual(
            [item["defect"] for item in result["debt"]],
            ["UAT-201", "UAT-202", "UAT-203", "UAT-204"],
        )

    def test_waived_sample_allows(self):
        result = evaluate_gate(load_defects("open-defects-waived.json"), CATALOG)
        self.assertEqual(result["decision"], ALLOWED)
        self.assertTrue(any(hit["rule"] == "B-03" for hit in result["waived"]))

    def test_waiver_longer_than_seven_days_blocks(self):
        defects = load_defects("open-defects-waived.json")
        defects[0]["waiver"]["expires_in_days"] = 9
        result = evaluate_gate(defects, CATALOG)
        self.assertEqual(result["decision"], BLOCKED)
        self.assertTrue(any(hit["rule"] == "B-03" for hit in result["blocking"]))

    def test_waiver_without_case_id_blocks(self):
        defects = load_defects("open-defects-waived.json")
        defects[0]["waiver"].pop("workaround_case")
        result = evaluate_gate(defects, CATALOG)
        self.assertEqual(result["decision"], BLOCKED)

    def test_self_reported_severity_is_ignored(self):
        item = defect("UAT-999", impact_area="money", functional="degraded", affected_orgs=1)
        item["severity"] = "轻微"
        result = evaluate_gate([item], CATALOG)
        self.assertEqual(result["decision"], BLOCKED)
        self.assertTrue(any(hit["rule"] == "B-04" for hit in result["blocking"]))

    def test_more_than_fifteen_general_defects_block(self):
        defects = [
            defect(f"UAT-{index:03d}", impact_area="report", affected_orgs=55)
            for index in range(1, 17)
        ]
        result = evaluate_gate(defects, CATALOG)
        self.assertEqual(result["decision"], BLOCKED)
        self.assertEqual(result["counts"]["一般"], 16)
        self.assertTrue(any(agg["triggered"] for agg in result["aggregates"]))

    def test_fifteen_general_defects_still_allow(self):
        defects = [
            defect(f"UAT-{index:03d}", impact_area="report", affected_orgs=55)
            for index in range(1, 16)
        ]
        result = evaluate_gate(defects, CATALOG)
        self.assertEqual(result["decision"], ALLOWED)


if __name__ == "__main__":
    unittest.main()
