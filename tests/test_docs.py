"""正文一致性：校验必须通过、锚点齐全、生成表不漂移。"""

import unittest

from engine.catalog import BLOCKING_DOC, MATRIX_DOC, ROOT, STANDARD_DOC, load_catalog
from engine.render import render_matrix_document, stale_blocks
from tests._support import load_validator

CATALOG = load_catalog()
VALIDATOR = load_validator()


class DocsTest(unittest.TestCase):
    def test_validation_passes(self):
        errors, stats = VALIDATOR.validate(CATALOG, ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(stats["levels"], 4)
        self.assertEqual(stats["examples"], 8)
        self.assertEqual(stats["priorities"], 4)
        self.assertEqual(stats["boundary"], 6)
        self.assertEqual(stats["blocking_rules"], 5)

    def test_standard_document_has_all_anchors(self):
        text = (ROOT / STANDARD_DOC).read_text(encoding="utf-8")
        for level in CATALOG["severity"]["levels"]:
            self.assertIn(f"<!-- ac1:level:{level['name']} -->", text)
            for example in level["examples"]:
                self.assertIn(f"<!-- ac1:example:{example['id']} -->", text)
        for level in CATALOG["priority"]["levels"]:
            self.assertIn(f"<!-- ac2:priority:{level['name']} -->", text)

    def test_release_document_has_all_rule_anchors(self):
        text = (ROOT / BLOCKING_DOC).read_text(encoding="utf-8")
        for rule in CATALOG["blocking"]["rules"]:
            self.assertIn(f"<!-- ac3:rule:{rule['id']} -->", text)

    def test_generated_blocks_are_in_sync(self):
        standard = (ROOT / STANDARD_DOC).read_text(encoding="utf-8")
        release = (ROOT / BLOCKING_DOC).read_text(encoding="utf-8")
        self.assertEqual(
            stale_blocks(standard, CATALOG, ("severity-table", "priority-table", "matrix-table", "example-table")),
            [],
        )
        self.assertEqual(stale_blocks(release, CATALOG, ("blocking-table",)), [])

    def test_matrix_document_is_current(self):
        expected = render_matrix_document(CATALOG)
        actual = (ROOT / MATRIX_DOC).read_text(encoding="utf-8")
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
