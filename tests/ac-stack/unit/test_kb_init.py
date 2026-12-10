"""SPEC K1/K2 (knowledge-base skeleton, adopt an existing folder): a new knowledge base is plain markdown folders; an existing folder is adopted by adding an index only, never moving or changing the owner's files."""
import json
import shutil
import subprocess
import sys
import unittest
from _support import SpecTestCase, tree_hash, MARKER, MASTER_A, PLUGIN


class NewKnowledgeBase(SpecTestCase):
    needs = ("kb_init.py",)

    def test_creates_the_plain_folder_skeleton(self):
        kb = self.tmp() / "my-kb"
        r = self.ok(self.run_script("kb_init.py", "--kb", kb, "--today", "2026-12-13"))
        for rel in ("projects", "sources", "outputs", "dashboard", "_system/taste/reviews"):
            self.assertTrue((kb / rel).is_dir(), rel)
        for rel in ("index.md", MARKER, "_system/bin/build_dashboard.py"):
            self.assertTrue((kb / rel).is_file(), rel)
        self.assertEqual(r.json()["layout"], "new")

    def test_everything_it_creates_is_inside_the_knowledge_base(self):
        parent = self.tmp()
        (parent / "neighbour.txt").write_text("mine", encoding="utf-8")
        before = tree_hash(parent)
        self.ok(self.run_script("kb_init.py", "--kb", parent / "my-kb", "--today", "2026-12-13"))
        self.assertEqual(tree_hash(parent, skip=("my-kb",)), before)

    def test_only_text_formats_so_any_editor_or_obsidian_can_open_it(self):
        kb = self.new_kb()
        suffixes = {p.suffix for p in kb.rglob("*") if p.is_file()}
        self.assertLessEqual(suffixes, {".md", ".json", ".py", ".html"}, suffixes)
        self.assertFalse((kb / ".obsidian").exists())

    def test_refuses_a_non_empty_folder_unless_told_to_adopt(self):
        folder = self.tmp()
        self.write(folder / "notes.md", "my notes")
        before = tree_hash(folder)
        r = self.run_script("kb_init.py", "--kb", folder, "--today", "2026-12-13")
        self.assertEqual(r.code, 2, repr(r))
        self.assertEqual(tree_hash(folder), before)

    def test_refuses_to_put_the_knowledge_base_inside_the_plugin(self):
        inside = PLUGIN / "_kb_must_not_be_created_here"
        self.addCleanup(shutil.rmtree, str(inside), True)
        r = self.run_script("kb_init.py", "--kb", inside, "--today", "2026-12-13")
        self.assertEqual(r.code, 2, repr(r))
        self.assertFalse(inside.exists())

    def test_dashboard_builder_in_the_kb_runs_without_the_plugin(self):
        # the plugin folder is replaced on update and gone after uninstall; the KB copy must stand alone
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", MASTER_A)
        moved = self.tmp() / "elsewhere"
        shutil.copytree(kb, moved)
        proc = subprocess.run([sys.executable, "-I", str(moved / "_system" / "bin" / "build_dashboard.py"), str(moved), "--today", "2026-12-13"],
                              capture_output=True, text=True, cwd=str(moved), env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("確認最終定價", (moved / "dashboard" / "index.html").read_text(encoding="utf-8"))


class AdoptExistingFolder(SpecTestCase):
    needs = ("kb_init.py",)

    def vault(self):
        v = self.tmp() / "vault"
        self.write(v / ".obsidian" / "app.json", "{}")
        self.write(v / "index.md", "# my own index\n")
        self.write(v / "CLAUDE.md", "my own rules\n")
        self.write(v / "projects" / "client.md", "# client\n- [ ] call back\n")
        self.write(v / "daily" / "2026-12-01.md", "log\n")
        return v

    def test_adopting_leaves_every_existing_file_byte_identical_and_in_place(self):
        v = self.vault()
        before = tree_hash(v)
        r = self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-13"))
        after = tree_hash(v)
        for rel, digest in before.items():
            self.assertEqual(after.get(rel), digest, rel)
        self.assertEqual(r.json()["layout"], "adopted")

    def test_adopting_adds_only_the_system_folder(self):
        v = self.vault()
        before = set(tree_hash(v))
        self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-13"))
        added = set(tree_hash(v)) - before
        self.assertTrue(added, "adopt must add its marker")
        self.assertTrue(all(rel == "_system" or rel.startswith("_system/") for rel in added), sorted(added))
        self.assertTrue((v / MARKER).is_file())
        self.assertTrue((v / "_system" / "index.md").is_file(), "index goes under _system when index.md is taken")

    def test_adopt_reports_what_it_created(self):
        v = self.vault()
        before = set(tree_hash(v))
        created = self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-13")).json()["created"]
        files_added = {rel for rel in set(tree_hash(v)) - before if (v / rel).is_file()}
        self.assertEqual(set(created), files_added)

    def test_running_twice_changes_nothing(self):
        v = self.vault()
        self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-13"))
        once = tree_hash(v)
        self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-14"))
        self.assertEqual(tree_hash(v), once)

    def test_marker_is_valid_json_with_a_schema_number(self):
        v = self.vault()
        self.ok(self.run_script("kb_init.py", "--kb", v, "--adopt", "--today", "2026-12-13"))
        marker = json.loads((v / MARKER).read_text(encoding="utf-8"))
        self.assertEqual(marker["schema"], 1)
        self.assertEqual(marker["layout"], "adopted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
