#!/usr/bin/env python3
"""Restore points for the knowledge base, so every change ac-stack makes can be undone.

  snapshot.py take    --kb K [--label L] [--keep 14] [--pin]
  snapshot.py list    --kb K
  snapshot.py restore --kb K --id ID [--yes]

Two kinds, picked by the folder, never by the user:
  * the knowledge base sits in a git work tree: the snapshot is a commit stored under the
    hidden ref refs/ac-stack/snapshots/<id> (pinned ones under refs/ac-stack/pinned/<id>).
    It is built with a throwaway index, so the owner's branch, staging area and history
    are not touched.
  * no git: a zip next to the knowledge base, in <parent>/<kb name>-ac-stack-backups/.
    Files over 20 MB and .git/.trash folders are left out (listed in `skipped`).

`--keep N` keeps the newest N unpinned snapshots and removes older ones. `--pin` marks a
snapshot that rotation never removes (the one taken before the first consolidation).
`restore` without --yes only reports what would change. With --yes it first takes a
snapshot labelled "還原前" (so the restore itself can be undone), then writes every file
from the snapshot back. Files made after the snapshot are kept and listed in `extra`;
nothing is deleted. Prints JSON. Exit 2: not a knowledge base, unknown id. Standard library only.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

MARKER = os.path.join("_system", "ac-stack.json")
MAX_BYTES = 20 * 1024 * 1024
SKIP_DIRS = {".git", ".trash"}
REF_SNAP, REF_PIN = "refs/ac-stack/snapshots/", "refs/ac-stack/pinned/"
ID_RE = re.compile(r"^\d{8}-\d{6}(-\d+)?$")


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def need_kb(kb):
    kb = os.path.realpath(os.path.expanduser(kb))
    if not os.path.isfile(os.path.join(kb, MARKER)):
        die("not a knowledge base (no %s): %s" % (MARKER, kb))
    return kb


def git(args, cwd, env=None, check=True):
    proc = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, stdin=subprocess.DEVNULL)
    if check and proc.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), proc.stderr.strip()))
    return proc.stdout.strip()


def git_top(kb):
    if not shutil.which("git"):
        return None
    try:
        top = git(["rev-parse", "--show-toplevel"], kb)
    except RuntimeError:
        return None
    return os.path.abspath(top) if top else None


def new_id(existing):
    base = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    sid, n = base, 1
    while sid in existing:
        n += 1
        sid = "%s-%d" % (base, n)
    return sid


def clean_label(label):
    return re.sub(r"[\\/:*?\"<>|\s]+", "-", (label or "").strip())[:40].strip("-")


# ---- zip ---------------------------------------------------------------------
def backup_dir(kb):
    return os.path.join(os.path.dirname(kb), os.path.basename(kb) + "-ac-stack-backups")


def zip_index(kb):
    path = os.path.join(backup_dir(kb), "snapshots.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_zip_index(kb, rows):
    os.makedirs(backup_dir(kb), exist_ok=True)
    with open(os.path.join(backup_dir(kb), "snapshots.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
        f.write("\n")


def walk(kb):
    for root, dirs, files in os.walk(kb):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            full = os.path.join(root, name)
            yield full, os.path.relpath(full, kb).replace(os.sep, "/")


def take_zip(kb, label, pin):
    rows = zip_index(kb)
    sid = new_id({r["id"] for r in rows})
    name = sid + ("-" + label if label else "") + ".zip"
    target = os.path.join(backup_dir(kb), name)
    os.makedirs(backup_dir(kb), exist_ok=True)
    skipped, count = [], 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in walk(kb):
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            if os.path.getsize(full) > MAX_BYTES:
                skipped.append(rel)
                continue
            z.write(full, rel)
            count += 1
    rows.append({"id": sid, "label": label, "pinned": pin, "file": name, "files": count,
                 "taken": datetime.datetime.now().isoformat(timespec="seconds")})
    save_zip_index(kb, rows)
    return {"id": sid, "kind": "zip", "where": target, "files": count, "skipped": skipped, "pinned": pin}


def rotate_zip(kb, keep):
    rows = zip_index(kb)
    loose = sorted([r for r in rows if not r.get("pinned")], key=lambda r: r["id"])
    drop = loose[:-keep] if keep and len(loose) > keep else []
    for r in drop:
        try:
            os.remove(os.path.join(backup_dir(kb), r["file"]))
        except OSError:
            pass
    save_zip_index(kb, [r for r in rows if r not in drop])
    return [r["id"] for r in drop]


def zip_members(kb, sid):
    for r in zip_index(kb):
        if r["id"] == sid:
            return os.path.join(backup_dir(kb), r["file"])
    return None


# ---- git ---------------------------------------------------------------------
def git_refs(top):
    out = git(["for-each-ref", "--format=%(refname) %(subject)", "refs/ac-stack/"], top, check=False)
    rows = []
    for line in out.splitlines():
        ref, _, subject = line.partition(" ")
        sid = ref.rsplit("/", 1)[-1]
        rows.append({"id": sid, "pinned": ref.startswith(REF_PIN), "label": subject.split("｜", 1)[-1] if "｜" in subject else "",
                     "ref": ref})
    return sorted(rows, key=lambda r: r["id"])


def take_git(kb, top, label, pin):
    sid = new_id({r["id"] for r in git_refs(top)})
    fd, index = tempfile.mkstemp(prefix="ac-stack-index-")
    os.close(fd)
    os.remove(index)  # git wants to create the index itself
    env = dict(os.environ, GIT_INDEX_FILE=index)
    try:
        head = git(["rev-parse", "--verify", "-q", "HEAD"], top, check=False)
        if head:
            git(["read-tree", head], top, env)
        git(["add", "-A", "--", "."], top, env)
        tree = git(["write-tree"], top, env)
        msg = "ac-stack snapshot %s｜%s" % (sid, label)
        args = ["commit-tree", tree, "-m", msg] + (["-p", head] if head else [])
        commit = git(args, top, dict(env, GIT_AUTHOR_NAME="ac-stack", GIT_AUTHOR_EMAIL="ac-stack@localhost",
                                     GIT_COMMITTER_NAME="ac-stack", GIT_COMMITTER_EMAIL="ac-stack@localhost"))
        git(["update-ref", (REF_PIN if pin else REF_SNAP) + sid, commit], top)
    finally:
        if os.path.exists(index):
            os.remove(index)
    return {"id": sid, "kind": "git", "where": (REF_PIN if pin else REF_SNAP) + sid, "skipped": [], "pinned": pin}


def rotate_git(top, keep):
    loose = [r for r in git_refs(top) if not r["pinned"]]
    drop = loose[:-keep] if keep and len(loose) > keep else []
    for r in drop:
        git(["update-ref", "-d", r["ref"]], top, check=False)
    return [r["id"] for r in drop]


def git_files(top, ref, sub):
    out = git(["ls-tree", "-r", "--name-only", ref, "--", sub or "."], top)
    return [line for line in out.splitlines() if line]


# ---- commands ----------------------------------------------------------------
def cmd_take(args):
    kb = need_kb(args.kb)
    label, top = clean_label(args.label), git_top(kb)
    if top:
        out = take_git(kb, top, label, args.pin)
        out["removed"] = rotate_git(top, args.keep)
    else:
        out = take_zip(kb, label, args.pin)
        out["removed"] = rotate_zip(kb, args.keep)
    return out


def cmd_list(args):
    kb = need_kb(args.kb)
    top = git_top(kb)
    if top:
        return {"kind": "git", "snapshots": [{"id": r["id"], "label": r["label"], "pinned": r["pinned"]}
                                             for r in git_refs(top)]}
    return {"kind": "zip", "where": backup_dir(kb),
            "snapshots": [{"id": r["id"], "label": r.get("label", ""), "pinned": bool(r.get("pinned")),
                           "taken": r.get("taken", "")} for r in sorted(zip_index(kb), key=lambda r: r["id"])]}


def current_files(kb):
    return {rel for full, rel in walk(kb) if os.path.isfile(full)}


def cmd_restore(args):
    kb = need_kb(args.kb)
    if not ID_RE.match(args.id or ""):
        die("unknown snapshot id: %s" % args.id)
    top = git_top(kb)
    if top:
        match = [r for r in git_refs(top) if r["id"] == args.id]
        if not match:
            die("unknown snapshot id: %s" % args.id)
        sub = os.path.relpath(kb, top).replace(os.sep, "/")
        sub = "" if sub == "." else sub
        names = git_files(top, match[0]["ref"], sub)
        rel = [n[len(sub) + 1:] if sub else n for n in names]
    else:
        path = zip_members(kb, args.id)
        if not path or not os.path.isfile(path):
            die("unknown snapshot id: %s" % args.id)
        with zipfile.ZipFile(path) as z:
            rel = [n for n in z.namelist() if not n.endswith("/")]
    extra = sorted(current_files(kb) - set(rel) - {"_system/ac-stack.json"})
    plan = {"id": args.id, "restores": len(rel), "extra": extra}
    if not args.yes:
        plan["dry_run"] = True
        return plan
    before = cmd_take(argparse.Namespace(kb=kb, label="還原前", keep=0, pin=False))
    plan["undo"] = before["id"]
    if top:
        # --overlay: files added after the snapshot stay (git's default would delete tracked ones)
        git(["restore", "--source=" + match[0]["ref"], "--worktree", "--overlay", "--", sub or "."], top)
    else:
        real_kb = os.path.realpath(kb)
        targets = []
        for name in rel:  # check every path before writing any: no write may leave the knowledge base
            target = os.path.normpath(os.path.join(kb, name))
            if not target.startswith(kb + os.sep) or not inside(real_kb, target):
                plan.setdefault("refused", []).append(name)
                continue
            targets.append((name, target))
        with zipfile.ZipFile(path) as z:
            for name, target in targets:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if not inside(real_kb, target):  # a folder made a moment ago cannot redirect either
                    plan.setdefault("refused", []).append(name)
                    continue
                with z.open(name) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    return plan


def inside(real_kb, target):
    """True when target, with every link and junction on its way resolved, is still in the
    knowledge base and is not itself a link."""
    if os.path.islink(target):
        return False
    parent = os.path.realpath(os.path.dirname(target))
    return parent == real_kb or parent.startswith(real_kb + os.sep)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="snapshot.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("take")
    t.add_argument("--kb", required=True)
    t.add_argument("--label", default="")
    t.add_argument("--keep", type=int, default=14)
    t.add_argument("--pin", action="store_true")
    ls = sub.add_parser("list")
    ls.add_argument("--kb", required=True)
    r = sub.add_parser("restore")
    r.add_argument("--kb", required=True)
    r.add_argument("--id", required=True)
    r.add_argument("--yes", action="store_true")
    args = ap.parse_args(argv)
    try:
        out = {"take": cmd_take, "list": cmd_list, "restore": cmd_restore}[args.cmd](args)
    except RuntimeError as e:
        die(str(e), 1)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
