"""SPEC M1 (11/28 workshop data moves in): data kept by the old taste-system skill is copied into the knowledge base unchanged, the old skill is left for the owner to remove, and nothing is overwritten."""
import unittest
from _support import SpecTestCase, tree_hash

OLD_PRECEDENTS = """---
mode: 先附票擬
started: 2026-11-28
---
# 判例簿

### P-0001｜2026-11-28｜確認信裡，對方提的日期不寫成我方承諾
- 決定：不採納。
- 範圍：以後照辦
- 以後怎麼判：對方提出的時間一律列「待確認」，除非我方已明確答應。
"""


class MigrateLegacy(SpecTestCase):
    needs = ("migrate_legacy.py", "kb_init.py")

    def home(self):
        h = self.tmp()
        old = h / ".claude" / "skills" / "taste-system"
        self.write(old / "SKILL.md", "---\nname: taste-system\ndescription: x\n---\n")
        self.write(old / "my-taste" / "system-card.md", "card body\n")
        self.write(old / "my-taste" / "system-card-evidence.md", "evidence body\n")
        self.write(old / "my-taste" / "precedents.md", OLD_PRECEDENTS)
        self.write(old / "my-taste" / "reviews" / "2026-11-28-x.html", "<html></html>")
        self.write(old / "my-taste" / "_work" / "scratch.txt", "temp")
        return h

    def test_detect_reports_what_is_there(self):
        got = self.ok(self.run_script("migrate_legacy.py", "detect", "--home", self.home())).json()
        self.assertTrue(got["found"])
        self.assertIn("precedents.md", got["files"])

    def test_detect_on_a_home_without_the_old_skill(self):
        got = self.ok(self.run_script("migrate_legacy.py", "detect", "--home", self.tmp())).json()
        self.assertFalse(got["found"])

    def test_migrate_copies_every_data_file_unchanged(self):
        h, kb = self.home(), self.new_kb()
        self.ok(self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb))
        src = h / ".claude" / "skills" / "taste-system" / "my-taste"
        dst = kb / "_system" / "taste"
        for rel in ("system-card.md", "system-card-evidence.md", "precedents.md", "reviews/2026-11-28-x.html"):
            self.assertEqual((dst / rel).read_bytes(), (src / rel).read_bytes(), rel)

    def test_scratch_work_files_are_not_carried_over(self):
        h, kb = self.home(), self.new_kb()
        self.ok(self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb))
        self.assertFalse((kb / "_system" / "taste" / "_work" / "scratch.txt").exists())

    def test_the_old_skill_and_its_data_are_left_exactly_as_they_were(self):
        h, kb = self.home(), self.new_kb()
        before = tree_hash(h)
        r = self.ok(self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb))
        self.assertEqual(tree_hash(h), before)
        self.assertIn(str(h / ".claude" / "skills" / "taste-system"), r.json()["remove_yourself"])

    def test_never_overwrites_a_different_file_already_in_the_knowledge_base(self):
        h, kb = self.home(), self.new_kb()
        mine = self.write(kb / "_system" / "taste" / "system-card.md", "my newer card\n")
        before = tree_hash(kb)
        r = self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb)
        self.assertEqual(r.code, 5, repr(r))
        self.assertEqual(mine.read_text(encoding="utf-8"), "my newer card\n")
        self.assertEqual(tree_hash(kb), before, "a refused migration copies nothing at all")

    def test_migrating_twice_is_harmless(self):
        h, kb = self.home(), self.new_kb()
        self.ok(self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb))
        once = tree_hash(kb)
        self.ok(self.run_script("migrate_legacy.py", "migrate", "--home", h, "--kb", kb))
        self.assertEqual(tree_hash(kb), once)

    def test_migrate_without_the_old_skill_fails_cleanly(self):
        kb = self.new_kb()
        before = tree_hash(kb)
        r = self.run_script("migrate_legacy.py", "migrate", "--home", self.tmp(), "--kb", kb)
        self.assertEqual(r.code, 3, repr(r))
        self.assertEqual(tree_hash(kb), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
