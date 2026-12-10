"""SPEC Z2 (installing from a zip needs no GitHub account and never leaves two copies): the unzipped folder is a valid marketplace, the one line in its install note installs the plugin, a newer zip unpacked over it updates the plugin, and moving between the zip and the repository as the source keeps exactly one copy.

Runs the real `claude plugin` commands against a throwaway configuration
folder. No sign-in and no network needed. The repository checkout stands in
for the git source: both are marketplaces with the same name.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from _support import SpecTestCase, REPO, NOT_IMPLEMENTED

TOOL = REPO / "tools" / "build_zip.py"
FREE = "ac-stack@agentcrew-harness"
IGNORE = shutil.ignore_patterns(".git", "results", "__pycache__", "node_modules")


class ZipInstall(SpecTestCase):
    def setUp(self):
        if not TOOL.is_file():
            self.fail("%s: %s does not exist yet" % (NOT_IMPLEMENTED, TOOL.relative_to(REPO)))
        if not shutil.which("claude"):
            raise RuntimeError("environment: the claude CLI is not on PATH")
        self.root = Path(tempfile.mkdtemp(prefix="acstack-zip-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.root), True)
        (self.root / "home").mkdir()
        self.downloads = self.root / "downloads"
        self.downloads.mkdir()
        self.env = dict(os.environ, HOME=str(self.root / "home"), CLAUDE_CONFIG_DIR=str(self.root / "cfg"), DISABLE_AUTOUPDATER="1")

    def source(self, version=None):
        """A copy of this repository, optionally pretending to be a later release."""
        copy = Path(tempfile.mkdtemp(prefix="src-", dir=str(self.root))) / "repo"
        shutil.copytree(REPO, copy, ignore=IGNORE)
        if version:
            manifest = copy / "plugins" / "ac-stack" / ".claude-plugin" / "plugin.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["version"] = version
            manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return copy

    def unzip(self, source):
        out = Path(tempfile.mkdtemp(prefix="out-", dir=str(self.root)))
        proc = subprocess.run([sys.executable, str(source / "tools" / "build_zip.py"), "--repo", str(source), "--out", str(out)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with zipfile.ZipFile(proc.stdout.strip().splitlines()[-1]) as z:
            z.extractall(self.downloads)
        return self.downloads / "ac-stack"

    def where(self, folder):
        """A marketplace folder for an install line. Quoted for bash; bare on Windows, where cmd.exe
        hands the quotes to the npm claude.cmd shim and the CLI then reads them as part of the path."""
        if sys.platform == "win32":
            assert " " not in str(folder), folder
            return str(folder)
        return '"%s"' % folder

    def sh(self, line):
        """Run a line from the install note the way the owner would: in the folder they unzipped into."""
        # Windows: cmd.exe, where && chains like the PowerShell 7 the owner pastes into; elsewhere: bash.
        shell = ["cmd", "/c", line] if sys.platform == "win32" else ["bash", "-c", line]
        proc = subprocess.run(shell, capture_output=True, text=True, encoding="utf-8", errors="replace", env=self.env, cwd=str(self.downloads), timeout=300)
        self.assertEqual(proc.returncode, 0, "%s\n%s" % (line, (proc.stdout + proc.stderr)[-1500:]))
        return proc.stdout

    def note_line(self, folder, needle):
        lines = [l.strip().strip("`") for l in (folder / "INSTALL.md").read_text(encoding="utf-8").splitlines()]
        found = [l for l in lines if l.startswith("claude ") and needle in l]
        self.assertTrue(found, "INSTALL.md has no command line containing %r" % needle)
        return found[0]

    def installed(self):
        listed = json.loads(self.sh("claude plugin list --json") or "[]")
        return {p["id"]: p for p in listed if p["id"].split("@")[0] == "ac-stack"}

    def marketplaces(self):
        return [m for m in json.loads(self.sh("claude plugin marketplace list --json") or "[]") if m["name"] == "agentcrew-harness"]

    def test_the_unzipped_folder_is_a_valid_marketplace(self):
        folder = self.unzip(self.source())
        proc = subprocess.run([shutil.which("claude") or "claude", "plugin", "validate", str(folder)], capture_output=True, text=True, encoding="utf-8", errors="replace", env=self.env, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_the_one_line_in_the_install_note_installs_the_plugin(self):
        folder = self.unzip(self.source())
        self.sh(self.note_line(folder, "plugin install"))
        got = self.installed()
        self.assertEqual(list(got), [FREE])
        self.assertTrue(got[FREE].get("enabled"))
        self.assertEqual([(m["source"], m["path"]) for m in self.marketplaces()], [("directory", str(folder))])

    def test_a_newer_zip_unpacked_over_the_old_folder_updates_the_plugin(self):
        folder = self.unzip(self.source())
        self.sh(self.note_line(folder, "plugin install"))
        old = self.installed()[FREE]["version"]
        self.unzip(self.source(version="9.9.9"))
        self.sh(self.note_line(folder, "marketplace update"))
        self.sh(self.note_line(folder, "plugin update"))
        got = self.installed()
        self.assertEqual(list(got), [FREE])
        self.assertEqual(got[FREE]["version"], "9.9.9", "was %s" % old)

    def test_moving_from_the_zip_to_the_repository_and_back_keeps_one_copy(self):
        folder = self.unzip(self.source())
        self.sh(self.note_line(folder, "plugin install"))
        checkout = self.source()
        self.sh("claude plugin marketplace add %s" % self.where(checkout))
        self.assertEqual(list(self.installed()), [FREE])
        self.assertEqual([m["path"] for m in self.marketplaces()], [str(checkout)])
        self.sh("claude plugin marketplace add %s" % self.where(folder))
        self.assertEqual(list(self.installed()), [FREE])
        self.assertEqual([m["path"] for m in self.marketplaces()], [str(folder)])

    def test_the_plugin_data_area_survives_changing_the_source(self):
        # the remembered knowledge-base location must not be lost when the owner switches from zip to git
        folder = self.unzip(self.source())
        self.sh(self.note_line(folder, "plugin install"))
        data = self.root / "cfg" / "plugins" / "data" / "ac-stack-agentcrew-harness"
        data.mkdir(parents=True, exist_ok=True)
        (data / "kb-location").write_text("/somewhere/my-kb\n", encoding="utf-8")
        self.sh("claude plugin marketplace add %s" % self.where(self.source()))
        self.assertEqual((data / "kb-location").read_text(encoding="utf-8"), "/somewhere/my-kb\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
