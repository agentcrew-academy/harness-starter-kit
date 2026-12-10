#!/usr/bin/env python3
"""The one marked line setup adds to the owner's CLAUDE.md.

Usage:
  python3 claude_md_pointer.py preview --file F --kb K   # print the line, write nothing
  python3 claude_md_pointer.py add     --file F --kb K   # add it (or replace an older one)
  python3 claude_md_pointer.py remove  --file F          # take it out, restoring the original bytes
  python3 claude_md_pointer.py status  --file F          # JSON: present, target_exists, card, line

The line points at <kb>/_system/taste/system-card.md and says in plain words when to read it.
It never points into the plugin, so it keeps working after the plugin is removed.
Everything else in the file stays byte-identical. Adding twice equals adding once.
Exit 2 when the knowledge base has no system card yet. Standard library only.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

TAG = "ac-stack:pointer"
# flags inside the marker let `remove` undo exactly what `add` did
MARK_RE = re.compile(r"<!-- ac-stack:pointer(?P<flags>[a-z ,-]*)-->")
CARD = Path("_system") / "taste" / "system-card.md"
RULES = Path("_system") / "rules.md"
LESSONS = Path("_system") / "taste" / "lessons.md"


def card_path(kb):
    return Path(kb).expanduser().resolve() / CARD


def make_line(kb, flags=()):
    kb = Path(kb).expanduser().resolve()
    mark = "<!-- %s%s -->" % (TAG, "".join(" " + f for f in flags))
    return ("每次對話開始、或要做取捨與方向判斷之前，先讀我的系統卡認識我：%s"
            "（我採納的規則在 %s）。每次我指出你做錯了（寫錯、漏掉、不是這樣），"
            "改好之後一定要記進錯題本 %s，有裝 ac-stack 就叫它的 lessons，不用先問我，記了用一句話告訴我%s" % (kb / CARD, kb / RULES, kb / LESSONS, mark))


def read_bytes(path):
    return path.read_bytes() if path.exists() else None


def find(text):
    """(start, end, flags) of the pointer line including its newline, or None."""
    for m in re.finditer(r"[^\n]*\n?", text):
        line = m.group(0)
        if not line:
            break
        mm = MARK_RE.search(line)
        if mm:
            return m.start(), m.end(), mm.group("flags").split()
    return None


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".ac-stack.tmp")
    with open(tmp, "wb") as f:
        f.write(text.encode("utf-8"))
    os.replace(tmp, path)


def require_card(kb):
    card = card_path(kb)
    if not card.is_file():
        print("the knowledge base has no system card yet (%s); write the card first" % card, file=sys.stderr)
        sys.exit(2)


def cmd_preview(args):
    require_card(args.kb)
    print(make_line(args.kb))


def cmd_add(args):
    require_card(args.kb)
    path = Path(args.file).expanduser()
    raw = read_bytes(path)
    text = raw.decode("utf-8") if raw is not None else None
    if text is not None:
        hit = find(text)
        if hit:
            start, end, flags = hit
            ending = "\n" if text[start:end].endswith("\n") else ""
            new = text[:start] + make_line(args.kb, flags) + ending + text[end:]
            if new != text:
                write(path, new)
            print(make_line(args.kb, flags))
            return
    flags = []
    if text is None:
        flags.append("new-file")
        text = ""
    elif text and not text.endswith("\n"):
        flags.append("joined")
        text += "\n"
    line = make_line(args.kb, flags)
    write(path, text + line + "\n")
    print(line)


def cmd_remove(args):
    path = Path(args.file).expanduser()
    raw = read_bytes(path)
    if raw is None:
        return
    text = raw.decode("utf-8")
    hit = find(text)
    if not hit:
        return
    start, end, flags = hit
    new = text[:start] + text[end:]
    if "joined" in flags and start > 0 and new[start - 1:start] == "\n" and start == len(new):
        new = new[:start - 1]
    if "new-file" in flags and new == "":
        path.unlink()
        return
    write(path, new)


def cmd_status(args):
    path = Path(args.file).expanduser()
    raw = read_bytes(path)
    out = {"file": str(path), "present": False, "target_exists": False, "card": None, "line": None}
    if raw is not None:
        text = raw.decode("utf-8", errors="replace")
        hit = find(text)
        if hit:
            line = text[hit[0]:hit[1]].rstrip("\n")
            m = re.search(r"(/\S*?_system/taste/system-card\.md|[A-Za-z]:\\\S*?_system\\taste\\system-card\.md)", line)
            card = m.group(1) if m else None
            out.update(present=True, line=line, card=card, target_exists=bool(card and Path(card).is_file()))
    print(json.dumps(out, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="Manage the one ac-stack line in CLAUDE.md")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("preview", "add"):
        p = sub.add_parser(name)
        p.add_argument("--file", required=True)
        p.add_argument("--kb", required=True)
    for name in ("remove", "status"):
        p = sub.add_parser(name)
        p.add_argument("--file", required=True)
    args = parser.parse_args()
    {"preview": cmd_preview, "add": cmd_add, "remove": cmd_remove, "status": cmd_status}[args.cmd](args)


if __name__ == "__main__":
    main()
