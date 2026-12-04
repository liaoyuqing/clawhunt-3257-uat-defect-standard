"""定级：8 个例子与 6 个边界用例必须能按事实复算。"""

import unittest

from engine.catalog import load_catalog
from engine.classify import (
    PRIORITY_ORDER,
    SEVERITY_ORDER,
    ClassificationError,
    classify,
    priority_matrix,
    validate_facts,
)

CATALOG = load_catalog()


class ClassifyTest(unittest.TestCase):
    def test_every_level_has_two_examples(self):
        for level in CATALOG["severity"]["levels"]:
            self.assertEqual(len(level["examples"]), 2, level["name"])

    def test_every_example_recomputes(self):
        seen = 0
        for level in CATALOG["severity"]["levels"]:
            for example in level["examples"]:
                info = classify(example["facts"], CATALOG)
                self.assertEqual(info["severity"], example["expected_severity"], example["id"])
                self.assertEqual(info["priority"], example["expected_priority"], example["id"])
                seen += 1
        self.assertEqual(seen, 8)

    def test_boundary_cases_recompute(self):
        for case in CATALOG["boundary"]["cases"]:
            info = classify(case["facts"], CATALOG)
            self.assertEqual(
                (info["severity"], info["priority"]),
                (case["expected_severity"], case["expected_priority"]),
                case["id"],
            )

    def test_money_error_is_blocking_even_for_one_org(self):
        facts = dict(
            impact_area="money",
            functional="degraded",
            workaround="partial",
            affected_orgs=1,
            data_risk="none",
            manual_repair=False,
        )
        info = classify(facts, CATALOG)
        self.assertEqual(info["severity"], "阻断")
        self.assertEqual(info["priority"], "P1")

    def test_out_of_range_orgs_rejected(self):
        facts = {
            "impact_area": "ui",
            "functional": "intact",
            "workaround": "none",
            "affected_orgs": 101,
            "data_risk": "none",
            "manual_repair": False,
        }
        self.assertTrue(validate_facts(facts))
        with self.assertRaises(ClassificationError):
            classify(facts, CATALOG)

    def test_priority_matrix_covers_all_levels_and_workarounds(self):
        rows = priority_matrix(CATALOG)
        self.assertEqual([row["severity"] for row in rows], list(SEVERITY_ORDER))
        for row in rows:
            self.assertEqual(len(row["cells"]), 3, row["severity"])
        self.assertIn("P0", priority_matrix(CATALOG)[0]["cells"][0])
        self.assertEqual(PRIORITY_ORDER, ("P0", "P1", "P2", "P3"))


if __name__ == "__main__":
    unittest.main()
