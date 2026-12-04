"""谓词求值：优先级、括号、列表、常量与错误处理。"""

import unittest

from engine.predicate import (
    PredicateEvalError,
    PredicateSyntaxError,
    evaluate_text,
    fields,
)

BASE = {
    "severity": "阻断",
    "impact_area": "money",
    "functional": "degraded",
    "workaround": "none",
    "affected_orgs": 45,
    "data_risk": "none",
    "manual_repair": False,
}


class PredicateTest(unittest.TestCase):
    def test_and_binds_tighter_than_or(self):
        facts = {"a": 1, "b": 0, "c": 0}
        self.assertTrue(evaluate_text("a == 1 or b == 2 and c == 3", facts))

    def test_parentheses_override_precedence(self):
        facts = {"a": 1, "b": 0, "c": 0}
        self.assertFalse(evaluate_text("(a == 1 or b == 2) and c == 3", facts))

    def test_in_list_and_not(self):
        self.assertTrue(
            evaluate_text("impact_area in ['money','authz'] and not manual_repair", BASE)
        )
        self.assertFalse(evaluate_text("impact_area in ['report','ui']", BASE))

    def test_true_constant_makes_last_level_total(self):
        self.assertTrue(evaluate_text("true", {}))

    def test_numeric_threshold(self):
        self.assertTrue(evaluate_text("affected_orgs >= 30", BASE))
        self.assertFalse(evaluate_text("affected_orgs > 45", BASE))

    def test_bool_field_only_supports_equality(self):
        with self.assertRaises(PredicateEvalError):
            evaluate_text("manual_repair > false", BASE)

    def test_type_mismatch_rejected(self):
        with self.assertRaises(PredicateEvalError):
            evaluate_text("affected_orgs > '30'", BASE)

    def test_missing_field_rejected(self):
        with self.assertRaises(PredicateEvalError):
            evaluate_text("nonexistent == 1", BASE)

    def test_syntax_error_rejected(self):
        with self.assertRaises(PredicateSyntaxError):
            evaluate_text("impact_area in", BASE)

    def test_fields_collects_referenced_paths(self):
        found = set(fields("severity == '阻断' and affected_orgs >= 30"))
        self.assertEqual(found, {"severity", "affected_orgs"})


if __name__ == "__main__":
    unittest.main()
