"""SPEC V1/V2 (restore points): every change ac-stack makes can be undone. With git the snapshot is a hidden ref and the owner's branch and staging area stay untouched; without git it is a zip next to the knowledge base. Rotation keeps the newest N, pinned ones stay, a restore first snapshots the present and never deletes files."""
import json
import shutil
import subprocess
import unittest
from _support import SpecTestCase, MASTER_A


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True).stdout.strip()


class ZipSnapshots(SpecTestCase):
    needs = ("snapshot.py", "kb_init.py")

    def take(self, kb, *extra):
        return self.ok(self.run_script("snapshot.py", "take", "--kb", kb, *extra)).json()

    def test_zip_lands_next_to_the_knowledge_base_not_inside(self):
        kb = self.new_kb()
        self.write(kb / "projects/a.md", MASTER_A)
        out = self.take(kb, "--label", "整併前")
        self.assertEqual(out["kind"], "zip")
        self.assertTrue(out["where"].startswith(str(kb.parent / "my-kb-ac-stack-backups")), out)
        self.assertFalse(any(p.suffix == ".zip" for p in kb.rglob("*")))

    def test_restore_brings_files_back_and_keeps_newer_ones(self):
        kb = self.new_kb()
        master = self.write(kb / "projects/a.md", MASTER_A)
        sid = self.take(kb)["id"]
        master.write_text("broken", encoding="utf-8")
        self.write(kb / "projects/new.md", "made later")
        dry = self.ok(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", sid)).json()
        self.assertTrue(dry["dry_run"])
        self.assertEqual(master.read_text(encoding="utf-8"), "broken", "a dry run writes nothing")
        done = self.ok(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", sid, "--yes")).json()
        self.assertEqual(master.read_text(encoding="utf-8"), MASTER_A)
        self.assertTrue((kb / "projects/new.md").is_file(), "restore never deletes")
        self.assertIn("projects/new.md", done["extra"])
        self.assertTrue(done["undo"], "the restore itself leaves a snapshot to go back to")

    def test_rotation_keeps_the_newest_and_never_drops_pinned(self):
        kb = self.new_kb()
        pinned = self.take(kb, "--pin", "--label", "整併前")["id"]
        for _ in range(4):
            self.take(kb, "--keep", "2")
        rows = self.ok(self.run_script("snapshot.py", "list", "--kb", kb)).json()["snapshots"]
        ids = [r["id"] for r in rows]
        self.assertIn(pinned, ids)
        self.assertEqual(len([r for r in rows if not r["pinned"]]), 2)
        zips = list((kb.parent / "my-kb-ac-stack-backups").glob("*.zip"))
        self.assertEqual(len(zips), 3)

    def test_restore_never_follows_a_link_out_of_the_knowledge_base(self):
        kb = self.new_kb()
        self.write(kb / "notes/a.md", "mine")
        sid = self.take(kb)["id"]
        outside = self.tmp()
        victim = self.write(outside / "a.md", "not his knowledge base")
        shutil.rmtree(kb / "notes")
        (kb / "notes").symlink_to(outside, target_is_directory=True)
        done = self.ok(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", sid, "--yes")).json()
        self.assertEqual(victim.read_text(encoding="utf-8"), "not his knowledge base")
        self.assertIn("notes/a.md", done.get("refused", []))

    def test_unknown_id_and_non_knowledge_base_are_refused(self):
        kb = self.new_kb()
        self.assertEqual(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", "20990101-000000").code, 2)
        self.assertEqual(self.run_script("snapshot.py", "take", "--kb", self.tmp()).code, 2)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class GitSnapshots(SpecTestCase):
    needs = ("snapshot.py", "kb_init.py")

    def repo_kb(self):
        kb = self.new_kb()
        git(kb, "init", "-q")
        git(kb, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git(kb, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")
        return kb

    def test_git_snapshot_leaves_branch_and_staging_untouched(self):
        kb = self.repo_kb()
        master = self.write(kb / "projects/a.md", MASTER_A)  # uncommitted, unstaged work
        head, status = git(kb, "rev-parse", "HEAD"), git(kb, "status", "--porcelain")
        out = self.ok(self.run_script("snapshot.py", "take", "--kb", kb, "--label", "夜間")).json()
        self.assertEqual(out["kind"], "git")
        self.assertEqual(git(kb, "rev-parse", "HEAD"), head)
        self.assertEqual(git(kb, "status", "--porcelain"), status)
        self.assertFalse((kb.parent / "my-kb-ac-stack-backups").exists())
        master.write_text("broken", encoding="utf-8")
        self.ok(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", out["id"], "--yes"))
        self.assertEqual(master.read_text(encoding="utf-8"), MASTER_A, "uncommitted work comes back too")
        self.assertEqual(git(kb, "rev-parse", "HEAD"), head)
        later = self.write(kb / "projects/later.md", "written and committed after the snapshot")
        git(kb, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git(kb, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "later")
        self.ok(self.run_script("snapshot.py", "restore", "--kb", kb, "--id", out["id"], "--yes"))
        self.assertTrue(later.is_file(), "restore never deletes, with git either")
        listed = self.ok(self.run_script("snapshot.py", "list", "--kb", kb)).json()
        self.assertEqual(listed["kind"], "git")
        self.assertGreaterEqual(len(listed["snapshots"]), 2)


if __name__ == "__main__":
    unittest.main()
