"""SPEC S2 (system card freshness): the plugin can tell from the card's own header whether a card exists and whether its review date has passed, without changing the card."""
import unittest
from _support import SpecTestCase, tree_hash, SYSTEM_CARD


class CardStatus(SpecTestCase):
    needs = ("card_status.py", "kb_init.py")

    def status(self, kb, today):
        return self.ok(self.run_script("card_status.py", "--kb", kb, "--today", today)).json()

    def test_no_card_yet(self):
        s = self.status(self.new_kb(), "2026-12-13")
        self.assertEqual((s["exists"], s["due"]), (False, False))

    def test_card_is_due_only_after_its_review_date(self):
        kb = self.new_kb()
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        self.assertFalse(self.status(kb, "2026-12-28")["due"])
        s = self.status(kb, "2026-12-29")
        self.assertEqual((s["exists"], s["due"], s["next_review"]), (True, True, "2026-12-28"))

    def test_a_card_with_no_readable_review_date_is_treated_as_due(self):
        kb = self.new_kb()
        self.write(kb / "_system" / "taste" / "system-card.md", "# 系統卡\n沒有開頭欄位\n")
        self.assertTrue(self.status(kb, "2026-12-13")["due"])

    def test_checking_changes_nothing(self):
        kb = self.new_kb()
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        before = tree_hash(kb)
        self.status(kb, "2027-01-01")
        self.assertEqual(tree_hash(kb), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
