#!/usr/bin/env python3
"""Create a knowledge base, or adopt an existing folder as one.

Usage:
  python3 kb_init.py --kb <folder> --today YYYY-MM-DD           # new, empty or missing folder
  python3 kb_init.py --kb <folder> --adopt --today YYYY-MM-DD   # an existing folder (e.g. an Obsidian vault)

New:    projects/ sources/ outputs/ dashboard/ index.md and _system/ (marker, taste/, bin/).
Adopt:  only adds things under _system/; every existing file stays byte-identical and in place.
        The index goes to _system/index.md so the owner's own index.md is never touched.

Prints one JSON object: {"kb", "layout", "index", "created": [relative file paths]}.
Exit codes: 0 ok, 2 refused (non-empty folder without --adopt, or a folder inside the plugin).
Running it again changes nothing (the dashboard builder copy is refreshed only if the plugin's
version differs, which is how a plugin update reaches an existing knowledge base).
Standard library only.
"""
import argparse
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SCHEMA = 1
MARKER = Path("_system") / "ac-stack.json"
HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
BUILDER = HERE / "build_dashboard.py"

NEW_DIRS = ("projects", "sources", "outputs", "dashboard")
SYSTEM_DIRS = ("_system/taste/reviews", "_system/bin")

INDEX_TEXT = """# 總索引

這個資料夾是你的知識庫，全部是純文字，任何編輯器或 Obsidian 都打得開。

| 資料夾 | 放什麼 |
|---|---|
| `projects/` | 專案主檔，一件事一個檔；待辦只寫在主檔的「待辦」段 |
| `sources/` | 原始資料（逐字稿、外部文件），只讀不改 |
| `outputs/` | 產出（草稿、報告） |
| `dashboard/` | 儀表板，由主檔產生，不要手改 |
| `_system/` | 系統卡、規則、審閱頁與工具 |

## 專案

（還沒有專案。建第一個主檔後列在這裡。）
"""

ADOPTED_INDEX_TEXT = """# ac-stack 索引

這個資料夾原本就是你的，ac-stack 只在 `_system/` 底下新增東西，其他檔案不搬、不改、不改名。
你自己的 `index.md`（如果有）照舊是你的總索引；這份只記 ac-stack 用到的位置。

| 位置 | 放什麼 |
|---|---|
| `_system/taste/system-card.md` | 系統卡 |
| `_system/taste/reviews/` | 審閱頁 |
| `_system/rules.md` | 你採納的規則 |
| `_system/bin/build_dashboard.py` | 儀表板產生器（外掛移除後仍可用） |
| `projects/` | 專案主檔（儀表板只讀這裡） |
"""


def fail(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def inside(child, parent):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def forbidden_roots():
    roots = [PLUGIN_ROOT]
    for name in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA"):
        value = os.environ.get(name)
        if value:
            roots.append(Path(value).expanduser().resolve())
    return roots


def write_new(kb, rel, text, created):
    path = kb / rel
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    created.append(Path(rel).as_posix())


def copy_builder(kb, created):
    target = kb / "_system" / "bin" / "build_dashboard.py"
    source = BUILDER.read_bytes()
    if target.exists():
        if target.read_bytes() != source:
            target.write_bytes(source)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUILDER, target)
    created.append("_system/bin/build_dashboard.py")


def main():
    parser = argparse.ArgumentParser(description="Create or adopt an ac-stack knowledge base")
    parser.add_argument("--kb", required=True)
    parser.add_argument("--adopt", action="store_true", help="adopt an existing, non-empty folder")
    parser.add_argument("--today", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    try:
        datetime.date.fromisoformat(args.today)
    except ValueError:
        fail("--today must be YYYY-MM-DD, got: %s" % args.today)
    if not BUILDER.is_file():
        fail("plugin is incomplete: %s is missing" % BUILDER, 1)

    kb = Path(args.kb).expanduser().resolve()
    for root in forbidden_roots():
        if inside(kb, root):
            fail("refusing to create a knowledge base inside the plugin folder (%s); "
                 "plugin folders are replaced on update. Pick a folder of your own." % root)
    if kb.exists() and not kb.is_dir():
        fail("not a folder: %s" % kb)

    marker_path = kb / MARKER
    existing = None
    if marker_path.is_file():
        try:
            existing = json.loads(marker_path.read_text(encoding="utf-8"))
        except ValueError:
            existing = None
    has_content = kb.is_dir() and any(kb.iterdir())
    if has_content and not args.adopt and existing is None:
        fail("%s is not empty. To use it as your knowledge base without moving or changing "
             "your files, run again with --adopt." % kb)

    if existing is not None:
        layout = existing.get("layout", "adopted" if args.adopt else "new")
    else:
        layout = "adopted" if has_content else "new"

    created = []
    kb.mkdir(parents=True, exist_ok=True)
    if layout == "new":
        for rel in NEW_DIRS:
            (kb / rel).mkdir(parents=True, exist_ok=True)
    for rel in SYSTEM_DIRS:
        (kb / rel).mkdir(parents=True, exist_ok=True)

    if existing is not None and existing.get("index"):
        index_rel = existing["index"]
    elif layout == "new" and not (kb / "index.md").exists():
        index_rel = "index.md"
    else:
        index_rel = "_system/index.md"
    write_new(kb, index_rel, INDEX_TEXT if index_rel == "index.md" else ADOPTED_INDEX_TEXT, created)

    copy_builder(kb, created)

    if existing is None:
        marker = {"schema": SCHEMA, "layout": layout, "created": args.today, "index": index_rel}
        write_new(kb, MARKER, json.dumps(marker, ensure_ascii=False, indent=2) + "\n", created)

    print(json.dumps({"kb": str(kb), "layout": layout, "index": index_rel, "created": created},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
