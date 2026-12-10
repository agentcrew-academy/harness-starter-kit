"""SPEC K3 (original folders are read-only): the plugin can prove the owner's original project folders were only read, by comparing a listing snapshot, and stores that snapshot inside the knowledge base only."""
import os
import re
import unittest
from _support import SpecTestCase, tree_hash


class SourceCheck(SpecTestCase):
    needs = ("source_check.py", "kb_init.py")

    def setup_pair(self):
        kb, src = self.new_kb(), self.tmp()
        self.write(src / "plan.md", "v1")
        self.write(src / "sub" / "data.csv", "1,2")
        return kb, src

    def different(self, kb):
        out = self.ok(self.run_script("source_check.py", "check", kb)).out
        return int(re.search(r"different=(\d+)", out).group(1)), out

    def test_untouched_folder_reports_zero_differences(self):
        kb, src = self.setup_pair()
        self.ok(self.run_script("source_check.py", "snapshot", kb, src))
        self.assertEqual(self.different(kb)[0], 0)

    def test_changed_added_and_removed_files_are_each_named(self):
        kb, src = self.setup_pair()
        self.ok(self.run_script("source_check.py", "snapshot", kb, src))
        (src / "plan.md").write_text("v2 is longer", encoding="utf-8")
        (src / "new.txt").write_text("n", encoding="utf-8")
        os.remove(src / "sub" / "data.csv")
        n, out = self.different(kb)
        self.assertEqual(n, 3)
        for name in ("plan.md", "new.txt", "data.csv"):
            self.assertIn(name, out)

    def test_snapshot_reads_listings_only_and_writes_only_inside_the_kb(self):
        kb, src = self.setup_pair()
        before_src = tree_hash(src)
        before_kb = set(tree_hash(kb))
        self.ok(self.run_script("source_check.py", "snapshot", kb, src))
        self.assertEqual(tree_hash(src), before_src)
        self.assertEqual(set(tree_hash(kb)) - before_kb, {"_system/source-snapshot.json"})
        self.assertNotIn("v1", (kb / "_system" / "source-snapshot.json").read_text(encoding="utf-8"))

    def test_check_before_any_snapshot_fails_with_a_reason(self):
        kb = self.new_kb()
        r = self.run_script("source_check.py", "check", kb)
        self.assertNotEqual(r.code, 0)
        self.assertIn("snapshot", (r.err + r.out).lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
