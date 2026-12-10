#!/usr/bin/env python3
"""Report whether the system card exists and whether its review date has passed.

  python3 card_status.py --kb <kb-folder> --today YYYY-MM-DD

Prints JSON: {"exists": bool, "due": bool, "next_review": "YYYY-MM-DD" or null}.
A card whose header has no readable next_review date counts as due.
Reads one file; writes nothing. Standard library only.
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def next_review(text):
    """Read next_review from the leading front matter block, or None."""
    m = re.match(r"﻿?---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return None
    for line in m.group(1).splitlines():
        k = re.match(r"\s*next_review\s*:\s*['\"]?(\d{4}-\d{2}-\d{2})['\"]?\s*(#.*)?$", line)
        if k:
            try:
                return dt.date.fromisoformat(k.group(1))
            except ValueError:
                return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", required=True)
    ap.add_argument("--today", required=True)
    a = ap.parse_args()
    try:
        today = dt.date.fromisoformat(a.today)
    except ValueError:
        sys.exit("--today must look like 2026-12-13, got %r" % a.today)
    card = Path(a.kb).expanduser() / "_system" / "taste" / "system-card.md"
    if not card.is_file():
        out = {"exists": False, "due": False, "next_review": None}
    else:
        try:
            when = next_review(card.read_text(encoding="utf-8", errors="replace"))
        except OSError as e:
            sys.exit("cannot read %s: %s" % (card, e))
        out = {"exists": True, "due": when is None or today > when,
               "next_review": when.isoformat() if when else None}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
