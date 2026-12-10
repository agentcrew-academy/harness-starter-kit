"""Helpers shared by the end-to-end chains (free and pro). Runs inside the clean container.

Every scenario gets its own home directory and Claude Code configuration, so
scenarios cannot leak into each other. A scenario that made zero checks fails.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path

MARKETPLACE = "agentcrew-harness"
PLUGIN_ID = "ac-stack@" + MARKETPLACE
SKILLS = ("setup", "review", "kb", "dashboard", "card", "lessons")
MARK = "ac-stack:pointer"
NOT_IMPLEMENTED = "NOT IMPLEMENTED"

SYSTEM_CARD = """---
updated: 2026-12-13
next_review: 2027-01-13
---
# 系統卡

## §4 留給自己
- 日期、報價與折扣、預算
"""

MASTER = """---
title: 春季新品上市
status: 進行中
---

# 春季新品上市

## 一句話現況
卡在價格還沒定。

## 待辦
- [ ] 確認最終定價 期限:2026-12-10 誰:我

## 進度日誌
- 2026-12-10：海報初稿收到。
"""


class CheckFailed(Exception):
    pass


class Scenario:
    """One clean home directory plus a counter of the checks made in it."""

    def __init__(self, name, source_repo="/src"):
        self.name = name
        self.checks = 0
        self.root = Path(tempfile.mkdtemp(prefix="e2e-"))
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True)
        # work on a private copy so nothing can write into the mounted source
        self.repo = self.root / "repo"
        shutil.copytree(source_repo, self.repo, ignore=shutil.ignore_patterns(".git", "results", "__pycache__"))
        self.env = dict(os.environ, HOME=str(self.home), CLAUDE_CONFIG_DIR=str(self.home / ".claude"),
                        PYTHONDONTWRITEBYTECODE="1", DISABLE_AUTOUPDATER="1")
        self.kb = self.home / "my-kb"
        self.claude_md = self.home / ".claude" / "CLAUDE.md"

    # ---- checks ----------------------------------------------------------
    def check(self, condition, message):
        self.checks += 1
        if not condition:
            raise CheckFailed(message)

    def equal(self, got, want, message):
        self.check(got == want, "%s\n   got:  %r\n   want: %r" % (message, got, want))

    # ---- commands --------------------------------------------------------
    def sh(self, *cmd, ok=True, stdin=None, cwd=None, env=None):
        full = dict(self.env)
        if env:
            full.update(env)
        proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=full, input=stdin,
                              cwd=str(cwd) if cwd else str(self.home), timeout=600)
        if ok and proc.returncode != 0:
            raise CheckFailed("command failed (%s): %s\n%s" % (proc.returncode, " ".join(map(str, cmd)), (proc.stdout + proc.stderr)[-1500:]))
        return proc

    def claude(self, *args, ok=True):
        return self.sh("claude", *args, ok=ok)

    def plugins(self):
        out = self.claude("plugin", "list", "--json").stdout
        return {p["id"]: p for p in json.loads(out or "[]")}

    def install_free(self):
        self.claude("plugin", "marketplace", "add", self.repo)
        self.claude("plugin", "install", PLUGIN_ID)
        listed = self.plugins()
        self.check(PLUGIN_ID in listed and listed[PLUGIN_ID].get("enabled"), "ac-stack is not installed and enabled after install")
        root = Path(listed[PLUGIN_ID].get("installPath") or listed[PLUGIN_ID].get("readFromFolder") or self.repo / "plugins" / "ac-stack")
        missing = [s for s in SKILLS if not (root / "skills" / s / "SKILL.md").is_file()]
        if missing:
            raise CheckFailed("%s: installed plugin has no skills yet: %s" % (NOT_IMPLEMENTED, ", ".join(missing)))
        self.plugin_root = root
        return root

    def script(self, name, *args, ok=True, stdin=None, cwd=None):
        path = self.plugin_root / "scripts" / name
        if not path.is_file():
            raise CheckFailed("%s: %s is not shipped in the installed plugin" % (NOT_IMPLEMENTED, name))
        return self.sh(sys.executable, path, *args, ok=ok, stdin=stdin, cwd=cwd)

    @property
    def data_dir(self):
        # documented location: <config>/plugins/data/<id with non-alphanumerics replaced by ->
        return self.home / ".claude" / "plugins" / "data" / "ac-stack-agentcrew-harness"

    # ---- the scripted stand-in for the setup conversation -----------------
    def scripted_setup(self, adopt=False, migrate=False):
        """Run the same commands the setup skill runs, with the answers a consenting owner gives."""
        scan = json.loads(self.script("scan_env.py", "--home", self.home).stdout)
        if adopt:
            self.script("kb_init.py", "--kb", self.kb, "--adopt", "--today", "2026-12-13")
        else:
            self.script("kb_init.py", "--kb", self.kb, "--today", "2026-12-13")
        if migrate:
            self.script("migrate_legacy.py", "migrate", "--home", self.home, "--kb", self.kb)
        card = self.kb / "_system" / "taste" / "system-card.md"
        if not card.exists():  # stands in for the interview result
            card.write_text(SYSTEM_CARD, encoding="utf-8")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.script("kb_locate.py", "set", "--data-dir", self.data_dir, "--kb", self.kb)
        self.script("claude_md_pointer.py", "add", "--file", self.claude_md, "--kb", self.kb)
        settings = self.home / ".claude" / "settings.json"
        self.script("kb_access.py", "add", "--settings", settings, "--kb", self.kb)
        dirs = json.loads(settings.read_text(encoding="utf-8"))["permissions"]["additionalDirectories"]
        self.check(str(self.kb.resolve()) in dirs, "setup must let Claude read the knowledge base without asking each time")
        rules = self.plugin_root / "rules" / "default-rules.json"
        page = Path(self.script("make_review.py", "--from-rules", rules, "--kb", self.kb).stdout.strip().splitlines()[-1])
        count = len(json.loads(rules.read_text(encoding="utf-8"))["rules"])
        reply = self.root / "reply.txt"
        reply.write_text("審閱回覆｜預設規則｜%s\n\n（沒有跟建議不同的題目）\n沒有逐題選、照建議：%s\n" % (
            page.stem, " ".join("%02d" % i for i in range(1, count + 1))), encoding="utf-8")
        self.script("apply_rules.py", "--kb", self.kb, "--reply", reply)
        return scan

    def one_review(self):
        items = self.root / "items.json"
        items.write_text(json.dumps({"topic": "e2e", "title": "端到端審閱", "items": [
            {"id": "r01", "title": "交付日寫 12/20", "why": "寫早了做不到會失信，寫晚了客戶嫌慢。", "rec": "採納",
             "because": "日期是你要自己決定的事。", "card": [{"section": "§4 留給自己", "quote": "日期、報價與折扣、預算"}]}]},
            ensure_ascii=False), encoding="utf-8")
        page = Path(self.script("make_review.py", items, "--kb", self.kb).stdout.strip().splitlines()[-1])
        self.check(page.is_file() and self.kb in page.parents, "review page was not written inside the knowledge base")
        return page

    # ---- what must still be true with the plugin off or gone --------------
    def pointer_line(self):
        lines = [l for l in self.claude_md.read_text(encoding="utf-8").splitlines() if MARK in l]
        self.equal(len(lines), 1, "CLAUDE.md must carry exactly one ac-stack pointer line")
        return lines[0]

    def assert_kb_and_pointer_work_without_plugin(self, kb_before, label):
        self.equal(tree_hash(self.kb, skip=("dashboard/index.html",)), kb_before, "%s: the knowledge base changed" % label)
        line = self.pointer_line()
        card = self.kb / "_system" / "taste" / "system-card.md"
        self.check(str(card) in line, "%s: pointer line no longer names the system card" % label)
        self.check(card.read_text(encoding="utf-8").strip() != "", "%s: system card is not readable" % label)
        for path in [self.claude_md, *[p for p in self.kb.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".py")]]:
            text = path.read_text(encoding="utf-8", errors="replace")
            for forbidden in ("plugins/cache", str(self.repo), "CLAUDE_PLUGIN_ROOT"):
                self.check(forbidden not in text, "%s: %s still depends on the plugin folder (%s)" % (label, path, forbidden))
        # the dashboard can still be refreshed with nothing but python and the knowledge base
        self.sh(sys.executable, "-I", self.kb / "_system" / "bin" / "build_dashboard.py", self.kb, "--today", "2026-12-13", cwd=self.kb)
        self.check("確認最終定價" in (self.kb / "dashboard" / "index.html").read_text(encoding="utf-8"),
                   "%s: dashboard could not be rebuilt from the knowledge base alone" % label)


def unzip_release(s, repo):
    """Build the release zip of a repository with its own tool and unpack it where a learner would: ~/Downloads."""
    tool = Path(repo) / "tools" / "build_zip.py"
    if not tool.is_file():
        raise CheckFailed("%s: tools/build_zip.py does not exist yet in %s" % (NOT_IMPLEMENTED, Path(repo).name))
    out = Path(tempfile.mkdtemp(prefix="zip-", dir=str(s.root)))
    built = s.sh(sys.executable, tool, "--repo", repo, "--out", out, ok=False)
    if built.returncode != 0:
        raise CheckFailed("%s: the release zip cannot be built yet: %s" % (NOT_IMPLEMENTED, (built.stdout + built.stderr).strip()[-300:]))
    downloads = s.home / "Downloads"
    downloads.mkdir(exist_ok=True)
    with zipfile.ZipFile(built.stdout.strip().splitlines()[-1]) as z:
        top = z.namelist()[0].split("/")[0]
        z.extractall(downloads)
    return downloads / top


def install_line(folder):
    """The one command line the install note tells the learner to run."""
    lines = [l.strip().strip("`") for l in (folder / "INSTALL.md").read_text(encoding="utf-8").splitlines()]
    found = [l for l in lines if l.startswith("claude ") and "plugin install" in l]
    if not found:
        raise CheckFailed("INSTALL.md in %s gives no install command" % folder.name)
    return found[0]


def tree_hash(root, skip=()):
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in skip):
            continue
        out[rel] = "dir" if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run_scenarios(scenarios):
    """scenarios: list of (name, function taking a Scenario). Prints one line each; returns exit code."""
    failed = 0
    for name, fn, kwargs in scenarios:
        s = Scenario(name, **kwargs)
        try:
            fn(s)
            if s.checks == 0:
                raise CheckFailed("zero checks: a scenario must verify something")
            print("PASS  %s (%d checks)" % (name, s.checks))
        except CheckFailed as e:
            failed += 1
            print("FAIL  %s (after %d checks)\n   %s" % (name, s.checks, e))
        except Exception:
            failed += 1
            print("ERROR %s (after %d checks)\n%s" % (name, s.checks, traceback.format_exc()))
        finally:
            shutil.rmtree(s.root, ignore_errors=True)
    print("E2E RESULT: %s (%d scenarios, %d failed)" % ("FAIL" if failed else "PASS", len(scenarios), failed))
    return 1 if failed else 0
