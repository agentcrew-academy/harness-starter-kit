#!/usr/bin/env python3
"""List what the owner already has, before setup touches anything. Read-only.

Usage:
  python3 scan_env.py --home H [--vault V ...]

Looks only at:
  H/.claude/CLAUDE.md                 the owner's global instructions
  H/.claude/skills/*/SKILL.md         installed personal skills
  H/.claude/settings.json (+ settings.local.json)   hooks
  H/.claude/skills/taste-system/      the 11/28 workshop skill and its my-taste/ data
  each --vault V                      reported as an Obsidian vault only if V/.obsidian exists
  Obsidian's own vault list           (Library/Application Support, AppData/Roaming or .config
                                      /obsidian/obsidian.json): the vaults he opened in Obsidian
  H/.claude/projects/*/memory/*.md    Claude's memory notes per project (names and counts only)
  H/.claude/projects/*/*.jsonl        conversation logs (count and date range only, never opened)

Prints one JSON object: claude_md, skills, hooks, obsidian_vaults, memory, logs,
legacy_taste_system, conflicts (kinds: legacy-taste-system, claude-md-legacy-block,
unreadable-settings). Never writes anything. Standard library only.
"""
import argparse
import json
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

POINTER_TAG = "ac-stack:pointer"
LEGACY_HINT = "skills/taste-system/"


def read(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def legacy(home):
    root = home / ".claude" / "skills" / "taste-system"
    data = root / "my-taste"
    files = []
    if data.is_dir():
        for p in sorted(data.rglob("*")):
            rel = p.relative_to(data).as_posix()
            if p.is_file() and not rel.startswith("_work/"):
                files.append(rel)
    return {"found": root.is_dir(), "path": str(root), "data": str(data), "files": files}


def obsidian_registry(home):
    """Vaults Obsidian itself lists as opened on this computer: asking is not needed for these."""
    for rel in ("Library/Application Support/obsidian/obsidian.json", "AppData/Roaming/obsidian/obsidian.json",
                ".config/obsidian/obsidian.json"):
        path = home / rel
        if not path.is_file():
            continue
        try:
            data = json.loads(read(path) or "")
        except ValueError:
            return []
        vaults = data.get("vaults") if isinstance(data, dict) else None
        out = []
        for v in (vaults or {}).values():
            p = v.get("path") if isinstance(v, dict) else None
            if p and (Path(p) / ".obsidian").is_dir():
                out.append(str(Path(p).resolve()))
        return out
    return []


def memory_and_logs(home):
    projects = home / ".claude" / "projects"
    memory, count, days = [], 0, []
    if projects.is_dir():
        for proj in sorted(projects.iterdir()):
            if not proj.is_dir():
                continue
            mem = proj / "memory"
            files = sorted(p.name for p in mem.glob("*.md")) if mem.is_dir() else []
            if files:
                memory.append({"project": proj.name, "path": str(mem), "files": len(files)})
            for log in proj.glob("*.jsonl"):
                count += 1
                try:
                    days.append(log.stat().st_mtime)
                except OSError:
                    pass
    import datetime as dt
    span = [dt.date.fromtimestamp(t).isoformat() for t in (min(days), max(days))] if days else []
    return memory, {"files": count, "oldest": span[0] if span else "", "newest": span[1] if span else ""}


def scan(home, vaults):
    conflicts = []
    claude_md = []
    path = home / ".claude" / "CLAUDE.md"
    text = read(path) if path.is_file() else None
    if text is not None:
        legacy_lines = [i + 1 for i, line in enumerate(text.split("\n"))
                        if LEGACY_HINT in line and POINTER_TAG not in line]
        claude_md.append({"path": str(path), "has_pointer": POINTER_TAG in text,
                          "legacy_block_lines": legacy_lines})
        if legacy_lines:
            conflicts.append({"kind": "claude-md-legacy-block", "path": str(path), "lines": legacy_lines,
                              "detail": "an old taste-system block points into the skill folder; "
                                        "remove it yourself after migrating"})

    skills = []
    skills_dir = home / ".claude" / "skills"
    if skills_dir.is_dir():
        for skill in sorted(skills_dir.iterdir()):
            if (skill / "SKILL.md").is_file():
                skills.append({"name": skill.name, "path": str(skill)})

    hooks = []
    for name in ("settings.json", "settings.local.json"):
        settings = home / ".claude" / name
        if not settings.is_file():
            continue
        try:
            data = json.loads(read(settings) or "")
            if not isinstance(data, dict):
                raise ValueError("top level is not an object")
        except ValueError as error:
            conflicts.append({"kind": "unreadable-settings", "path": str(settings), "detail": str(error)})
            continue
        events = data.get("hooks") or {}
        if not isinstance(events, dict):
            continue
        for event, groups in events.items():
            for group in groups if isinstance(groups, list) else []:
                if not isinstance(group, dict):
                    continue
                for hook in group.get("hooks") or []:
                    if isinstance(hook, dict):
                        hooks.append({"event": event, "matcher": group.get("matcher", ""),
                                      "type": hook.get("type", ""), "command": hook.get("command", ""),
                                      "source": str(settings)})

    found_vaults = []
    for v in vaults:
        v = Path(v).expanduser().resolve()
        if (v / ".obsidian").is_dir():
            found_vaults.append(str(v))
    for v in obsidian_registry(home):
        if v not in found_vaults:
            found_vaults.append(v)
    memory, logs = memory_and_logs(home)

    old = legacy(home)
    if old["found"]:
        conflicts.append({"kind": "legacy-taste-system", "path": old["path"],
                          "detail": "11/28 workshop skill found; setup can copy its data into the knowledge base"})

    return {"home": str(home), "claude_md": claude_md, "skills": skills, "hooks": hooks,
            "obsidian_vaults": found_vaults, "memory": memory, "logs": logs, "legacy_taste_system": old, "conflicts": conflicts}


def main():
    parser = argparse.ArgumentParser(description="Read-only scan of the owner's Claude Code setup")
    parser.add_argument("--home", default=str(Path.home()))
    parser.add_argument("--vault", action="append", default=[])
    args = parser.parse_args()
    home = Path(args.home).expanduser().resolve()
    if not home.is_dir():
        print("not a folder: %s" % home, file=sys.stderr)
        sys.exit(2)
    print(json.dumps(scan(home, args.vault), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
