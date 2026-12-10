#!/usr/bin/env python3
"""Copy the 11/28 workshop data (taste-system/my-taste/) into the knowledge base.

Usage:
  python3 migrate_legacy.py detect  --home H
  python3 migrate_legacy.py migrate --home H --kb K

Copies every file under H/.claude/skills/taste-system/my-taste/ (except _work/, which
held scratch files) to K/_system/taste/, byte for byte. The old skill folder is never
changed; the output tells the owner to remove it themselves (`remove_yourself`).

Exit codes: 0 ok; 2 K is not a knowledge base; 3 no old data found;
5 the knowledge base already has a different file with the same name. In that case
nothing at all is copied: the owner decides which one to keep.
Copying again when everything is already there changes nothing. Standard library only.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

MARKER = Path("_system") / "ac-stack.json"


def source(home):
    root = Path(home).expanduser().resolve() / ".claude" / "skills" / "taste-system"
    return root, root / "my-taste"


def data_files(data):
    out = []
    if data.is_dir():
        for p in sorted(data.rglob("*")):
            rel = p.relative_to(data).as_posix()
            if p.is_file() and not p.is_symlink() and not rel.startswith("_work/") and rel != "_work":
                out.append(rel)
    return out


def detect(args):
    root, data = source(args.home)
    files = data_files(data)
    print(json.dumps({"found": bool(files), "path": str(root), "data": str(data), "files": files},
                     ensure_ascii=False, indent=2))


def migrate(args):
    if not args.kb:
        print("--kb is required for migrate", file=sys.stderr)
        sys.exit(2)
    kb = Path(args.kb).expanduser().resolve()
    if not (kb / MARKER).is_file():
        print("not an ac-stack knowledge base: %s" % kb, file=sys.stderr)
        sys.exit(2)
    root, data = source(args.home)
    files = data_files(data)
    if not files:
        print("no 11/28 taste-system data found under %s" % data, file=sys.stderr)
        sys.exit(3)
    dest = kb / "_system" / "taste"
    to_copy, same, clashes = [], [], []
    for rel in files:
        target = dest / rel
        if target.exists():
            if target.is_file() and target.read_bytes() == (data / rel).read_bytes():
                same.append(rel)
            else:
                clashes.append(rel)
        else:
            to_copy.append(rel)
    if clashes:
        print("the knowledge base already has different versions of: %s\n"
              "Nothing was copied. Decide which version to keep, then run again."
              % ", ".join(clashes), file=sys.stderr)
        print(json.dumps({"copied": [], "clashes": clashes}, ensure_ascii=False))
        sys.exit(5)
    for rel in to_copy:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / rel, target)
    print(json.dumps({
        "copied": to_copy,
        "already_there": same,
        "to": str(dest),
        "remove_yourself": "The old skill was left untouched. When you have checked the copy, "
                           "remove it yourself: %s (and the old block in your CLAUDE.md that points into it, "
                           "if any)." % root,
    }, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Move 11/28 workshop data into the knowledge base")
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect")
    d.add_argument("--home", default=str(Path.home()))
    m = sub.add_parser("migrate")
    m.add_argument("--home", default=str(Path.home()))
    m.add_argument("--kb")
    args = parser.parse_args()
    {"detect": detect, "migrate": migrate}[args.cmd](args)


if __name__ == "__main__":
    main()
