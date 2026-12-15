#!/usr/bin/env python3
"""Build a one-page dashboard from the master files in a knowledge base.

Usage:  python3 build_dashboard.py <kb-folder> [--today YYYY-MM-DD]

Reads   <kb>/projects/*.md            (one master file per project; projects/ may be a link
                                       to the owner's own folder of master files)
        <kb>/dashboard/config.json    (optional, the owner's layout choices)
        <kb>/_system/inbox/*.md       (reports and reminders left for him; listed, never changed)
        <kb>/_system/...              (only to show which ac-stack features are on, see feature_status)

Default layout is "minimal": three blocks up front (waiting for his check, what needs him
today, waiting on others) and everything else behind one "展開全部" click. An owner who set
"blocks" in his config without "layout" keeps the full page he chose.
Writes  <kb>/dashboard/index.html     (nothing else is ever written)

When nothing can be read (no master files, or none has the to-do section the config names),
the page and the stdout line say so (`unreadable=1`) instead of showing an empty "0 to-dos".

Standard library only. The page is a read-only view: every line on it is
copied from a master file. To change content, edit the master file and run
this again.
"""
import argparse
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DEFAULTS = {
    "page_title": "我的儀表板",
    "todo_section": "待辦",
    "now_section": "一句話現況",
    "log_section": "進度日誌",
    "status_section": "狀態",
    "status_label": "狀態",
    "tags": {"due": "期限", "who": "誰", "wait": "等", "since": "起"},
    "ai_names": ["AI", "ai", "Claude", "Codex"],
    "week_days": 7,
    "focus_limit": 5,
    "list_limit": 10,
    "blocks": ["today", "review", "projects", "week", "waiting", "anytime"],
    "layout": "minimal",
    "primary": ["review", "today", "waiting"],
    "titles": {
        "review": "等你驗收",
        "today": "今天要你處理",
        "week": "這週",
        "waiting": "在等別人",
        "anytime": "沒期限，可以先做",
        "projects": "每件事現在到哪",
        "stray": "沒寫在主檔待辦段的待辦",
        "unread": "看不懂的行",
        "no_todo_section": "找不到待辦段的主檔",
    },
    "labels": {"me": "我", "ai": "AI 可以先做", "copy": "複製交辦指令", "copied": "已複製", "open": "打開成果",
               "more": "其餘 %d 條，點開看", "all": "展開全部"},
    "hide_projects": [],
    "hide_status": ["結束"],
    "mask_names": False,
    "scan_outside": True,
}

CHECK = re.compile(r"^\s*[-*]\s+\[( |/|x|X)\]\s*(.*)$")
BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
DATE = r"(\d{4}-\d{1,2}-\d{1,2})"
RESULT = "成果"
SKIP_DIRS = {"sources", "_system", "dashboard", "outputs", ".git", "node_modules"}
# Section names may be one name or a list, so masters written in the owner's own system
# (for example "## 待辦事項" in some files and "## TODO" in others) still line up.
SECTION_KEYS = ("todo_section", "now_section", "log_section", "status_section")


def load_config(kb):
    cfg = json.loads(json.dumps(DEFAULTS))
    path = os.path.join(kb, "dashboard", "config.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                user = json.load(f)
            if not isinstance(user, dict):
                raise ValueError("top level is not an object")
        except (ValueError, OSError) as error:
            print("config-ignored=%s (%s); using defaults" % (path, error), file=sys.stderr)
            return cfg
        if "blocks" in user and "layout" not in user:
            cfg["layout"] = "full"  # he chose his own blocks before the minimal layout existed
        for key, value in user.items():
            default = DEFAULTS.get(key)
            if key in SECTION_KEYS:
                if isinstance(value, str) and value.strip():
                    cfg[key] = value.strip()
                elif (isinstance(value, list) and value
                      and all(isinstance(v, str) and v.strip() for v in value)):
                    cfg[key] = [v.strip() for v in value]
                else:
                    print("config-key-ignored=%s (expected a section name or a list of them)" % key,
                          file=sys.stderr)
                continue
            if default is None:
                cfg[key] = value
            elif isinstance(default, dict):
                if isinstance(value, dict):
                    cfg[key].update({k: v for k, v in value.items() if isinstance(v, str) and v})
                else:
                    print("config-key-ignored=%s (expected an object)" % key, file=sys.stderr)
            elif isinstance(default, bool):
                cfg[key] = bool(value)
            elif isinstance(default, int):
                if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 366:
                    cfg[key] = value
                else:
                    print("config-key-ignored=%s (expected a whole number)" % key, file=sys.stderr)
            elif isinstance(default, list):
                if isinstance(value, list) and all(isinstance(v, str) for v in value):
                    cfg[key] = value
                else:
                    print("config-key-ignored=%s (expected a list of text)" % key, file=sys.stderr)
            elif isinstance(default, str):
                if isinstance(value, str) and value.strip():
                    cfg[key] = value
                else:
                    print("config-key-ignored=%s (expected text)" % key, file=sys.stderr)
    return cfg


def section_names(cfg, key):
    value = cfg[key]
    return [value] if isinstance(value, str) else list(value)


def read_text(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n")


def parse_date(text):
    try:
        y, m, d = (int(x) for x in text.split("-"))
        return datetime.date(y, m, d)
    except ValueError:
        return None


def tag_value(text, name, pattern=r"([^\s，,。；;]+)"):
    m = re.search(re.escape(name) + r"\s*[:：]\s*" + pattern, text)
    return m.group(1) if m else None


def strip_tags(text, cfg):
    for name in list(cfg["tags"].values()) + [RESULT]:
        text = re.sub(r"\s*" + re.escape(name) + r"\s*[:：]\s*[^\s，,。；;]+", "", text)
    return text.strip()


def parse_master(path, cfg):
    raw = read_text(path)
    lines = raw.split("\n")
    meta = {}
    body_start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body_start = i + 1
                break
            if ":" in lines[i]:
                key, value = lines[i].split(":", 1)
                meta[key.strip()] = value.strip().strip("\"'")
    name = os.path.splitext(os.path.basename(path))[0]
    project = {
        "file": os.path.basename(path),
        "title": meta.get("title") or name,
        "status": meta.get("status", ""),
        "group": meta.get("group", ""),
        "updated": meta.get("updated", ""),
        "now": "",
        "log": "",
        "todos": [],
        "stray": [],
        "unread": [],
        "has_todo_section": False,
    }
    todo_names = section_names(cfg, "todo_section")
    now_names = section_names(cfg, "now_section")
    log_names = section_names(cfg, "log_section")
    status_names = section_names(cfg, "status_section")
    body_status = ""
    section = ""
    seen_section = False
    first_paragraph = None  # None: not started, True: inside it, False: over
    in_code = False
    logs = []
    for number, line in enumerate(lines[body_start:], start=body_start + 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            seen_section = True
            if section in todo_names:
                project["has_todo_section"] = True
            continue
        if line.startswith("# "):
            continue
        if not seen_section:
            if line.lstrip().startswith("#"):
                # A deeper heading (### history) ends the first paragraph too.
                first_paragraph = False
                continue
            if line.strip():
                first_paragraph = True if first_paragraph is None else first_paragraph
            elif first_paragraph:
                first_paragraph = False
        if not body_status and line.strip() and (seen_section or first_paragraph):
            body_status = status_in_body(line, section, seen_section, status_names, cfg)
        check = CHECK.match(line)
        if section in todo_names:
            if check:
                todo = make_todo(check, project, number, cfg)
                project["todos"].append(todo)
                if todo["bad_date"] and todo["state"] != "done":
                    project["unread"].append((project["file"], number, line.strip()))
            elif BULLET.match(line):
                project["unread"].append((project["file"], number, line.strip()))
        elif check and check.group(1) == " ":
            project["stray"].append((project["file"], number, line.strip()))
        if section in now_names and line.strip() and not project["now"]:
            project["now"] = line.strip()
        if section in log_names:
            bullet = BULLET.match(line)
            if bullet:
                logs.append(bullet.group(1).strip())
    project["log"] = newest_log(logs)
    if not project["status"] and body_status:
        project["status"] = body_status
    return project


def status_in_body(line, section, seen_section, status_names, cfg):
    """A status written in the body, used only when the file has no `status:` at the top.

    Two places count: the first line of a section named in `status_section` (default 狀態),
    and a `狀態:進行中` line (label from `status_label`) in the text before the first section.
    """
    if seen_section and section not in status_names:
        return ""
    text = line.strip()
    bullet = BULLET.match(text)
    text = bullet.group(1).strip() if bullet else text
    for label in (cfg["status_label"], "status", "Status"):
        m = re.match(r"^\**" + re.escape(label) + r"\**\s*[:：]\s*([^，,。；;]+)", text)
        if m and m.group(1).strip("* "):
            return m.group(1).strip("* ")
    return text.strip("*").strip() if seen_section else ""


def newest_log(logs):
    """The newest log line: the latest leading date wins, so a log kept oldest-first still shows its last entry."""
    if not logs:
        return ""
    dated = [(parse_date(m.group(1)) if m else None, text)
             for text in logs for m in [re.match(DATE, text)]]
    days = [d for d, _ in dated if d]
    if not days:
        return logs[0]
    latest = max(days)
    picks = [text for d, text in dated if d == latest]
    ascending = len(days) > 1 and days == sorted(days) and days[0] < days[-1]
    return picks[-1] if ascending else picks[0]


def make_todo(check, project, number, cfg):
    text = check.group(2).strip()
    tags = cfg["tags"]
    due_raw = tag_value(text, tags["due"], DATE)
    since_raw = tag_value(text, tags["since"], DATE)
    due = parse_date(due_raw) if due_raw else None
    # A deadline tag that is present but is not a real YYYY-MM-DD date must not vanish silently.
    bad_date = tag_value(text, tags["due"]) is not None and due is None
    return {
        "bad_date": bad_date,
        "state": {" ": "open", "/": "review"}.get(check.group(1), "done"),
        "raw": text,
        "text": strip_tags(text, cfg),
        "due": due,
        "who": tag_value(text, tags["who"]),
        "result": tag_value(text, RESULT),
        "wait": tag_value(text, tags["wait"]),
        "since": parse_date(since_raw) if since_raw else None,
        "project": project["title"],
        "file": project["file"],
        "line": number,
    }


def scan_outside(kb):
    """Open checkboxes in notes outside projects/: the same todo living in two places."""
    found = []
    # projects/ may be a link to a folder elsewhere in the kb; that folder is the masters, not notes.
    masters_real = os.path.realpath(os.path.join(kb, "projects"))
    for root, dirs, files in os.walk(kb):
        rel = os.path.relpath(root, kb)
        top = rel.split(os.sep)[0]
        real = os.path.realpath(root)
        if top == "projects" or top in SKIP_DIRS:
            dirs[:] = []
            continue
        if real == masters_real:
            # The masters themselves are read as masters; notes in its subfolders are still notes.
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d != "projects" and not d.startswith(".")]
        for name in files:
            if not name.lower().endswith(".md"):
                continue
            path = os.path.join(root, name)
            for number, line in enumerate(read_text(path).split("\n"), start=1):
                check = CHECK.match(line)
                if check and check.group(1) == " ":
                    found.append((os.path.relpath(path, kb).replace(os.sep, "/"), number, line.strip()))
    return found


def mask(name, cfg):
    if cfg["mask_names"] and name:
        return name[0] + "○"
    return name


def esc(text):
    return html.escape(str(text), quote=True)


def prompt_for(todo, kb):
    master = os.path.join(kb, "projects", todo["file"])
    return (
        "請先讀這份主檔：" + master + "\n"
        "然後做這一條待辦：「" + todo["raw"] + "」\n"
        "規矩：只在知識庫資料夾（" + kb + "）裡寫檔，成果放 outputs/；"
        "知識庫以外的檔案只讀不改；信件與訊息只擬稿、不送出。\n"
        "做完後把主檔裡這條待辦的 [ ] 改成 [/]（做完、等我看），"
        "在進度日誌加一行，再告訴我成果放在哪、有哪些地方要我決定。"
    )


def todo_item(todo, kb, cfg, today, extra=""):
    bits = []
    if todo["due"]:
        late = (today - todo["due"]).days
        bits.append(todo["due"].isoformat() + ("（逾期 %d 天）" % late if late > 0 else ""))
    if extra:
        bits.append(extra)
    bits.append(todo["project"])
    button = ""
    mine = todo["who"] and todo["who"] not in cfg["ai_names"]
    if todo["state"] == "open" and not todo["wait"] and not mine:
        # Only work the owner may hand to AI gets a hand-off button; his own todos do not.
        button = '<button class="copy" data-prompt="%s">%s</button>' % (
            esc(prompt_for(todo, kb)), esc(cfg["labels"]["copy"]))
    if todo["result"]:
        button += ' <a class="out" href="%s">%s</a>' % (
            esc(result_href(todo["result"])), esc(cfg["labels"]["open"]))
    return '<li><span class="t">%s</span><span class="m">%s</span>%s</li>' % (
        esc(todo["text"]), esc(" · ".join(bits)), button)


def result_href(path):
    """Link to a result file: kb-relative paths resolve from dashboard/, absolute ones become file:// links."""
    path = path.replace("\\", "/")
    if re.match(r"^(/|[A-Za-z]:/)", path):
        return "file://" + ("" if path.startswith("/") else "/") + urllib.parse.quote(path, safe="/:")
    return "../" + urllib.parse.quote(path)


def folded(items, limit, cfg):
    """The first `limit` items, then the rest behind a click, so a long list does not bury the page."""
    if not items:
        return '<li class="none">目前沒有</li>'
    if len(items) <= limit:
        return "".join(items)
    rest = len(items) - limit
    return "".join(items[:limit]) + '<li class="more"><details><summary>%s</summary><ul>%s</ul></details></li>' % (
        esc(cfg["labels"]["more"].replace("%d", str(rest))), "".join(items[limit:]))


def block(title, items, cfg, limit=None):
    limit = limit if limit is not None else int(cfg["list_limit"])
    return '<section><h2>%s <span class="n">%d</span></h2><ul>%s</ul></section>' % (
        esc(title), len(items), folded(items, limit, cfg))


def focus_order(todos, today, ai_names):
    """Today's list, most pressing for the owner first: his own work before AI work, due today
    before overdue, and among overdue items the most recent first, so a backlog of long-overdue
    items does not push today's work out of sight."""
    def key(t):
        late = (today - t["due"]).days
        return (t["who"] in ai_names, late, t["file"], t["line"])
    return sorted(todos, key=key)


def front_value(text, key):
    m = re.search(r"^%s\s*:\s*['\"]?(\d{4}-\d{2}-\d{2})" % key, text.split("\n---", 1)[0], re.M)
    return m.group(1) if m else ""


def last_snapshot(kb):
    """Newest restore point: the zip index next to the knowledge base, else a hidden git ref."""
    index = os.path.join(os.path.dirname(kb), os.path.basename(kb) + "-ac-stack-backups", "snapshots.json")
    try:
        with open(index, encoding="utf-8") as f:
            rows = json.load(f)
        if isinstance(rows, list) and rows:
            return max(str(r.get("id", "")) for r in rows if isinstance(r, dict))
    except (OSError, ValueError):
        pass
    try:
        out = subprocess.run(["git", "for-each-ref", "--format=%(refname)", "refs/ac-stack/"], cwd=kb,
                             capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL).stdout
        ids = [line.rsplit("/", 1)[-1] for line in out.splitlines() if line.strip()]
        return max(ids) if ids else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def short_day(value):
    m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", value or "")
    return "%d/%d" % (int(m.group(2)), int(m.group(3))) if m else ""


def feature_status(kb):
    """Which ac-stack features are on and when each last did something. Read-only, and it only
    looks at files inside the knowledge base (plus the backup index next to it), so the copy in
    _system/bin can run without the plugin. setup_state.py prints the same list."""
    taste = os.path.join(kb, "_system", "taste")
    out = []

    def add(key, name, on, detail):
        out.append({"key": key, "name": name, "on": bool(on), "detail": detail})

    card = os.path.join(taste, "system-card.md")
    text = read_text(card) if os.path.isfile(card) else ""
    add("card", "系統卡", text, ("%s 更新" % short_day(front_value(text, "updated"))).strip() if text else "還沒建")
    add("doors", "決策分流", os.path.isfile(os.path.join(kb, "_system", "doors.md")),
        "已建" if os.path.isfile(os.path.join(kb, "_system", "doors.md")) else "還沒建")
    lessons = read_text(os.path.join(taste, "lessons.md")) if os.path.isfile(os.path.join(taste, "lessons.md")) else ""
    n = len(set(re.findall(r"^## (L-\d{4}) ", lessons, re.M)))
    add("lessons", "錯題本", lessons, "%d 筆" % n if lessons else "還沒記")
    prec = os.path.join(taste, "precedents.md")
    if os.path.isfile(prec):
        n = len(set(re.findall(r"^### (P-\d{4})", read_text(prec), re.M)))
        add("precedents", "判例簿", True, "%d 筆" % n)
    sched = os.path.join(kb, "_system", "schedule.json")
    if os.path.isfile(sched):
        detail = "已排，還沒跑過"
        try:
            with open(os.path.join(kb, "_system", "logs", "jobs.log"), encoding="utf-8", errors="replace") as f:
                rows = [line.split() for line in f if line.strip()]
            if rows:
                last = rows[-1]
                detail = "%s %s" % (short_day(last[0]), "跑過" if len(last) > 2 and last[2] == "ok" else "出錯，見工作紀錄")
        except OSError:
            pass
        add("schedule", "背景工作", True, detail)
    snap = last_snapshot(kb)
    add("snapshot", "還原點", snap, "%s 留了一份" % short_day(snap) if snap else "還沒有")
    return out


def lights_html(kb):
    chips = []
    for f in feature_status(kb):
        chips.append('<span class="light %s">%s：%s</span>' % ("on" if f["on"] else "off", esc(f["name"]), esc(f["detail"])))
    return '<p class="lights">%s</p>' % "".join(chips)


INBOX_SKIP = ("day-card.md",)


def inbox_items(kb):
    """Reports and reminders the scheduled jobs left in _system/inbox/, newest first, as links."""
    folder = os.path.join(kb, "_system", "inbox")
    if not os.path.isdir(folder):
        return []
    names = [n for n in os.listdir(folder) if n.endswith(".md") and n not in INBOX_SKIP]
    names.sort(key=lambda n: os.path.getmtime(os.path.join(folder, n)), reverse=True)
    items = []
    for name in names:
        title = name[:-3]
        for line in read_text(os.path.join(folder, name)).splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        items.append('<li><span class="t">%s</span><span class="m">報告</span> <a class="out" href="%s">打開</a></li>' % (
            esc(title), esc("../_system/inbox/" + urllib.parse.quote(name))))
    return items


def day_card_html(kb):
    path = os.path.join(kb, "_system", "inbox", "day-card.md")
    if not os.path.isfile(path):
        return ""
    lines = [l.strip() for l in read_text(path).splitlines() if l.strip()]
    if not lines:
        return ""
    head = lines[0].lstrip("# ").strip()
    body = "".join("<p>%s</p>" % esc(l.lstrip("-* ").strip()) for l in lines[1:6])
    return '<section class="daycard"><h2>%s</h2>%s</section>' % (esc(head), body)


def unreadable_notice(projects, shown, cfg):
    """Why the page has nothing to show, or "" when at least one shown master has a to-do section
    (or every master is one the owner chose to hide)."""
    names = "、".join("「## %s」" % n for n in section_names(cfg, "todo_section"))
    fix = ("請檢查主檔裡的段落名稱，或在 dashboard/config.json 把 todo_section 改成你主檔裡用的名稱"
           "（可以填好幾個）。")
    if not projects:
        return ("讀不到任何主檔：projects/ 資料夾裡沒有 .md 檔。如果你的主檔放在別的資料夾，"
                "請把 projects/ 換成指向那個資料夾的轉接資料夾，或把主檔放進來。")
    if shown and not any(p["has_todo_section"] for p in shown):
        return ("讀不到待辦：%d 個主檔裡都找不到 %s 段落，所以這頁不代表你沒有待辦。%s"
                % (len(shown), names, fix))
    return ""


def build(kb, today=None):
    kb = os.path.abspath(kb)
    cfg = load_config(kb)
    folder = os.path.join(kb, "projects")
    if not os.path.isdir(folder):
        sys.exit("no projects folder: %s\n讀不到主檔資料夾，沒有產生頁面。請確認知識庫路徑對不對；"
                 "主檔放在別處的話，把 projects/ 做成指向那個資料夾的轉接資料夾。" % folder)
    today = today or datetime.date.today()
    projects = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(".md") and not name.startswith("_"):
            projects.append(parse_master(os.path.join(folder, name), cfg))
    shown = [p for p in projects
             if p["title"] not in cfg["hide_projects"] and p["file"] not in cfg["hide_projects"]]
    todos = [t for p in shown for t in p["todos"]]
    open_todos = [t for t in todos if t["state"] == "open"]
    review = [t for t in todos if t["state"] == "review"]
    horizon = today + datetime.timedelta(days=int(cfg["week_days"]))
    due_today = sorted([t for t in open_todos if t["due"] and t["due"] <= today], key=lambda t: t["due"])
    due_week = sorted([t for t in open_todos if t["due"] and today < t["due"] <= horizon], key=lambda t: t["due"])
    later = sorted([t for t in open_todos if t["due"] and t["due"] > horizon], key=lambda t: t["due"])
    waiting = sorted([t for t in open_todos if t["wait"] and not t["due"]],
                     key=lambda t: t["since"] or today)
    anytime = [t for t in open_todos if not t["due"] and not t["wait"]]
    ai_names = set(cfg["ai_names"])
    titles = cfg["titles"]
    inbox = inbox_items(kb)
    due_today = focus_order(due_today, today, ai_names)
    notice = unreadable_notice(projects, shown, cfg)

    def waiting_items():
        out = []
        for t in waiting:
            days = "已等 %d 天" % (today - t["since"]).days if t["since"] else "沒寫從哪天開始等"
            out.append(todo_item(t, kb, cfg, today, "等 %s，%s" % (mask(t["wait"], cfg), days)))
        return out

    def anytime_html():
        mine = [todo_item(t, kb, cfg, today) for t in anytime if t["who"] not in ai_names]
        ai = [todo_item(t, kb, cfg, today) for t in anytime if t["who"] in ai_names]
        limit = int(cfg["list_limit"])
        return ('<section><h2>%s <span class="n">%d</span></h2><div class="two">'
                '<div><h3>%s</h3><ul>%s</ul></div><div><h3>%s</h3><ul>%s</ul></div></div></section>') % (
            esc(titles["anytime"]), len(anytime), esc(cfg["labels"]["me"]),
            folded(mine, limit, cfg), esc(cfg["labels"]["ai"]), folded(ai, limit, cfg))

    def projects_html():
        # One row per project, so the owner can scan everything he is running at once.
        rows = []
        for p in shown:
            if p["status"] in cfg["hide_status"]:
                continue
            left = [t for t in p["todos"] if t["state"] == "open"]
            dated = sorted(t["due"] for t in left if t["due"])
            late = len([d for d in dated if d < today])
            nearest = dated[0].isoformat() if dated else ""
            if late:
                nearest += "（逾期 %d 條）" % late
            rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>" % (
                esc(p["title"]), esc(p["status"]), esc(p["now"]), esc(p["log"]), esc(nearest),
                len([t for t in left if t["wait"]]),
                len([t for t in p["todos"] if t["state"] == "review"]), len(left)))
        return ('<section><h2>%s <span class="n">%d</span></h2><table><tr><th>名稱</th><th>狀態</th>'
                '<th>現況</th><th>最新一條日誌</th><th>最近的期限</th><th>在等人</th><th>等你看</th>'
                '<th>未完成</th></tr>%s</table></section>') % (
            esc(titles["projects"]), len(rows), "".join(rows))

    makers = {
        "review": lambda: block(titles["review"], inbox + [todo_item(t, kb, cfg, today) for t in review], cfg),
        "today": lambda: block(titles["today"], [todo_item(t, kb, cfg, today) for t in due_today], cfg,
                               int(cfg["focus_limit"])),
        "week": lambda: block(titles["week"], [todo_item(t, kb, cfg, today) for t in due_week], cfg),
        "waiting": lambda: block(titles["waiting"], waiting_items(), cfg),
        "anytime": anytime_html,
        "projects": projects_html,
        "later": lambda: block(titles.get("later", "之後到期"), [todo_item(t, kb, cfg, today) for t in later], cfg),
    }
    parts, top = [], []
    if notice:
        top.append('<section class="warn alert"><h2>讀不到東西，請先檢查</h2><p>%s</p></section>' % esc(notice))
    card = day_card_html(kb)
    if card:
        top.append(card)
    minimal = cfg["layout"] != "full"
    primary = [n for n in cfg["primary"] if n in makers] if minimal else []
    # With nothing readable, empty to-do blocks would still read as "nothing to do": leave them out.
    if not notice:
        top += [makers[name]() for name in primary]
    order = [n for n in cfg["blocks"] if n not in primary]
    parts += [makers[name]() for name in order
              if name in makers and (not notice or name == "projects")]
    if later and "later" not in cfg["blocks"] and not notice:
        parts.append(makers["later"]())

    stray = [s for p in shown for s in p["stray"]]
    if cfg["scan_outside"]:
        stray += scan_outside(kb)
    unread = [u for p in shown for u in p["unread"]]
    no_section = [] if notice else [(p["file"], 0, p["title"]) for p in shown
                                     if not p["has_todo_section"] and p["status"] not in cfg["hide_status"]]
    if no_section:
        names = "、".join("「## %s」" % n for n in section_names(cfg, "todo_section"))
        items = ['<li><span class="t">%s</span><span class="m">%s</span></li>' % (esc(title), esc(name))
                 for name, _, title in no_section]
        parts.append('<section class="warn"><h2>%s <span class="n">%d</span></h2><p class="m">這些主檔裡找不到 %s 段落，'
                     '它們的待辦不會出現在上面。段落名稱不同的話，在 dashboard/config.json 的 todo_section 加上那個名稱。</p>'
                     '<ul>%s</ul></section>' % (esc(titles["no_todo_section"]), len(no_section), esc(names), "".join(items)))
    for key, rows in (("stray", stray), ("unread", unread)):
        if rows:
            items = ['<li><span class="t">%s</span><span class="m">%s 第 %d 行</span></li>' % (
                esc(text), esc(name), number) for name, number, text in rows]
            parts.append('<section class="warn"><h2>%s <span class="n">%d</span></h2><ul>%s</ul></section>' % (
                esc(titles[key]), len(rows), "".join(items)))

    if minimal and parts:
        body = "\n".join(top) + '\n<details class="all"><summary>%s（還有 %d 區）</summary><div class="rest">%s</div></details>' % (
            esc(cfg["labels"]["all"]), len(parts), "\n".join(parts))
    else:
        body = "\n".join(top + parts)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    counted = len(open_todos)
    if notice:
        summary = "讀了 %d 個主檔 · 讀不到待辦，見下方提醒" % len(shown)
    else:
        late = len([t for t in due_today if t["due"] < today])
        summary = "讀了 %d 個主檔 · 未完成 %d 條%s · 等你看 %d 條" % (
            len(shown), counted, "（逾期 %d 條）" % late if late else "", len(review))
    page = PAGE % {
        "title": esc(cfg["page_title"]),
        "stamp": stamp,
        "summary": summary,
        "body": body,
        "lights": lights_html(kb),
        "layout": "minimal" if minimal else "full",
        "copied": esc(cfg["labels"]["copied"]),
    }
    out_dir = os.path.join(kb, "dashboard")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "index.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print("masters=%d open=%d review=%d stray=%d unread=%d unreadable=%d no_todo_section=%d" % (
        len(shown), counted, len(review), len(stray), len(unread), 1 if notice else 0, len(no_section)))
    if notice:
        print("warning=" + notice)
    print("page=" + out)


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
:root{--ink:#1c1b19;--soft:#6b6760;--line:#dedad2;--bg:#faf8f4;--card:#fff;--hot:#b3261e}
@media (prefers-color-scheme:dark){:root{--ink:#eceae5;--soft:#a39f97;--line:#3a3833;--bg:#191816;--card:#22211e;--hot:#ff8a80}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,"Segoe UI","PingFang TC","Microsoft JhengHei",sans-serif}
header{padding:24px 28px 8px}
h1{margin:0;font-size:26px}
header p{margin:4px 0 0;color:var(--soft);font-size:14px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;padding:16px 28px 40px}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px;min-width:0}
section:has(table),section:has(.two){grid-column:1/-1}
section.warn{border-color:var(--hot)}
section.alert{grid-column:1/-1}
section.alert p{margin:0}
li.more{display:block}
summary{cursor:pointer;color:var(--soft);font-size:14px}
details ul{margin-top:4px}
h2{margin:0 0 8px;font-size:18px}
h3{margin:0 0 4px;font-size:15px;color:var(--soft)}
.n{color:var(--soft);font-weight:400;font-size:15px}
ul{list-style:none;margin:0;padding:0}
li{padding:8px 0;border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline}
li:first-child{border-top:0}
.t{flex:1 1 220px;overflow-wrap:anywhere}
.m{color:var(--soft);font-size:14px}
.none{color:var(--soft)}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:8px 28px}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%%;font-size:15px}
th,td{text-align:left;padding:8px 10px;border-top:1px solid var(--line);vertical-align:top}
th{color:var(--soft);font-weight:500;border-top:0}
button.copy{font:inherit;font-size:13px;padding:2px 10px;border:1px solid var(--line);border-radius:6px;background:transparent;color:var(--ink);cursor:pointer}
button.copy:hover{border-color:var(--ink)}
a.out{font-size:13px;color:var(--ink)}
.lights{display:flex;flex-wrap:wrap;gap:6px 14px;margin:10px 0 0;font-size:13px}
.light{color:var(--ink)}
.light::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%%;margin-right:6px;background:#3d8b5a;vertical-align:1px}
.light.off{color:var(--soft)}
.light.off::before{background:var(--line)}
section.daycard{grid-column:1/-1;border-color:var(--ink)}
section.daycard p{margin:4px 0}
details.all{grid-column:1/-1}
details.all>summary{font-size:15px;padding:6px 0}
.rest{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-top:12px}
</style></head><body>
<header><h1>%(title)s</h1><p>%(stamp)s 產生 · %(summary)s · 這頁只是照抄主檔，要改內容請改主檔再重新產生</p>%(lights)s</header>
<main data-layout="%(layout)s">
%(body)s
</main>
<script>
document.querySelectorAll('table').forEach(function(t){var w=document.createElement('div');w.className='tablewrap';t.parentNode.insertBefore(w,t);w.appendChild(t);});
document.querySelectorAll('button.copy').forEach(function(b){
  b.addEventListener('click',function(){
    var text=b.getAttribute('data-prompt'),label=b.textContent;
    function done(){b.textContent='%(copied)s';setTimeout(function(){b.textContent=label;},1500);}
    function fallback(){var a=document.createElement('textarea');a.value=text;document.body.appendChild(a);a.select();
      try{document.execCommand('copy');done();}catch(e){window.prompt('',text);}document.body.removeChild(a);}
    if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(text).then(done,fallback);}else{fallback();}
  });
});
</script>
</body></html>
"""


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser(description="Build the dashboard page from projects/*.md")
    parser.add_argument("kb", help="knowledge base folder")
    parser.add_argument("--today", help="YYYY-MM-DD; defaults to the real date")
    args = parser.parse_args()
    # The owner's own builder (dashboard/build.py, e.g. one the workshop skill had him
    # customise) wins over this stock copy, so scheduled rebuilds never wipe his sections.
    # If his builder fails, say so on stderr and build the stock page, so the page never goes
    # silently stale. The env flag stops a wrapper that calls this file from looping back.
    own = os.path.join(os.path.expanduser(args.kb), "dashboard", "build.py")
    if (os.path.isfile(own) and not os.environ.get("AC_STACK_DELEGATED")
            and not os.path.samefile(own, __file__)):
        sys.stdout.flush()
        flags = ["-I"] if sys.flags.isolated else []
        env = dict(os.environ, AC_STACK_DELEGATED="1")
        code = subprocess.call([sys.executable] + flags + [own] + sys.argv[1:], env=env)
        if code == 0:
            sys.exit(0)
        print("owner-builder-failed=%d (%s); building the stock page instead" % (code, own), file=sys.stderr)
    day = None
    if args.today:
        day = parse_date(args.today)
        if day is None:
            sys.exit("--today must be YYYY-MM-DD, got: " + args.today)
    build(args.kb, day)
