#!/usr/bin/env python3
"""Print one of this plugin's reference pages, e.g. `ref.py setup/system-card`.

Skills call this instead of reading the reference file directly: the plugin folder is
outside the owner's working folder, so a direct file read stops on an English permission
question that beginners cannot judge, while running the plugin's own script does not.
Only files under skills/<skill>/references/ can be printed. Standard library only.
"""
import re
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent


def main(argv):
    if len(argv) != 1 or not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", argv[0]):
        print("usage: ref.py <skill>/<page>   e.g. ref.py setup/system-card", file=sys.stderr)
        return 2
    skill, page = argv[0].split("/")
    path = ROOT / "skills" / skill / "references" / (page + ".md")
    if not path.is_file():
        found = sorted("%s/%s" % (p.parent.parent.name, p.stem) for p in (ROOT / "skills").glob("*/references/*.md"))
        print("no such page: %s (available: %s)" % (argv[0], ", ".join(found)), file=sys.stderr)
        return 2
    sys.stdout.write(path.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
