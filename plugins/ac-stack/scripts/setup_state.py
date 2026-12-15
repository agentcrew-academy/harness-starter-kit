#!/usr/bin/env python3
"""The end state of setup, as a red/green list. Setup is done when nothing is red.

Usage:
  python3 setup_state.py check --kb K [--pro] [--claude-md F] [--settings F] [--rules F]
  python3 setup_state.py mark  --kb K [--started YYYY-MM-DD] [--logs yes|no] [--skip START:END]
                                      [--decline pointer|access]... [--accept pointer|access]...

check prints JSON {"ok": bool, "items": [{"key", "name", "ok", "detail", "fix"}], "features": [...]}
and exits 1 while anything is red. Every item is a fact about files, so the model is free to reach
it however suits the owner (interview, reuse what he already has) and this script only says
whether it is there. Read-only.

mark records the owner's standing choices in <kb>/_system/config.json (the only file it writes):
when ac-stack started for him, whether he let it read his conversation logs, and which of the
two edits to his own Claude files he turned down, and the days he never wants read (--skip;
the paid harvest honors them too). A declined edit counts as settled, not red.

--claude-md defaults to CLAUDE.md, --settings to settings.json in $CLAUDE_CONFIG_DIR (else ~/.claude), and --rules to
the plugin's rules/default-rules.json. The paid plugin's items are checked with --pro, and also
whenever ac-stack-pro is installed next to that settings file (plugins/installed_plugins.json), so
setup cannot end green while the paid half was never done. Exit 2: not a knowledge base.
Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

MARKER = os.path.join("_system", "ac-stack.json")
CONFIG = os.path.join("_system", "config.json")
POINTER_TAG = "ac-stack:pointer"
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def die(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def need_kb(kb):
    kb = os.path.realpath(os.path.expanduser(kb))
    if not os.path.isfile(os.path.join(kb, MARKER)):
        die("not an ac-stack knowledge base (no %s): %s" % (MARKER, kb))
    return kb


def pro_installed(claude_dir):
    """ac-stack-pro is in the user's installed plugins (the file Claude Code keeps)."""
    data = read_json(os.path.join(claude_dir, "plugins", "installed_plugins.json"), {})
    plugins = data.get("plugins") if isinstance(data, dict) else None
    return isinstance(plugins, dict) and any(str(k).startswith("ac-stack-pro@") for k in plugins)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def read_text(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def config(kb):
    return read_json(os.path.join(kb, CONFIG), {})


def doors_ok(text):
    """Both sections exist and each holds at least one bullet."""
    found = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(單向門|雙向門)", line)
        if m:
            current = m.group(1)
            found.setdefault(current, 0)
        elif line.startswith("## "):
            current = None
        elif current and re.match(r"^\s*[-*]\s+\S", line):
            found[current] += 1
    return found.get("單向門", 0) > 0 and found.get("雙向門", 0) > 0


def snapshots(kb):
    try:
        import snapshot
        return snapshot.cmd_list(argparse.Namespace(kb=kb)).get("snapshots", [])
    except SystemExit:
        return []
    except Exception:  # a broken backup index must not hide the rest of the list
        return []


def rule_ids(rules_file):
    data = read_json(rules_file, {})
    return [r.get("id") for r in data.get("rules", []) if isinstance(r, dict) and r.get("id")]


def access_present(settings, kb):
    data = read_json(settings, {})
    dirs = (data.get("permissions") or {}).get("additionalDirectories") or []
    return any(isinstance(d, str) and os.path.realpath(os.path.expanduser(d)) == kb for d in dirs)


def check(kb, pro, claude_md, settings, rules_file):
    cfg = config(kb)
    declined = set(cfg.get("declined") or [])
    items = []

    def add(key, name, ok, detail, fix):
        items.append({"key": key, "name": name, "ok": bool(ok), "detail": detail, "fix": "" if ok else fix})

    add("kb", "知識庫", True, kb, "")

    snaps = snapshots(kb)
    pinned = [s for s in snaps if s.get("pinned")]
    migration = os.path.isfile(os.path.join(kb, "_system", "migration.md"))
    add("consolidate", "整併與還原點", migration and pinned,
        "整併紀錄%s，固定還原點 %d 個" % ("在" if migration else "還沒寫", len(pinned)),
        "整併前跑 snapshot.py take --pin --label 整併前；整併完把做了什麼、為什麼、怎麼還原寫進 _system/migration.md"
        "（沒有東西要整併也寫一句）")

    card = read_text(os.path.join(kb, "_system", "taste", "system-card.md"))
    add("card", "系統卡", card.strip(), "已建" if card.strip() else "還沒建",
        "照 setup/system-card 寫 _system/taste/system-card.md")

    doors = read_text(os.path.join(kb, "_system", "doors.md"))
    add("doors", "決策分流表", doors_ok(doors), "已建" if doors_ok(doors) else "還沒建或缺一邊",
        "照 setup/doors 寫 _system/doors.md：## 單向門 與 ## 雙向門 各至少一條")

    wanted = rule_ids(rules_file)
    state = read_json(os.path.join(kb, "_system", "rules-state.json"), {}).get("rules") or {}
    missing = [r for r in wanted if r not in state]
    pending = [r for r in wanted if (state.get(r) or {}).get("decision") == "pending"]
    add("rules", "預設規則", wanted and not missing,
        "%d 條已定%s" % (len(wanted) - len(missing), "，%d 條等他回答" % len(pending) if pending else ""),
        "還有 %d 條沒定：先替他判斷，寫成審閱回覆跑 apply_rules.py；拿不準的放「只寫了意見」那段" % len(missing))

    board = os.path.isfile(os.path.join(kb, "dashboard", "index.html"))
    add("dashboard", "儀表板", board, "已建" if board else "還沒建", "跑 build_dashboard.py <kb>")

    text = read_text(claude_md)
    if "pointer" in declined:
        add("pointer", "每次對話先讀系統卡", True, "他選擇不加", "")
    else:
        add("pointer", "每次對話先讀系統卡", POINTER_TAG in text, "已加" if POINTER_TAG in text else "還沒加",
            "跑 claude_md_pointer.py add --file %s --kb <kb>，或他不要時 mark --decline pointer" % claude_md)
    if "access" in declined:
        add("access", "讀知識庫不用每次問", True, "他選擇不開", "")
    else:
        ok = access_present(settings, kb)
        add("access", "讀知識庫不用每次問", ok, "已開" if ok else "還沒開",
            "跑 kb_access.py add --settings %s --kb <kb>，或他不要時 mark --decline access" % settings)

    reviews = os.path.join(kb, "_system", "taste", "reviews")
    starts = sorted(n for n in os.listdir(reviews) if "-start-" in n and n.endswith(".html")) \
        if os.path.isdir(reviews) else []
    add("start", "開始使用頁", starts, starts[-1] if starts else "還沒做",
        "照 setup「開始使用頁」寫 START.json，跑 make_review.py --start")

    add("started", "起始日", cfg.get("started"), cfg.get("started") or "還沒記",
        "跑 setup_state.py mark --started <今天>")

    if pro:
        sched = read_json(os.path.join(kb, "_system", "schedule.json"), {})
        jobs = sched.get("jobs") or []
        at = str(sched.get("morning_at") or "")
        ok = "morning" in jobs and bool(TIME_RE.match(at))
        waiting = ok and sched.get("confirmed") is False  # desktop app: the tasks are made by hand
        add("schedule", "背景工作", ok and not waiting,
            "桌面 App 的任務還沒建好" if waiting else ("每天 %s" % at if ok else "還沒排"),
            "帶他在桌面 App 建好任務後跑 schedule.py confirm --kb <kb>" if waiting else
            "照 ac-stack-pro:schedule 排，時間用 harvest.py hours --kb <kb> 從他的作息推")
        consent = cfg.get("logs")
        bf = read_json(os.path.join(kb, "_system", "harvest", "backfill.json"), {})
        backfill = isinstance(bf, dict) and bf.get("complete") is True
        if consent == "no":
            add("backfill", "從過去紀錄補記判例與錯題", True, "他不讓讀紀錄", "")
        else:
            add("backfill", "從過去紀錄補記判例與錯題", backfill,
                (("讀到 %s 就停" % str(bf["upto"])[:10] if bf.get("upto") else "一輪都沒讀就停") if bf.get("stopped") else "已補") if backfill
                else ("補到一半" if isinstance(bf, dict) and bf else "還沒補"),
                "他同意讀紀錄後一輪一輪跑 harvest.py digest/show/apply --backfill 到補完（ac-stack-pro:setup）；"
                "不同意就 mark --logs no")

    try:
        from build_dashboard import feature_status
        features = feature_status(kb)
    except Exception:
        features = []
    return {"ok": all(i["ok"] for i in items), "kb": kb, "pro": pro, "items": items, "features": features}


def cmd_mark(args):
    kb = need_kb(args.kb)
    cfg = config(kb)
    if args.started:
        try:
            dt.date.fromisoformat(args.started)
        except ValueError:
            die("--started must be YYYY-MM-DD")
        cfg.setdefault("started", args.started)
    if args.logs:
        cfg["logs"] = args.logs
    if args.skip:
        ranges = list(cfg.get("skip") or [])
        for rng in args.skip:
            try:
                lo, hi = (dt.date.fromisoformat(x.strip()) for x in rng.split(":"))
            except ValueError:
                die("--skip must look like 2026-12-03:2026-12-05")
            text = "%s:%s" % (min(lo, hi), max(lo, hi))
            if text not in ranges:
                ranges.append(text)
        cfg["skip"] = ranges
    declined = set(cfg.get("declined") or [])
    declined |= set(args.decline or [])
    declined -= set(args.accept or [])
    cfg["declined"] = sorted(declined)
    path = os.path.join(kb, CONFIG)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    print(json.dumps(cfg, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="ac-stack setup end state")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--kb", required=True)
    c.add_argument("--pro", action="store_true")
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    c.add_argument("--claude-md", default=os.path.join(home, "CLAUDE.md"))
    c.add_argument("--settings", default=os.path.join(home, "settings.json"))
    c.add_argument("--rules", default=os.path.join(os.path.dirname(HERE), "rules", "default-rules.json"))
    m = sub.add_parser("mark")
    m.add_argument("--kb", required=True)
    m.add_argument("--started")
    m.add_argument("--logs", choices=("yes", "no"))
    m.add_argument("--skip", action="append", help="START:END, days he never wants read (repeatable)")
    m.add_argument("--decline", action="append", choices=("pointer", "access"))
    m.add_argument("--accept", action="append", choices=("pointer", "access"))
    args = ap.parse_args()
    if args.cmd == "mark":
        return cmd_mark(args)
    kb = need_kb(args.kb)
    result = check(kb, args.pro or pro_installed(os.path.dirname(os.path.expanduser(args.settings))), os.path.expanduser(args.claude_md), os.path.expanduser(args.settings),
                   os.path.expanduser(args.rules))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
