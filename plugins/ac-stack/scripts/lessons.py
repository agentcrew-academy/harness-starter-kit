#!/usr/bin/env python3
"""Lessons book (spec L1-L4): the mistakes the owner corrected, and when one becomes a rule.

  lessons.py init    --kb K
  lessons.py add     --kb K --json F --today D     F: {"title","wrong","correction","avoid"}
  lessons.py seen    --kb K --id L-0001 --today D  the same kind of mistake happened again
  lessons.py list    --kb K
  lessons.py due     --kb K                         seen on 2+ different days, waiting for him
  lessons.py decide  --kb K --id L-0001 (--accept [--rule TEXT] | --decline)

The book is `<kb>/_system/taste/lessons.md`, plain markdown he can read and edit. A lesson
seen on two different days is due: the AI asks him whether to make it a rule. An accepted
rule is appended to `<kb>/_system/rules.md` below the ac-stack managed block (his own part,
which apply_rules.py never touches). A lesson still waiting that was seen on one day only,
more than 60 days ago, is dropped on the next add or seen. Prints JSON. Exit 2 on a folder
that is not a knowledge base, an unknown id or a lesson without a way to avoid it.
Standard library only.
"""
import argparse
import datetime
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

MARKER = Path("_system") / "ac-stack.json"
BOOK = Path("_system") / "taste" / "lessons.md"
RULES = Path("_system") / "rules.md"
RULES_END = "<!-- ac-stack:rules:end -->"
RULES_HEADING = "## 從錯題本來的規則"
DROP_AFTER_DAYS = 60
WAITING, DUE, ACCEPTED, DECLINED = "觀察中", "等你決定", "已寫成規則", "不寫成規則"
LABELS = [("wrong", "錯在哪"), ("correction", "你怎麼說"), ("avoid", "以後怎麼避免"),
          ("seen", "見過"), ("status", "狀態")]
FROM_LABEL = {label: key for key, label in LABELS}
HEADER = re.compile(r"^## (L-\d{4}) (.*)$")
FIELD = re.compile(r"^- ([^：:]+)[：:]\s*(.*)$")
INTRO = ("# 錯題本\n\n"
         "AI 做錯、被你糾正的地方記在這裡。同一種錯在兩個不同的日子出現，AI 會問你要不要寫成規則；\n"
         "只出現過一次、六十天沒再犯的會自動拿掉。這個檔你可以自己改。\n")


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    return 0


def need_kb(kb):
    kb = Path(kb).expanduser().resolve()
    if not (kb / MARKER).is_file():
        fail("not a knowledge base: %s" % kb)
    return kb


def day(text):
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        fail("bad date: %r (use YYYY-MM-DD)" % text)


def one_line(value):
    return " ".join(str(value or "").split())


def read_book(kb):
    path = kb / BOOK
    if not path.is_file():
        return []
    lessons, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = HEADER.match(line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2).strip()}
            lessons.append(cur)
            continue
        f = FIELD.match(line)
        if cur is not None and f and f.group(1).strip() in FROM_LABEL:
            cur[FROM_LABEL[f.group(1).strip()]] = f.group(2).strip()
    for l in lessons:
        l["seen"] = sorted({d for d in re.split(r"[、,，\s]+", l.get("seen", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)})
        l.setdefault("status", WAITING)
        for key, _ in LABELS[:3]:
            l.setdefault(key, "")
    return lessons


def write_book(kb, lessons):
    parts = [INTRO]
    for l in lessons:
        parts.append("\n## %s %s\n" % (l["id"], l["title"]))
        for key, label in LABELS:
            value = "、".join(l["seen"]) if key == "seen" else l[key]
            parts.append("- %s：%s\n" % (label, value))
    path = kb / BOOK
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text("".join(parts), encoding="utf-8")
    os.replace(tmp, path)


def public(l):
    return {"id": l["id"], "title": l["title"], "wrong": l["wrong"], "correction": l["correction"],
            "avoid": l["avoid"], "seen": l["seen"], "days": len(l["seen"]), "status": l["status"],
            "due": l["status"] == DUE}


def drop_stale(lessons, today):
    keep, dropped = [], []
    for l in lessons:
        if (l["status"] == WAITING and len(l["seen"]) == 1
                and (today - datetime.date.fromisoformat(l["seen"][0])).days > DROP_AFTER_DAYS):
            dropped.append(l["id"])
        else:
            keep.append(l)
    return keep, dropped


def find(lessons, lesson_id):
    for l in lessons:
        if l["id"] == lesson_id:
            return l
    fail("unknown lesson: %s" % lesson_id)


def cmd_init(args):
    kb = need_kb(args.kb)
    if not (kb / BOOK).is_file():
        write_book(kb, [])
    return emit({"book": str(kb / BOOK)})


def cmd_add(args):
    kb = need_kb(args.kb)
    today = day(args.today)
    try:
        data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail("cannot read %s: %s" % (args.json, e))
    if not isinstance(data, dict):
        fail("the lesson must be a JSON object")
    new = {key: one_line(data.get(key)) for key in ("title", "wrong", "correction", "avoid")}
    if not new["title"] or not new["avoid"]:
        fail("a lesson needs a title and a way to avoid it next time (avoid)")
    lessons, dropped = drop_stale(read_book(kb), today)
    numbers = [int(l["id"][2:]) for l in read_book(kb)] + [0]
    new.update(id="L-%04d" % (max(numbers) + 1), seen=[today.isoformat()], status=WAITING)
    lessons.append(new)
    write_book(kb, lessons)
    return emit(dict(public(new), dropped=dropped))


def cmd_seen(args):
    kb = need_kb(args.kb)
    today = day(args.today)
    lessons = read_book(kb)
    l = find(lessons, args.id)
    if today.isoformat() not in l["seen"]:
        l["seen"] = sorted(l["seen"] + [today.isoformat()])
    if l["status"] == WAITING and len(l["seen"]) >= 2:
        l["status"] = DUE
    lessons, dropped = drop_stale(lessons, today)
    write_book(kb, lessons)
    return emit(dict(public(l), dropped=dropped))


def cmd_list(args):
    kb = need_kb(args.kb)
    return emit({"lessons": [public(l) for l in read_book(kb)]})


def cmd_due(args):
    kb = need_kb(args.kb)
    return emit({"due": [public(l) for l in read_book(kb) if l["status"] == DUE]})


def add_rule(kb, rule, lesson_id):
    path = kb / RULES
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    line = "- %s（錯題本 %s）\n" % (rule, lesson_id)
    if line in text:
        return
    if RULES_HEADING not in text:
        if text and not text.endswith("\n"):
            text += "\n"
        text += ("\n" if text else "") + RULES_HEADING + "\n\n"
    text += line
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def cmd_decide(args):
    kb = need_kb(args.kb)
    lessons = read_book(kb)
    l = find(lessons, args.id)
    if args.accept:
        rule = one_line(args.rule) or l["avoid"]
        add_rule(kb, rule, l["id"])
        l["status"] = ACCEPTED
        if args.rule:
            l["avoid"] = rule
    else:
        l["status"] = DECLINED
    write_book(kb, lessons)
    return emit({"id": l["id"], "status": "accepted" if args.accept else "declined",
                 "rules": str(kb / RULES) if args.accept else None})


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lessons.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn):
        sp = sub.add_parser(name)
        sp.add_argument("--kb", required=True)
        sp.set_defaults(fn=fn)
        return sp

    add("init", cmd_init)
    sp = add("add", cmd_add)
    sp.add_argument("--json", required=True)
    sp.add_argument("--today", required=True)
    sp = add("seen", cmd_seen)
    sp.add_argument("--id", required=True)
    sp.add_argument("--today", required=True)
    add("list", cmd_list)
    add("due", cmd_due)
    sp = add("decide", cmd_decide)
    sp.add_argument("--id", required=True)
    group = sp.add_mutually_exclusive_group(required=True)
    group.add_argument("--accept", action="store_true")
    group.add_argument("--decline", action="store_true")
    sp.add_argument("--rule")
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
