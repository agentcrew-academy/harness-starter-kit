"""SPEC A1 (the plugin is a valid, portable, link-free package): `claude plugin validate --strict` accepts the plugin, the six commands exist as skills, nothing in a skill points at a file that is not shipped, and the free plugin installs no hooks."""
import json
import re
import shutil
import subprocess
import unittest
from _support import SpecTestCase, PLUGIN, REPO, NOT_IMPLEMENTED

SKILLS = ("setup", "review", "kb", "dashboard", "card", "lessons")


def validate(path, *flags):
    claude = shutil.which("claude")
    if not claude:
        raise RuntimeError("environment: the claude CLI is not on PATH")
    proc = subprocess.run([claude, "plugin", "validate", str(path), "--json", *flags], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    return proc.returncode, json.loads(proc.stdout)


class PluginPackage(SpecTestCase):
    def require_skills(self):
        missing = [s for s in SKILLS if not (PLUGIN / "skills" / s / "SKILL.md").is_file()]
        if missing:
            self.fail("%s: skills not written yet: %s" % (NOT_IMPLEMENTED, ", ".join(missing)))

    def test_strict_validation_passes(self):
        self.require_skills()
        code, report = validate(PLUGIN, "--strict")
        self.assertEqual(code, 0, json.dumps(report.get("manifest"), ensure_ascii=False)[:1500])
        self.assertTrue(report["success"])

    def test_the_six_commands_are_provided_as_skills(self):
        self.require_skills()
        _, report = validate(PLUGIN)
        provided = json.dumps(report["provides"]["skills"], ensure_ascii=False)
        for name in SKILLS:
            self.assertRegex(provided, r'"(ac-stack:)?%s"' % name)

    def test_free_plugin_ships_no_hooks_servers_or_executables(self):
        # switching the free plugin off must be one step with nothing left running
        self.require_skills()
        _, report = validate(PLUGIN)
        for kind in ("hooks", "mcpServers", "monitors", "bin"):
            self.assertEqual(report["provides"][kind], [], kind)

    def test_skill_folders_follow_the_portable_layout(self):
        self.require_skills()
        for name in SKILLS:
            text = (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            front = re.match(r"---\n(.*?)\n---\n", text, flags=re.S)
            self.assertIsNotNone(front, name)
            self.assertRegex(front.group(1), r"(?m)^name:\s*%s\s*$" % name)
            desc = re.search(r"(?m)^description:\s*(.+)$", front.group(1))
            self.assertIsNotNone(desc, name)
            self.assertLessEqual(len(desc.group(1)), 1024, name)

    def test_nothing_a_skill_points_at_is_missing(self):
        self.require_skills()
        refs = 0
        for md in sorted((PLUGIN / "skills").rglob("*.md")):
            text = md.read_text(encoding="utf-8")
            for rel in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", text):
                refs += 1
                self.assertTrue((PLUGIN / rel).exists(), "%s points at missing %s" % (md.relative_to(REPO), rel))
            for rel in re.findall(r"\]\((?!https?://|#|mailto:)([^)\s]+)\)", text):
                refs += 1
                self.assertTrue((md.parent / rel.split("#")[0]).exists(), "%s links to missing %s" % (md.relative_to(REPO), rel))
            self.assertNotRegex(text, r"~/\.claude/skills/|\.claude/plugins/cache", "%s hard-codes an install path" % md.name)
        self.assertGreater(refs, 0, "skills are expected to call the shipped scripts")

    def test_marketplace_lists_the_plugin_at_a_released_version(self):
        self.require_skills()
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        entry = [p for p in market["plugins"] if p["name"] == "ac-stack"]
        self.assertEqual(len(entry), 1)
        self.assertEqual(entry[0]["source"], "./plugins/ac-stack")
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertRegex(manifest["version"], r"^(?!0\.0\.0$)\d+\.\d+\.\d+$")
        code, report = validate(REPO)
        self.assertEqual(code, 0, json.dumps(report, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    unittest.main(verbosity=2)
