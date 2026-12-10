#!/usr/bin/env python3
"""Remember where the knowledge base is: one line in the plugin's own data area.

Usage:
  python3 kb_locate.py set   --data-dir D --kb K
  python3 kb_locate.py get   --data-dir D [--cwd C]
  python3 kb_locate.py clear --data-dir D

--data-dir defaults to $CLAUDE_PLUGIN_DATA (get works without either: it then only looks upwards). The data area holds exactly one file,
`kb-location`, with one absolute path and a newline. Nothing else is stored there.

get: prints the knowledge base path.
  * no pointer: walks up from --cwd (default: current folder) looking for
    _system/ac-stack.json, so a reinstalled plugin still finds the KB you stand in;
  * exit 3 when there is no pointer and you are not inside a knowledge base;
  * exit 4 when the pointer names a folder that is gone or no longer a knowledge base
    (stderr names the old path). It never recreates anything.
set refuses (exit 2) a folder that is not a knowledge base. set never touches the KB.
Standard library only.
"""
import argparse
import os
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

MARKER = Path("_system") / "ac-stack.json"
POINTER = "kb-location"


def is_kb(path):
    return (Path(path) / MARKER).is_file()


def find_upwards(start):
    here = Path(start).expanduser().resolve()
    for folder in (here, *here.parents):
        if is_kb(folder):
            return folder
    return None


def data_dir(value):
    value = value or os.environ.get("CLAUDE_PLUGIN_DATA")
    if not value:
        print("no --data-dir given and CLAUDE_PLUGIN_DATA is not set", file=sys.stderr)
        sys.exit(2)
    return Path(value).expanduser()


def cmd_set(args):
    kb = Path(args.kb).expanduser().resolve()
    if not is_kb(kb):
        print("not an ac-stack knowledge base (no %s): %s" % (MARKER.as_posix(), kb), file=sys.stderr)
        sys.exit(2)
    d = data_dir(args.data_dir)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / (POINTER + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(str(kb) + "\n")
    os.replace(tmp, d / POINTER)
    print(str(kb))


def cmd_get(args):
    value = args.data_dir or os.environ.get("CLAUDE_PLUGIN_DATA")
    pointer = Path(value).expanduser() / POINTER if value else None
    cwd = args.cwd or os.getcwd()
    if pointer is not None and pointer.is_file():
        lines = pointer.read_text(encoding="utf-8").splitlines()
        saved = lines[0].strip() if lines else ""
        if saved and is_kb(saved):
            print(saved)
            return
        here = find_upwards(cwd)
        if here is not None:
            print("note: the saved knowledge base %s is gone; using the one you are in" % saved, file=sys.stderr)
            print(str(here))
            return
        print("the knowledge base was moved or deleted: %s\n"
              "If you moved it, run setup again and point it at the new place. Nothing was recreated."
              % saved, file=sys.stderr)
        sys.exit(4)
    here = find_upwards(cwd)
    if here is not None:
        print(str(here))
        return
    print("no knowledge base set up yet; run /ac-stack:setup", file=sys.stderr)
    sys.exit(3)


def cmd_clear(args):
    d = data_dir(args.data_dir)
    pointer = d / POINTER
    if pointer.is_file():
        pointer.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set")
    s.add_argument("--data-dir")
    s.add_argument("--kb", required=True)
    g = sub.add_parser("get")
    g.add_argument("--data-dir")
    g.add_argument("--cwd")
    c = sub.add_parser("clear")
    c.add_argument("--data-dir")
    args = parser.parse_args()
    {"set": cmd_set, "get": cmd_get, "clear": cmd_clear}[args.cmd](args)


if __name__ == "__main__":
    main()
