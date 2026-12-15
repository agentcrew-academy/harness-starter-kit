"""SPEC C1 (scan before touching anything): setup first lists the owner's existing CLAUDE.md, skills, hooks, Obsidian vaults and the 11/28 workshop skill, read-only, and only in the places it was pointed at."""
import json
import unittest
from _support import SpecTestCase, tree_hash

OLD_BLOCK = """# my rules

## 我的品味系統
- 每次對話開始先讀 ~/.claude/skills/taste-system/my-taste/system-card.md 認識我。
"""


class ScanEnvironment(SpecTestCase):
    needs = ("scan_env.py",)

    def home(self):
        h = self.tmp()
        self.write(h / ".claude" / "CLAUDE.md", OLD_BLOCK)
        self.write(h / ".claude" / "settings.json", json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Write|Edit", "hooks": [{"type": "command", "command": "~/.claude/hooks/mine.sh"}]}]}}))
        self.write(h / ".claude" / "skills" / "my-skill" / "SKILL.md", "---\nname: my-skill\ndescription: x\n---\n")
        self.write(h / ".claude" / "skills" / "taste-system" / "SKILL.md", "---\nname: taste-system\ndescription: x\n---\n")
        self.write(h / ".claude" / "skills" / "taste-system" / "my-taste" / "system-card.md", "card")
        self.write(h / ".claude" / "skills" / "taste-system" / "my-taste" / "precedents.md", "p")
        self.write(h / "Documents" / "private-vault" / ".obsidian" / "app.json", "{}")
        self.write(h / "notes" / ".obsidian" / "app.json", "{}")
        return h

    def scan(self, h, *extra):
        return self.ok(self.run_script("scan_env.py", "--home", h, *extra)).json()

    def test_lists_existing_claude_md_skills_and_hooks(self):
        h = self.home()
        got = self.scan(h)
        self.assertEqual([c["path"] for c in got["claude_md"]], [str(h / ".claude" / "CLAUDE.md")])
        self.assertIn("my-skill", [s["name"] for s in got["skills"]])
        hooks = got["hooks"]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0]["event"], "PreToolUse")
        self.assertIn("mine.sh", hooks[0]["command"])

    def test_detects_the_1128_workshop_skill_and_its_data(self):
        got = self.scan(self.home())
        legacy = got["legacy_taste_system"]
        self.assertTrue(legacy["found"])
        self.assertIn("system-card.md", legacy["files"])
        self.assertIn("legacy-taste-system", [c["kind"] for c in got["conflicts"]])

    def test_flags_the_old_claude_md_block_that_points_into_the_skill_folder(self):
        got = self.scan(self.home())
        self.assertIn("claude-md-legacy-block", [c["kind"] for c in got["conflicts"]])

    def test_clean_home_has_no_conflicts(self):
        h = self.tmp()
        got = self.scan(h)
        self.assertEqual(got["conflicts"], [])
        self.assertFalse(got["legacy_taste_system"]["found"])
        self.assertEqual(got["claude_md"], [])

    def test_only_reports_vaults_it_was_pointed_at(self):
        h = self.home()
        got = self.scan(h, "--vault", h / "notes")
        self.assertEqual(got["obsidian_vaults"], [str(h / "notes")])
        self.assertNotIn("private-vault", json.dumps(got, ensure_ascii=False))

    def test_a_folder_without_obsidian_settings_is_not_called_a_vault(self):
        h = self.home()
        plain = self.tmp()
        got = self.scan(h, "--vault", plain)
        self.assertEqual(got["obsidian_vaults"], [])

    def test_reports_an_existing_pointer_line(self):
        h = self.home()
        self.write(h / ".claude" / "CLAUDE.md", "x\n討論方向性決策前先讀系統卡：/kb/_system/taste/system-card.md <!-- ac-stack:pointer -->\n")
        got = self.scan(h)
        self.assertTrue(got["claude_md"][0]["has_pointer"])

    def test_scan_is_read_only(self):
        h = self.home()
        before = tree_hash(h)
        self.scan(h, "--vault", h / "notes")
        self.assertEqual(tree_hash(h), before)

    def test_broken_settings_file_is_reported_not_fatal(self):
        h = self.home()
        self.write(h / ".claude" / "settings.json", "{not json")
        got = self.scan(h)
        self.assertEqual(got["hooks"], [])
        self.assertIn("unreadable-settings", [c["kind"] for c in got["conflicts"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)


class ScanWhatCanBeLookedUp(SpecTestCase):
    """SPEC C1: what setup can look up it does not ask: Obsidian's own vault list, Claude's memory notes, how much log there is."""
    needs = ("scan_env.py",)

    def test_vaults_obsidian_already_knows_are_listed_without_asking(self):
        h = self.tmp()
        vault = h / "Documents" / "brain"
        self.write(vault / ".obsidian" / "app.json", "{}")
        self.write(h / "Library" / "Application Support" / "obsidian" / "obsidian.json",
                   json.dumps({"vaults": {"a1": {"path": str(vault), "ts": 1}, "gone": {"path": str(h / "nope")}}}))
        got = self.ok(self.run_script("scan_env.py", "--home", h)).json()
        self.assertEqual(got["obsidian_vaults"], [str(vault.resolve())])

    def test_counts_memory_notes_and_logs_without_reading_them(self):
        h = self.tmp()
        proj = h / ".claude" / "projects" / "-Users-me-work"
        self.write(proj / "memory" / "MEMORY.md", "- [a](a.md)")
        self.write(proj / "memory" / "a.md", "secret note")
        self.write(proj / "s1.jsonl", '{"type":"user","message":"secret"}\n')
        out = self.ok(self.run_script("scan_env.py", "--home", h))
        got = out.json()
        self.assertEqual(got["memory"], [{"project": "-Users-me-work", "path": str((proj / "memory").resolve()), "files": 2}])
        self.assertEqual(got["logs"]["files"], 1)
        self.assertNotIn("secret", out.out)
