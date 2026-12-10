#!/usr/bin/env python3
"""SPEC E2 (clean-machine chain): on a machine with nothing installed, the full life of the free plugin (install, setup, one review, disable, enable, uninstall) leaves the knowledge base and the CLAUDE.md pointer working; the same holds for an 11/28 workshop student and for someone who already has a CLAUDE.md and hooks.

Run through tests/ac-stack/e2e/run.sh (inside the container). The setup
conversation is replaced by the exact commands the setup skill runs; with
ACSTACK_E2E_LIVE=1 the real conversation is driven too.
"""
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import MARK, MASTER, NOT_IMPLEMENTED, PLUGIN_ID, SKILLS, CheckFailed, install_line, run_scenarios, tree_hash, unzip_release  # noqa: E402

OWN_CLAUDE_MD = "# 我的規則\n\n- 文件寫繁體中文\n- commit 前先跑測試\n"
OWN_SETTINGS = {
    "permissions": {"allow": ["Bash(git status)"]},
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "~/.claude/hooks/mine.sh"}]}]},
}
OLD_BLOCK = "\n## 我的品味系統\n- 每次對話開始先讀 ~/.claude/skills/taste-system/my-taste/system-card.md 認識我。\n"


def one_lesson(s):
    """The lessons skill's commands: a correction is recorded, seen again on another day, then becomes a rule."""
    work = s.kb / "_system" / "taste" / "_work"
    work.mkdir(parents=True, exist_ok=True)
    (work / "lesson.json").write_text(json.dumps({
        "title": "課程文案沒寫上課方式", "wrong": "線上課寫成做完帶回家",
        "correction": "我們是線上課", "avoid": "寫課程文案前先確認上課方式"}, ensure_ascii=False), encoding="utf-8")
    first = json.loads(s.script("lessons.py", "add", "--kb", s.kb, "--json", work / "lesson.json", "--today", "2026-12-10").stdout)
    s.equal(first["id"], "L-0001", "the first lesson gets the first number")
    s.check(not first["due"], "one mistake on one day is not yet a rule question")
    again = json.loads(s.script("lessons.py", "seen", "--kb", s.kb, "--id", "L-0001", "--today", "2026-12-12").stdout)
    s.check(again["due"], "the same mistake on a second day must ask whether to make it a rule")
    s.script("lessons.py", "decide", "--kb", s.kb, "--id", "L-0001", "--accept")
    s.check("寫課程文案前先確認上課方式（錯題本 L-0001）" in (s.kb / "_system" / "rules.md").read_text(encoding="utf-8"),
            "an accepted lesson must land in the owner's rules")
    s.check("L-0001" in (s.kb / "_system" / "taste" / "lessons.md").read_text(encoding="utf-8"), "the lessons book is plain markdown in the knowledge base")


def lifecycle(s):
    """install -> setup -> one review -> one lesson -> disable -> enable -> uninstall -> reinstall."""
    s.install_free()
    scan = s.scripted_setup()
    s.equal(scan["conflicts"], [], "a clean machine has nothing to resolve")
    s.one_review()
    one_lesson(s)
    (s.kb / "projects" / "launch.md").write_text(MASTER, encoding="utf-8")
    s.script("build_dashboard.py", s.kb, "--today", "2026-12-13")
    s.equal(s.script("kb_locate.py", "get", "--data-dir", s.data_dir, "--cwd", s.home).stdout.strip(), str(s.kb),
            "setup must leave the plugin knowing where the knowledge base is")
    s.check((s.kb / "_system" / "rules.md").is_file(), "the default-rules review must leave the owner's starting rules in the knowledge base")
    kb_before = tree_hash(s.kb, skip=("dashboard/index.html",))
    claude_md_before = s.claude_md.read_bytes()

    # switch off
    s.claude("plugin", "disable", PLUGIN_ID)
    s.check(not s.plugins()[PLUGIN_ID].get("enabled"), "plugin still enabled after disable")
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "disabled")

    # switch back on: nothing to set up again
    s.claude("plugin", "enable", PLUGIN_ID)
    s.check(s.plugins()[PLUGIN_ID].get("enabled"), "plugin not enabled after enable")
    s.equal(s.script("kb_locate.py", "get", "--data-dir", s.data_dir, "--cwd", s.home).stdout.strip(), str(s.kb),
            "re-enabling must find the same knowledge base without a second setup")

    # remove
    s.claude("plugin", "uninstall", PLUGIN_ID)
    s.check(PLUGIN_ID not in s.plugins(), "plugin still listed after uninstall")
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "uninstalled")
    s.equal(s.claude_md.read_bytes(), claude_md_before, "uninstall must not touch CLAUDE.md")

    # come back later: the knowledge base is recognised, not rebuilt
    s.install_free()
    s.equal(s.script("kb_locate.py", "get", "--data-dir", s.data_dir, "--cwd", s.kb).stdout.strip(), str(s.kb),
            "after a reinstall, standing in the knowledge base is enough to find it")
    s.equal(tree_hash(s.kb, skip=("dashboard/index.html",)), kb_before, "reinstall must not rewrite the knowledge base")


def legacy_student(s):
    """11/28 workshop student: data lives in ~/.claude/skills/taste-system/my-taste/."""
    old = s.home / ".claude" / "skills" / "taste-system"
    (old / "my-taste" / "reviews").mkdir(parents=True)
    (old / "SKILL.md").write_text("---\nname: taste-system\ndescription: old\n---\n", encoding="utf-8")
    (old / "my-taste" / "system-card.md").write_text("---\nupdated: 2026-11-28\nnext_review: 2026-12-28\n---\n# 我的系統卡\n\n## §4 留給自己\n- 日期、報價與折扣、預算\n", encoding="utf-8")
    (old / "my-taste" / "precedents.md").write_text("---\nmode: 先附票擬\n---\n# 判例簿\n\n### P-0001｜2026-11-28｜報價不打折\n- 以後怎麼判：報價一律不打折。\n", encoding="utf-8")
    (old / "my-taste" / "reviews" / "2026-11-28-a.html").write_text("<html></html>", encoding="utf-8")
    s.claude_md.write_text(OWN_CLAUDE_MD + OLD_BLOCK, encoding="utf-8")
    old_before = tree_hash(old)

    s.install_free()
    scan = s.scripted_setup(migrate=True)
    kinds = [c["kind"] for c in scan["conflicts"]]
    s.check("legacy-taste-system" in kinds, "setup scan must notice the 11/28 skill")
    s.check("claude-md-legacy-block" in kinds, "setup scan must notice the old CLAUDE.md block that points into the skill folder")
    for rel in ("system-card.md", "precedents.md", "reviews/2026-11-28-a.html"):
        s.equal((s.kb / "_system" / "taste" / rel).read_bytes(), (old / "my-taste" / rel).read_bytes(), "migrated %s differs from the original" % rel)
    s.equal(tree_hash(old), old_before, "the old skill is the owner's to remove; migration must leave it untouched")
    text = s.claude_md.read_text(encoding="utf-8")
    s.check(text.startswith(OWN_CLAUDE_MD + OLD_BLOCK), "the owner's CLAUDE.md, including the old block, is theirs to edit")
    s.one_review()
    (s.kb / "projects" / "launch.md").write_text(MASTER, encoding="utf-8")
    kb_before = tree_hash(s.kb, skip=("dashboard/index.html",))
    s.claude("plugin", "uninstall", PLUGIN_ID)
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "legacy student, uninstalled")
    s.check("我的系統卡" in (s.kb / "_system" / "taste" / "system-card.md").read_text(encoding="utf-8"),
            "the migrated card, not a fresh one, is what the pointer leads to")


def existing_harness(s):
    """Someone who already has a CLAUDE.md, hooks, a skill and an Obsidian vault they want to keep using."""
    s.claude_md.write_text(OWN_CLAUDE_MD, encoding="utf-8")
    settings = s.home / ".claude" / "settings.json"
    settings.write_text(json.dumps(OWN_SETTINGS, indent=2), encoding="utf-8")
    hook = s.home / ".claude" / "hooks" / "mine.sh"
    hook.parent.mkdir(parents=True)
    hook.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    skill = s.home / ".claude" / "skills" / "my-skill" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: my-skill\ndescription: mine\n---\nbody\n", encoding="utf-8")
    # they choose "use my existing folder": an Obsidian vault with their own index and notes
    for rel, body in ((".obsidian/app.json", "{}"), ("index.md", "# my index\n"), ("daily/2026-12-01.md", "note\n"),
                      ("CLAUDE.md", "vault rules\n")):
        p = s.kb / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    vault_before = tree_hash(s.kb)
    keep = {p: p.read_bytes() for p in (hook, skill)}

    s.install_free()
    scan = s.scripted_setup(adopt=True)
    s.check(any("mine.sh" in h["command"] for h in scan["hooks"]), "setup scan must list the owner's existing hook")
    s.check("my-skill" in [k["name"] for k in scan["skills"]], "setup scan must list the owner's existing skill")
    after = tree_hash(s.kb)
    for rel, digest in vault_before.items():
        s.equal(after.get(rel), digest, "adopting the vault changed %s" % rel)
    s.one_review()
    (s.kb / "projects").mkdir(exist_ok=True)
    (s.kb / "projects" / "launch.md").write_text(MASTER, encoding="utf-8")
    s.script("build_dashboard.py", s.kb, "--today", "2026-12-13")
    kb_before = tree_hash(s.kb, skip=("dashboard/index.html",))

    s.claude("plugin", "disable", PLUGIN_ID)
    s.claude("plugin", "enable", PLUGIN_ID)
    s.claude("plugin", "uninstall", PLUGIN_ID)

    text = s.claude_md.read_text(encoding="utf-8")
    s.check(text.startswith(OWN_CLAUDE_MD), "the owner's CLAUDE.md content must be kept byte for byte")
    s.equal(text[len(OWN_CLAUDE_MD):].count("\n"), 1, "exactly one line may be added to CLAUDE.md")
    s.check(MARK in text[len(OWN_CLAUDE_MD):], "the added line is the marked pointer")
    now = json.loads(settings.read_text(encoding="utf-8"))
    s.equal(now.get("hooks"), OWN_SETTINGS["hooks"], "the owner's hooks must be exactly as they were")
    granted = dict(OWN_SETTINGS["permissions"], additionalDirectories=[str(s.kb.resolve())])
    s.equal(now.get("permissions"), granted, "the owner's permission rules must be exactly as they were, plus the knowledge base folder")
    for path, body in keep.items():
        s.equal(path.read_bytes(), body, "%s was changed" % path)
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "existing harness, uninstalled")


def from_zip(s):
    """No GitHub account: unzip the release, run the one line from its install note, set up, switch off, remove."""
    folder = unzip_release(s, s.repo)
    s.sh("bash", "-c", install_line(folder), cwd=folder.parent)
    listed = s.plugins()
    s.check(PLUGIN_ID in listed and listed[PLUGIN_ID].get("enabled"), "the install note's one line did not install and enable ac-stack")
    s.plugin_root = Path(listed[PLUGIN_ID]["installPath"])
    missing = [k for k in SKILLS if not (s.plugin_root / "skills" / k / "SKILL.md").is_file()]
    if missing:
        raise CheckFailed("%s: the zip-installed plugin has no skills yet: %s" % (NOT_IMPLEMENTED, ", ".join(missing)))
    s.check(not (s.plugin_root / "evals").exists(), "eval cases must not reach a learner's machine")
    scan = s.scripted_setup()
    s.equal(scan["conflicts"], [], "a clean machine has nothing to resolve")
    s.one_review()
    (s.kb / "projects" / "launch.md").write_text(MASTER, encoding="utf-8")
    kb_before = tree_hash(s.kb, skip=("dashboard/index.html",))

    s.claude("plugin", "disable", PLUGIN_ID)
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "zip install, disabled")
    s.claude("plugin", "uninstall", PLUGIN_ID)
    s.check(PLUGIN_ID not in s.plugins(), "plugin still listed after uninstall")
    shutil.rmtree(folder)  # the learner tidies up the unzipped folder too
    s.assert_kb_and_pointer_work_without_plugin(kb_before, "zip install, removed and the unzipped folder deleted")
    for path in [s.claude_md, *[p for p in s.kb.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".py")]]:
        s.check(str(folder) not in path.read_text(encoding="utf-8", errors="replace"), "%s points into the unzipped folder" % path)


def live_setup(s):
    """Drives the real setup conversation. Only with ACSTACK_E2E_LIVE=1 and a token the caller exported."""
    s.install_free()
    first = s.claude("-p", "我剛裝好 ac-stack，帶我做開箱設定。", "--output-format", "json", "--max-turns", "20",
                     "--allowedTools", "Skill,Read,Glob,Grep,Bash,Write,Edit").stdout
    s.check("同意" in first or "可以" in first, "setup must ask before reading logs or writing anything")
    s.check(not s.kb.exists() and not s.claude_md.exists(), "nothing may be written before the owner answers")
    answers = ("我同意，但不要讀我的對話紀錄，只用訪談。知識庫建在 %s。我是自由接案的設計師，最在意交期與報價由我自己決定，"
               "討厭 AI 替我答應日期。可以在我的 CLAUDE.md 加那一行指標。預設規則全部照你的建議。" % s.kb)
    s.claude("-p", answers, "--continue", "--output-format", "json", "--max-turns", "60",
             "--allowedTools", "Skill,Read,Glob,Grep,Bash,Write,Edit")
    s.check((s.kb / "_system" / "ac-stack.json").is_file(), "live setup did not create the knowledge base")
    s.check((s.kb / "_system" / "taste" / "system-card.md").is_file(), "live setup did not write the system card")
    s.pointer_line()
    kb_before = tree_hash(s.kb, skip=("dashboard/index.html",))
    s.claude("plugin", "uninstall", PLUGIN_ID)
    s.equal(tree_hash(s.kb, skip=("dashboard/index.html",)), kb_before, "live: uninstall changed the knowledge base")


def main():
    scenarios = [
        ("lifecycle: install -> setup -> review -> lesson -> disable -> enable -> uninstall -> reinstall", lifecycle, {}),
        ("11/28 workshop student moves in", legacy_student, {}),
        ("owner already has CLAUDE.md, hooks, a skill and an Obsidian vault", existing_harness, {}),
        ("installed from a zip: unzip -> one line -> setup -> disable -> uninstall -> delete the folder", from_zip, {}),
    ]
    if os.environ.get("ACSTACK_E2E_LIVE") == "1":
        scenarios.append(("live setup conversation", live_setup, {}))
    return run_scenarios(scenarios)


if __name__ == "__main__":
    sys.exit(main())
