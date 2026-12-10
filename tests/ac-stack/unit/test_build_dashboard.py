"""SPEC B1 (dashboard is a read-only view of the master files): the dashboard page is generated only from projects/*.md, never invents or drops a todo silently, and writes nothing but its own page."""
import json
import re
import unittest
from _support import SpecTestCase, tree_hash, MASTER_A, MASTER_B

TODAY = "2026-12-13"


def counts(stdout):
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", stdout)}


class BuildDashboard(SpecTestCase):
    needs = ("build_dashboard.py", "kb_init.py")

    def kb(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", MASTER_A)
        self.write(kb / "projects" / "b.md", MASTER_B)
        return kb

    def build(self, kb):
        return self.run_script("build_dashboard.py", kb, "--today", TODAY)

    def html(self, kb):
        return (kb / "dashboard" / "index.html").read_text(encoding="utf-8")

    def test_counts_match_the_master_files(self):
        kb = self.kb()
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["masters"], c["open"], c["review"]), (2, 4, 1))

    def test_every_open_todo_is_on_the_page_and_done_ones_are_not(self):
        kb = self.kb()
        self.ok(self.build(kb))
        html = self.html(kb)
        for text in ("確認最終定價", "把海報文案整理成三個版本", "財務回覆成本表", "訂住宿", "擬給通路的上架通知信"):
            self.assertIn(text, html)
        self.assertNotIn("收齊三家通路的上架規格", html)

    def test_overdue_is_computed_from_the_given_day(self):
        kb = self.kb()
        self.ok(self.build(kb))
        self.assertIn("逾期 3 天", self.html(kb))
        self.ok(self.run_script("build_dashboard.py", kb, "--today", "2026-12-10"))
        self.assertNotRegex(self.html(kb), r"逾期 \d+ 天")  # a fixed heading may say the word; no item may be marked late

    def test_writes_only_its_own_page(self):
        kb = self.kb()
        before = tree_hash(kb, skip=("dashboard/index.html",))
        self.ok(self.build(kb))
        self.assertEqual(tree_hash(kb, skip=("dashboard/index.html",)), before)

    def test_a_todo_written_outside_a_master_file_is_surfaced(self):
        kb = self.kb()
        self.write(kb / "notes" / "meeting.md", "- [ ] 漏在會議筆記裡的待辦\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["stray"], 1)
        html = self.html(kb)
        self.assertIn("漏在會議筆記裡的待辦", html)
        self.assertIn("notes/meeting.md", html)

    def test_a_deadline_it_cannot_read_is_reported_not_dropped(self):
        kb = self.kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n- [ ] 交報告 期限:下週三\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["unread"], 1)
        self.assertIn("交報告", self.html(kb))

    def test_todo_text_cannot_inject_markup(self):
        kb = self.kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n- [ ] <script>alert(1)</script> 檢查\n")
        self.ok(self.build(kb))
        self.assertNotIn("<script>alert(1)</script>", self.html(kb))

    def test_page_opens_offline(self):
        kb = self.kb()
        self.ok(self.build(kb))
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']?https?://""", self.html(kb)), [])

    def test_owner_layout_choices_are_respected_and_a_broken_config_does_not_stop_the_build(self):
        kb = self.kb()
        self.write(kb / "dashboard" / "config.json", json.dumps({"page_title": "我的中控台"}, ensure_ascii=False))
        self.ok(self.build(kb))
        self.assertIn("我的中控台", self.html(kb))
        self.write(kb / "dashboard" / "config.json", "{broken")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["masters"], 2)

    def test_without_master_files_folder_it_fails_and_writes_no_page(self):
        empty = self.tmp()
        r = self.run_script("build_dashboard.py", empty, "--today", TODAY)
        self.assertNotEqual(r.code, 0)
        self.assertFalse((empty / "dashboard" / "index.html").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
