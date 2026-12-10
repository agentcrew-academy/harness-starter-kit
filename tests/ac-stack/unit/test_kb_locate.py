"""SPEC D1 (one-line pointer): the plugin remembers only where the knowledge base is, as one line in its own data area, and finds the knowledge base again from it."""
import unittest
from _support import SpecTestCase, tree_hash


class KbLocate(SpecTestCase):
    needs = ("kb_locate.py", "kb_init.py")

    def test_set_then_get_returns_the_same_folder(self):
        data, kb = self.tmp(), self.new_kb()
        self.ok(self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", kb))
        got = self.ok(self.run_script("kb_locate.py", "get", "--data-dir", data, "--cwd", self.tmp()))
        self.assertEqual(got.out.strip(), str(kb))

    def test_pointer_is_one_line_and_the_only_thing_stored_in_the_data_area(self):
        data, kb = self.tmp(), self.new_kb()
        self.ok(self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", kb))
        files = [p for p in data.rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in files], ["kb-location"])
        self.assertEqual(files[0].read_text(encoding="utf-8"), str(kb) + "\n")

    def test_set_does_not_touch_the_knowledge_base(self):
        data, kb = self.tmp(), self.new_kb()
        before = tree_hash(kb)
        self.ok(self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", kb))
        self.assertEqual(tree_hash(kb), before)

    def test_set_refuses_a_folder_that_is_not_a_knowledge_base(self):
        data, plain = self.tmp(), self.tmp()
        r = self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", plain)
        self.assertEqual(r.code, 2, repr(r))
        self.assertEqual(list(data.iterdir()), [])

    def test_get_without_setup_says_so_instead_of_guessing(self):
        r = self.run_script("kb_locate.py", "get", "--data-dir", self.tmp(), "--cwd", self.tmp())
        self.assertEqual(r.code, 3, repr(r))
        self.assertEqual(r.out.strip(), "")

    def test_get_falls_back_to_the_knowledge_base_you_are_standing_in(self):
        # after a reinstall the data area is empty; opening a chat inside the KB must still work
        kb = self.new_kb()
        inner = kb / "projects"
        got = self.ok(self.run_script("kb_locate.py", "get", "--data-dir", self.tmp(), "--cwd", inner))
        self.assertEqual(got.out.strip(), str(kb))

    def test_get_reports_a_moved_knowledge_base_and_never_recreates_it(self):
        data, parent = self.tmp(), self.tmp()
        kb = self.new_kb(parent)
        self.ok(self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", kb))
        kb.rename(parent / "moved")
        r = self.run_script("kb_locate.py", "get", "--data-dir", data, "--cwd", self.tmp())
        self.assertEqual(r.code, 4, repr(r))
        self.assertIn(str(kb), r.err)
        self.assertFalse(kb.exists())

    def test_clear_removes_only_the_pointer(self):
        data, kb = self.tmp(), self.new_kb()
        self.ok(self.run_script("kb_locate.py", "set", "--data-dir", data, "--kb", kb))
        before = tree_hash(kb)
        self.ok(self.run_script("kb_locate.py", "clear", "--data-dir", data))
        self.assertFalse((data / "kb-location").exists())
        self.assertEqual(tree_hash(kb), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
