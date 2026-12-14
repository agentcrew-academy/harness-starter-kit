#!/usr/bin/env python3
"""Build a one-page dashboard from the master files in a knowledge base.

Usage:  python3 build_dashboard.py <kb-folder> [--today YYYY-MM-DD]

Reads   <kb>/projects/*.md            (one master file per project)
        <kb>/dashboard/config.json    (optional, the owner's layout choices)
Writes  <kb>/dashboard/index.html     (nothing else is ever written)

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
    "tags": {"due": "期限", "who": "誰", "wait": "等", "since": "起"},
    "ai_names": ["AI", "ai", "Claude", "Codex"],
    "week_days": 7,
    "blocks": ["projects", "review", "today", "week", "waiting", "anytime"],
    "titles": {
        "review": "AI 做完，等你看",
        "today": "今天與逾期",
        "week": "這週",
        "waiting": "等回音",
        "anytime": "沒期限，可以先做",
        "projects": "每件事現在到哪",
        "stray": "沒寫在主檔待辦段的待辦",
        "unread": "看不懂的行",
    },
    "labels": {"me": "我", "ai": "AI 可以先做", "copy": "複製交辦指令", "copied": "已複製", "open": "打開成果"},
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
        for key, value in user.items():
            default = DEFAULTS.get(key)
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
    }
    section = ""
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
            continue
        if line.startswith("# "):
            continue
        check = CHECK.match(line)
        if section == cfg["todo_section"]:
            if check:
                todo = make_todo(check, project, number, cfg)
                project["todos"].append(todo)
                if todo["bad_date"] and todo["state"] != "done":
                    project["unread"].append((project["file"], number, line.strip()))
            elif BULLET.match(line):
                project["unread"].append((project["file"], number, line.strip()))
        elif check and check.group(1) == " ":
            project["stray"].append((project["file"], number, line.strip()))
        if section == cfg["now_section"] and line.strip() and not project["now"]:
            project["now"] = line.strip()
        if section == cfg["log_section"]:
            bullet = BULLET.match(line)
            if bullet:
                logs.append(bullet.group(1).strip())
    project["log"] = newest_log(logs)
    return project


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
    for root, dirs, files in os.walk(kb):
        rel = os.path.relpath(root, kb)
        top = rel.split(os.sep)[0]
        if top == "projects" or top in SKIP_DIRS:
            dirs[:] = []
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


def block(title, items, empty="目前沒有"):
    inner = "".join(items) if items else '<li class="none">%s</li>' % esc(empty)
    return '<section><h2>%s <span class="n">%d</span></h2><ul>%s</ul></section>' % (
        esc(title), len(items), inner)


def build(kb, today=None):
    kb = os.path.abspath(kb)
    cfg = load_config(kb)
    folder = os.path.join(kb, "projects")
    if not os.path.isdir(folder):
        sys.exit("no projects folder: " + folder)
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

    def waiting_items():
        out = []
        for t in waiting:
            days = "已等 %d 天" % (today - t["since"]).days if t["since"] else "沒寫從哪天開始等"
            out.append(todo_item(t, kb, cfg, today, "等 %s，%s" % (mask(t["wait"], cfg), days)))
        return out

    def anytime_html():
        mine = [todo_item(t, kb, cfg, today) for t in anytime if t["who"] not in ai_names]
        ai = [todo_item(t, kb, cfg, today) for t in anytime if t["who"] in ai_names]
        return ('<section><h2>%s <span class="n">%d</span></h2><div class="two">'
                '<div><h3>%s</h3><ul>%s</ul></div><div><h3>%s</h3><ul>%s</ul></div></div></section>') % (
            esc(titles["anytime"]), len(anytime), esc(cfg["labels"]["me"]),
            "".join(mine) or '<li class="none">目前沒有</li>', esc(cfg["labels"]["ai"]),
            "".join(ai) or '<li class="none">目前沒有</li>')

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
        "review": lambda: block(titles["review"], [todo_item(t, kb, cfg, today) for t in review]),
        "today": lambda: block(titles["today"], [todo_item(t, kb, cfg, today) for t in due_today]),
        "week": lambda: block(titles["week"], [todo_item(t, kb, cfg, today) for t in due_week]),
        "waiting": lambda: block(titles["waiting"], waiting_items()),
        "anytime": anytime_html,
        "projects": projects_html,
        "later": lambda: block(titles.get("later", "之後到期"), [todo_item(t, kb, cfg, today) for t in later]),
    }
    parts = [makers[name]() for name in cfg["blocks"] if name in makers]
    if later and "later" not in cfg["blocks"]:
        parts.append(makers["later"]())

    stray = [s for p in shown for s in p["stray"]]
    if cfg["scan_outside"]:
        stray += scan_outside(kb)
    unread = [u for p in shown for u in p["unread"]]
    for key, rows in (("stray", stray), ("unread", unread)):
        if rows:
            items = ['<li><span class="t">%s</span><span class="m">%s 第 %d 行</span></li>' % (
                esc(text), esc(name), number) for name, number, text in rows]
            parts.append('<section class="warn"><h2>%s <span class="n">%d</span></h2><ul>%s</ul></section>' % (
                esc(titles[key]), len(rows), "".join(items)))

    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    counted = len(open_todos)
    page = PAGE % {
        "title": esc(cfg["page_title"]),
        "stamp": stamp,
        "summary": "讀了 %d 個主檔 · 未完成 %d 條 · 等你看 %d 條" % (len(shown), counted, len(review)),
        "body": "\n".join(parts),
        "copied": esc(cfg["labels"]["copied"]),
    }
    out_dir = os.path.join(kb, "dashboard")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "index.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print("masters=%d open=%d review=%d stray=%d unread=%d" % (
        len(shown), counted, len(review), len(stray), len(unread)))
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
</style></head><body>
<header><h1>%(title)s</h1><p>%(stamp)s 產生 · %(summary)s · 這頁只是照抄主檔，要改內容請改主檔再重新產生</p></header>
<main>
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
