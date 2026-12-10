"""SPEC R3 (free-tier default rules ship as data, with nothing private in them): the plugin carries a small list of default rules the owner can adopt or decline, each explained, none containing the author's personal details."""
import json
import re
import unittest
from _support import SpecTestCase, PLUGIN, NOT_IMPLEMENTED, REPO

RULES = PLUGIN / "rules" / "default-rules.json"
PRIVATE = [
    r"/Users/", r"~/", r"[\w.+-]+@[\w-]+\.[\w.]+", r"\b\d{2,4}[- ]\d{3,4}[- ]\d{3,4}\b",
    r"NT\$|US\$|\$\s?\d|\d+\s?(元|萬|美元|泰銖)", r"Dustin|鄧|Peet|曼谷|Alife|GMAT|PDT",
]


class DefaultRules(SpecTestCase):
    def load(self):
        if not RULES.is_file():
            self.fail("%s: %s does not exist yet" % (NOT_IMPLEMENTED, RULES.relative_to(REPO)))
        return json.loads(RULES.read_text(encoding="utf-8"))

    def test_every_rule_is_explained_and_has_a_recommendation(self):
        rules = self.load()["rules"]
        self.assertEqual(len(rules), 16, "the owner decided on 16 free-tier rules (2026-12-10)")
        for r in rules:
            for key in ("id", "title", "text", "why"):
                self.assertTrue(str(r.get(key, "")).strip(), (r.get("id"), key))
            self.assertIn(r["rec"], ("採納", "不採納"), r["id"])

    def test_ids_are_unique_and_only_free_tier_rules_ship_here(self):
        rules = self.load()["rules"]
        ids = [r["id"] for r in rules]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({r["tier"] for r in rules}, {"free"})

    def test_nothing_private_is_in_the_rules(self):
        text = RULES.read_text(encoding="utf-8") if RULES.is_file() else self.load()
        for pattern in PRIVATE:
            self.assertIsNone(re.search(pattern, text), pattern)

    def test_the_file_carries_a_version_so_later_updates_can_be_told_apart(self):
        self.assertRegex(str(self.load().get("version", "")), r"^\d{4}\.\d{1,2}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
