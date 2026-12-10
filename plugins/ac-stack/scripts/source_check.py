#!/usr/bin/env python3
"""Prove the owner's original project folders were only read, never changed.

  python3 source_check.py snapshot <kb-folder> <original-folder> [<original-folder> ...]
  python3 source_check.py check    <kb-folder>

snapshot  records name, size and modified time of every file in the original
          folders into <kb>/_system/source-snapshot.json. It reads file
          listings only, never file contents, and adds to an existing snapshot.
check     compares the folders against that record and prints what differs.

Standard library only. Writes nothing outside <kb>/_system/.
"""
import json
import os
import sys

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".DS_Store", "Thumbs.db"}
LIMIT = 20000


def listing(folder):
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            if name in SKIP:
                continue
            path = os.path.join(root, name)
            try:
                info = os.stat(path)
            except OSError:
                continue
            files[os.path.relpath(path, folder)] = [info.st_size, int(info.st_mtime)]
            if len(files) >= LIMIT:
                return files, True
    return files, False


def record_path(kb):
    return os.path.join(kb, "_system", "source-snapshot.json")


def snapshot(kb, folders):
    kb = os.path.abspath(kb)
    path = record_path(kb)
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    for folder in folders:
        folder = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(folder):
            print("not-a-folder=" + folder)
            continue
        if folder == kb or folder.startswith(kb + os.sep):
            print("inside-kb-skipped=" + folder)
            continue
        if folder in data:
            print("already-recorded=" + folder)
            continue
        files, cut = listing(folder)
        data[folder] = files
        print("recorded=%d%s folder=%s" % (len(files), " (first %d only)" % LIMIT if cut else "", folder))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=0)


def check(kb):
    path = record_path(os.path.abspath(kb))
    if not os.path.exists(path):
        sys.exit("no snapshot yet: run snapshot first")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    total = 0
    for folder, before in data.items():
        now, cut = listing(folder)
        changed = sorted(k for k in before if k in now and now[k] != before[k])
        removed = sorted(k for k in before if k not in now) if not cut else []
        added = sorted(k for k in now if k not in before) if len(before) < LIMIT else []
        total += len(changed) + len(removed) + len(added)
        print("folder=%s files=%d changed=%d removed=%d added=%d" % (
            folder, len(before), len(changed), len(removed), len(added)))
        for label, names in (("changed", changed), ("removed", removed), ("added", added)):
            for name in names[:20]:
                print("  %s: %s" % (label, name))
            if len(names) > 20:
                print("  %s: ... %d more" % (label, len(names) - 20))
    print("different=%d" % total)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    if len(sys.argv) >= 4 and sys.argv[1] == "snapshot":
        snapshot(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    else:
        sys.exit(__doc__)
