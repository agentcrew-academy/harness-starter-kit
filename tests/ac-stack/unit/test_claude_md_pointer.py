"""SPEC P1 (one marked line in CLAUDE.md): the only thing setup adds to the owner's CLAUDE.md is one marked line pointing at the system card in the knowledge base; it can be added twice or removed without changing anything else."""
import unittest
from _support import SpecTestCase, SYSTEM_CARD

MARK = "ac-stack:pointer"
ORIGINAL = "# 我的規則\n\n- 文件寫繁體中文\n- 不要用 emoji\n"


class ClaudeMdPointer(SpecTestCase):
    needs = ("claude_md_pointer.py", "kb_init.py")

    def kb_with_card(self):
        kb = self.new_kb()
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        return kb

    def test_adds_exactly_one_line_and_keeps_the_rest_byte_identical(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        after = f.read_text(encoding="utf-8")
        self.assertTrue(after.startswith(ORIGINAL))
        added = after[len(ORIGINAL):]
        self.assertEqual(added.count("\n"), 1, repr(added))
        self.assertTrue(added.endswith("\n"))
        self.assertIn(MARK, added)

    def test_the_line_names_the_system_card_in_the_knowledge_base_and_when_to_read_it(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        line = [l for l in f.read_text(encoding="utf-8").splitlines() if MARK in l][0]
        self.assertIn(str(kb / "_system" / "taste" / "system-card.md"), line)
        self.assertIn("系統卡", line)
        prose = line.replace(str(kb / "_system" / "taste" / "system-card.md"), "")
        cjk = [c for c in prose if "\u4e00" <= c <= "\u9fff"]
        self.assertGreaterEqual(len(cjk), 10, "the line must say in which situation to read the card, not just give a path")

    def test_the_line_survives_plugin_removal_because_it_never_points_into_the_plugin(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        line = [l for l in f.read_text(encoding="utf-8").splitlines() if MARK in l][0]
        for forbidden in ("plugins/cache", "CLAUDE_PLUGIN", str(self.plugin_dir), "/ac-stack:"):
            self.assertNotIn(forbidden, line)

    def test_file_without_a_final_newline_keeps_its_last_line_intact(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", "last line without newline")
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        lines = f.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "last line without newline")
        self.assertEqual(len(lines), 2)

    def test_adding_twice_is_the_same_as_adding_once(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        once = f.read_bytes()
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        self.assertEqual(f.read_bytes(), once)

    def test_pointing_at_a_new_knowledge_base_replaces_the_line_instead_of_adding_another(self):
        kb1, kb2 = self.kb_with_card(), self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb1))
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb2))
        text = f.read_text(encoding="utf-8")
        self.assertEqual(text.count(MARK), 1)
        self.assertIn(str(kb2), text)
        self.assertNotIn(str(kb1), text)

    def test_missing_file_is_created_with_only_that_line(self):
        kb = self.kb_with_card()
        f = self.tmp() / ".claude" / "CLAUDE.md"
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        self.assertEqual(len(f.read_text(encoding="utf-8").splitlines()), 1)

    def test_remove_restores_the_original_bytes(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        self.ok(self.run_script("claude_md_pointer.py", "remove", "--file", f))
        self.assertEqual(f.read_text(encoding="utf-8"), ORIGINAL)

    def test_preview_shows_the_line_and_writes_nothing(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        r = self.ok(self.run_script("claude_md_pointer.py", "preview", "--file", f, "--kb", kb))
        self.assertIn(MARK, r.out)
        self.assertEqual(f.read_text(encoding="utf-8"), ORIGINAL)

    def test_refuses_to_point_at_a_knowledge_base_with_no_system_card(self):
        kb = self.new_kb()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        r = self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb)
        self.assertEqual(r.code, 2, repr(r))
        self.assertEqual(f.read_text(encoding="utf-8"), ORIGINAL)

    def test_status_tells_whether_the_pointer_still_resolves(self):
        kb = self.kb_with_card()
        f = self.write(self.tmp() / "CLAUDE.md", ORIGINAL)
        self.assertFalse(self.ok(self.run_script("claude_md_pointer.py", "status", "--file", f)).json()["present"])
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", f, "--kb", kb))
        s = self.ok(self.run_script("claude_md_pointer.py", "status", "--file", f)).json()
        self.assertEqual((s["present"], s["target_exists"]), (True, True))
        (kb / "_system" / "taste" / "system-card.md").unlink()
        s = self.ok(self.run_script("claude_md_pointer.py", "status", "--file", f)).json()
        self.assertEqual((s["present"], s["target_exists"]), (True, False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
