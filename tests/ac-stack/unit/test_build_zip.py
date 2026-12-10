"""SPEC Z1 (the zip carries the plugin and nothing else): the zip builder packs one folder holding a one-plugin marketplace, the plugin and an install note, leaves out tests, plans, eval cases, caches and secrets, refuses to pack an unreleased skeleton, and builds the same bytes every time."""
import hashlib
import json
import re
import unittest
import zipfile
from pathlib import Path
from _support import SpecTestCase, REPO, NOT_IMPLEMENTED, tree_hash

TOOL = REPO / "tools" / "build_zip.py"
PLUGIN_NAME = "ac-stack"
MARKET = "agentcrew-harness"
TOP = PLUGIN_NAME
INSTALL_LINE = r"claude plugin marketplace add ./ac-stack && claude plugin install ac-stack@agentcrew-harness"
MARKETPLACE = {"name": "agentcrew-harness", "owner": {"name": "o"}, "plugins": [
    {"name": "claim-guard", "source": "./hooks/claim-guard", "description": "d", "strict": False},
    {"name": "ac-stack", "source": "./plugins/ac-stack", "description": "d"},
    {"name": "another-plugin", "source": "./plugins/another-plugin", "description": "d"}]}
SHIPPED = {
    ".claude-plugin/marketplace.json", "INSTALL.md",
    "plugins/%s/.claude-plugin/plugin.json" % PLUGIN_NAME,
    "plugins/%s/skills/setup/SKILL.md" % PLUGIN_NAME,
    "plugins/%s/scripts/tool.py" % PLUGIN_NAME,
    "plugins/%s/rules/rules.json" % PLUGIN_NAME,
    "plugins/%s/assets/page.html" % PLUGIN_NAME,
}
NOT_SHIPPED = (
    "plugins/%s/evals/trigger-setup/prompt.md" % PLUGIN_NAME, "plugins/%s/evals/results/r.json" % PLUGIN_NAME,
    "plugins/%s/scripts/__pycache__/tool.cpython-313.pyc" % PLUGIN_NAME, "plugins/%s/.DS_Store" % PLUGIN_NAME,
    "plugins/%s/.env" % PLUGIN_NAME, "plugins/%s/_deps/other/SKILL.md" % PLUGIN_NAME,
    "tests/suite/unit/test_x.py", "docs/plans/spec.md", "docs/plans/default-rules-candidates.json",
    "hooks/claim-guard/run.sh", "plugins/another-plugin/.claude-plugin/plugin.json", ".git/config", ".env", "README.md",
)


class BuildZip(SpecTestCase):
    def setUp(self):
        if not TOOL.is_file():
            self.fail("%s: %s does not exist yet" % (NOT_IMPLEMENTED, TOOL.relative_to(REPO)))

    def repo(self, version="1.2.3"):
        """A hand-made repository: what should ship, plus everything that must stay behind."""
        r = self.tmp() / "repo"
        self.write(r / ".claude-plugin" / "marketplace.json", json.dumps(MARKETPLACE, ensure_ascii=False, indent=2))
        self.write(r / "plugins" / PLUGIN_NAME / ".claude-plugin" / "plugin.json",
                   json.dumps({"name": PLUGIN_NAME, "version": version, "description": "d", "author": {"name": "a"}}))
        for rel in SHIPPED - {".claude-plugin/marketplace.json", "INSTALL.md", "plugins/%s/.claude-plugin/plugin.json" % PLUGIN_NAME}:
            self.write(r / rel, "shipped: " + rel)
        for rel in NOT_SHIPPED:
            self.write(r / rel, "SECRET-OR-JUNK: " + rel)
        self.write(r / "LICENSE", "license text")
        return r

    def build(self, repo, out=None):
        out = out or self.tmp()
        return self.run_script("build_zip.py", "--repo", repo, "--out", out, path=TOOL), out

    def names(self, result):
        path = Path(self.ok(result).out.strip().splitlines()[-1])
        with zipfile.ZipFile(path) as z:
            return path, [n for n in z.namelist() if not n.endswith("/")]

    def test_packs_exactly_the_plugin_a_marketplace_and_an_install_note(self):
        path, names = self.names(self.build(self.repo())[0])
        self.assertTrue(all(n.startswith(TOP + "/") for n in names), names)
        inner = {n[len(TOP) + 1:] for n in names} - {"LICENSE"}
        self.assertEqual(inner, SHIPPED)

    def test_nothing_from_tests_plans_evals_caches_or_secret_files_gets_in(self):
        path, names = self.names(self.build(self.repo())[0])
        with zipfile.ZipFile(path) as z:
            blob = b"".join(z.read(n) for n in names)
        self.assertNotIn(b"SECRET-OR-JUNK", blob)
        for n in names:
            self.assertNotRegex(n, r"(^|/)(tests|docs|evals|__pycache__|\.git|_deps)(/|$)|\.env|\.DS_Store|\.pyc$")

    def test_the_marketplace_inside_lists_only_this_plugin_under_the_same_marketplace_name(self):
        path, _ = self.names(self.build(self.repo())[0])
        with zipfile.ZipFile(path) as z:
            market = json.loads(z.read(TOP + "/.claude-plugin/marketplace.json"))
        self.assertEqual(market["name"], MARKET)
        self.assertEqual([(p["name"], p["source"]) for p in market["plugins"]], [(PLUGIN_NAME, "./plugins/" + PLUGIN_NAME)])
        self.assertEqual(market.get("allowCrossMarketplaceDependenciesOn"), MARKETPLACE.get("allowCrossMarketplaceDependenciesOn"))

    def test_the_file_name_carries_the_plugin_version(self):
        path, _ = self.names(self.build(self.repo("2.0.1"))[0])
        self.assertEqual(path.name, "%s-2.0.1.zip" % PLUGIN_NAME)

    def test_the_install_note_gives_the_one_line_command_and_how_to_update_and_remove(self):
        path, _ = self.names(self.build(self.repo())[0])
        with zipfile.ZipFile(path) as z:
            note = z.read(TOP + "/INSTALL.md").decode("utf-8")
        lines = [l.strip().strip("`") for l in note.splitlines()]
        self.assertIn(INSTALL_LINE, lines)
        self.assertRegex(note, r"claude plugin marketplace update %s" % MARKET)
        self.assertRegex(note, r"claude plugin update %s@%s" % (PLUGIN_NAME, MARKET))
        self.assertRegex(note, r"claude plugin uninstall %s@%s" % (PLUGIN_NAME, MARKET))
        self.assertRegex(note, r"不要(刪|移)")  # the unzipped folder is where updates are read from
        self.assertIn("1.2.3", note)

    def test_an_unreleased_skeleton_is_refused(self):
        result, out = self.build(self.repo("0.0.0"))
        self.assertEqual(result.code, 2, repr(result))
        self.assertEqual(list(out.iterdir()), [])

    def test_building_twice_gives_the_same_bytes(self):
        repo = self.repo()
        a, _ = self.names(self.build(repo)[0])
        b, _ = self.names(self.build(repo)[0])
        self.assertEqual(hashlib.sha256(a.read_bytes()).hexdigest(), hashlib.sha256(b.read_bytes()).hexdigest())

    def test_building_changes_nothing_in_the_repository(self):
        repo = self.repo()
        before = tree_hash(repo)
        self.ok(self.build(repo)[0])
        self.assertEqual(tree_hash(repo), before)

    def test_every_packed_file_is_byte_identical_to_its_source(self):
        repo = self.repo()
        path, names = self.names(self.build(repo)[0])
        with zipfile.ZipFile(path) as z:
            for n in names:
                rel = n[len(TOP) + 1:]
                if rel.startswith("plugins/"):
                    self.assertEqual(z.read(n), (repo / rel).read_bytes(), rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
