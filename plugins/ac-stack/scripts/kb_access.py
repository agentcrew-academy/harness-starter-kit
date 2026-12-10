#!/usr/bin/env python3
"""Let Claude Code read the knowledge base from any folder without asking each time.

Adds (or removes) the knowledge base folder in `permissions.additionalDirectories` of the
owner's user settings file (`~/.claude/settings.json`). Only with the owner's consent; the
setup skill shows `preview` first. Every other key and value in the file stays as it was.

  kb_access.py preview|add|remove|status --settings F --kb K

Exit codes: 0 done (or nothing to do), 2 refused (not a knowledge base, or the settings file
is not something this script may safely rewrite; nothing is written).
"""
import argparse
import json
import os
import sys
import tempfile

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

MARKER = os.path.join("_system", "ac-stack.json")


def refuse(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def kb_path(kb):
    path = os.path.realpath(os.path.expanduser(kb))
    if not os.path.isfile(os.path.join(path, MARKER)):
        refuse("not a knowledge base (no %s): %s" % (MARKER, path))
    return path


def load(settings):
    """The settings object, or {} when the file does not exist yet."""
    if not os.path.exists(settings):
        return {}, False
    try:
        with open(settings, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (ValueError, OSError) as error:
        refuse("settings file cannot be read as JSON, left untouched: %s (%s)" % (settings, error))
    if not isinstance(data, dict):
        refuse("settings file is not a JSON object, left untouched: " + settings)
    perms = data.get("permissions", {})
    if not isinstance(perms, dict):
        refuse("permissions in the settings file is not an object, left untouched: " + settings)
    dirs = perms.get("additionalDirectories", [])
    if not isinstance(dirs, list):
        refuse("permissions.additionalDirectories is not a list, left untouched: " + settings)
    return data, True


def same(a, b):
    return isinstance(a, str) and os.path.realpath(os.path.expanduser(a)) == b


def present(data, kb):
    return any(same(d, kb) for d in data.get("permissions", {}).get("additionalDirectories", []))


def save(settings, data):
    folder = os.path.dirname(os.path.abspath(settings))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".json", dir=folder)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("preview", "add", "remove", "status"))
    parser.add_argument("--settings", required=True)
    parser.add_argument("--kb", required=True)
    args = parser.parse_args()
    settings = os.path.expanduser(args.settings)
    kb = kb_path(args.kb)
    data, exists = load(settings)
    there = present(data, kb)

    if args.action == "status":
        print(json.dumps({"present": there, "settings": settings, "kb": kb}, ensure_ascii=False))
        return
    if args.action == "preview":
        if there:
            print("already-present " + kb)
        else:
            print("will-add " + kb)
            print("file=%s (%s)" % (settings, "exists; other settings stay as they are" if exists else "will be created"))
        return
    if args.action == "add":
        if there:
            print("already-present " + kb)
            return
        perms = data.setdefault("permissions", {})
        perms.setdefault("additionalDirectories", []).append(kb)
        save(settings, data)
        print("added " + kb)
        return
    # remove
    if not there:
        print("not-present " + kb)
        return
    perms = data["permissions"]
    perms["additionalDirectories"] = [d for d in perms["additionalDirectories"] if not same(d, kb)]
    if not perms["additionalDirectories"]:
        del perms["additionalDirectories"]
    if not perms:
        del data["permissions"]
    save(settings, data)
    print("removed " + kb)


if __name__ == "__main__":
    main()
