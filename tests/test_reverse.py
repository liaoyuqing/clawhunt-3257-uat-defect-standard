"""反向对照：catalog 被逐项改坏后，校验必须按预期变红。"""

import copy
import unittest

from engine.catalog import ROOT, load_catalog
from engine.negative import build_mutations
from tests._support import load_validator

CATALOG = load_catalog()
VALIDATOR = load_validator()


class ReverseTest(unittest.TestCase):
    def test_every_mutation_turns_red(self):
        mutations = build_mutations(CATALOG)
        self.assertEqual(len(mutations), 15)
        misses = []
        for mutation in mutations:
            broken = mutation["apply"](copy.deepcopy(CATALOG))
            errors, _ = VALIDATOR.validate(broken, ROOT)
            codes = {error.code for error in errors}
            if mutation["expected"] not in codes:
                misses.append((mutation["name"], mutation["expected"], sorted(codes)))
        self.assertEqual(misses, [], f"未按预期变红的样本：{misses}")


if __name__ == "__main__":
    unittest.main()
