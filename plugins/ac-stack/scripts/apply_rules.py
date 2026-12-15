#!/usr/bin/env python3
"""Write the owner's rulings from a default-rules review page into the knowledge base.

Usage:
  python3 apply_rules.py --kb K --reply REPLY.txt

REPLY.txt is the text the review page copies (first line: 審閱回覆｜標題｜review_id).
The review_id finds the page in <kb>/_system/taste/reviews/; the rule list embedded in
that page says which rule each number (01, 02, …) is and what was recommended.

Reply sections (same format as the 11/28 review page):
  NN 標題 — 採納|採納但有例外|不採納[｜意見]   the owner chose          -> by "user"
  明確同意建議：NN NN                           agreed with the default -> by "user"
  只寫了意見、沒選採不採納（請先問我）：        a comment, no choice    -> pending, listed in "ask"
  沒有逐題選、照建議：NN NN                     untouched               -> by "default"
A rule may be named by its number on the page or its id (R-25); list bullets and blank lines
inside a section are fine. A rule both chosen and asked about counts as asked. Numbered lines it
could not read are printed back under "ignored" (those rules fall to the recommendation).
A rule the owner decided before is never overridden by a later default.

Writes only:
  <kb>/_system/rules.md          only between <!-- ac-stack:rules:start --> and :end
  <kb>/_system/rules-state.json  every rule's decision and who made it
Prints JSON: review_id, adopted, declined, ask. Exit 2 when the reply does not belong to a
rules page in this knowledge base (nothing is written). Applying the same reply twice
changes nothing. Standard library only.
"""
import argparse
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
REVIEWS = Path("_system") / "taste" / "reviews"
RULES_MD = Path("_system") / "rules.md"
STATE = Path("_system") / "rules-state.json"
START, END = "<!-- ac-stack:rules:start -->", "<!-- ac-stack:rules:end -->"
CHOICES = ("採納但有例外", "不採納", "採納")
DATA_RE = re.compile(r'<script id="review-data" type="application/json">(.*?)</script>', re.S)

HEADER = """# 我採納的規則

標記區塊裡的內容由 ac-stack 依你在審閱頁的裁決產生，重新裁決時會更新；
區塊外是你自己的地方，可以自由加規則或註解，ac-stack 不會動。

"""


def fail(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def read_page(kb, review_id):
    if not re.fullmatch(r"[A-Za-z0-9-]+", review_id or ""):
        fail("the reply's first line has no valid review id")
    page = kb / REVIEWS / ("%s.html" % review_id)
    if not page.is_file():
        fail("no review page %s in this knowledge base; was this reply meant for another page?" % review_id)
    m = DATA_RE.search(page.read_text(encoding="utf-8"))
    try:
        data = json.loads(m.group(1)) if m else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("kind") != "rules" or not isinstance(data.get("rules"), list):
        fail("%s is not a default-rules page; only rules pages can be applied here" % review_id)
    return data


def numbers(text):
    """Page numbers (01) or rule ids (R-25) in a list line."""
    return re.findall(r"R-\d{2,}|(?<![\d-])\d{2}(?!\d)", text)


def parse_reply(text):
    lines = text.replace("\r\n", "\n").split("\n")
    first = lines[0].strip() if lines else ""
    parts = first.split("｜")
    if len(parts) < 3 or parts[0] != "審閱回覆":
        fail("the reply must start with 審閱回覆｜標題｜review_id")
    review_id = parts[-1].strip()
    chosen, agreed, ask, untouched, ignored = {}, [], {}, [], []
    mode = None
    for raw in lines[1:]:
        line = re.sub(r"^[-*•]\s*", "", raw.strip())
        if not line:
            continue  # a blank line inside a section does not end it; the next heading does
        if line.startswith("明確同意建議："):
            agreed += numbers(line.split("：", 1)[1])
            mode = None
            continue
        if line.startswith("沒有逐題選、照建議："):
            untouched += numbers(line.split("：", 1)[1])
            mode = None
            continue
        if line.startswith("只寫了意見、沒選採不採納"):
            mode = "ask"
            continue
        m = re.match(r"^(\d{2}|R-\d{2,})(?=\s|$|｜|:|：)", line)
        if not m:
            if re.match(r"^(\d|R-\d)", line):
                ignored.append(line)
            continue  # prose between lines neither ends nor starts a section; only headings do
        n = m.group(1)
        if " — " in line:
            tail = line.rsplit(" — ", 1)[1]
            choice, _, note = tail.partition("｜")
            if choice.strip() in CHOICES:
                chosen[n] = (choice.strip(), note.strip())
                continue
        if mode == "ask":
            rest = line[m.end():]
            sep = next((c for c in ("｜", "：", ":") if c in rest), None)
            ask[n] = rest.split(sep, 1)[1].strip() if sep else ""
            continue
        ignored.append(line)
    return review_id, chosen, agreed, ask, untouched, ignored


def load_state(kb):
    path = kb / STATE
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("rules"), dict):
                return data
        except ValueError:
            pass
    return {"schema": 1, "rules": {}}


def render_block(state):
    out = [START]
    adopted = [(rid, r) for rid, r in state["rules"].items() if r.get("decision") == "adopted"]
    if not adopted:
        out.append("（目前沒有採納的規則）")
    for rid, r in adopted:
        out.append("- **%s**：%s（%s）" % (r.get("title", ""), r.get("text", ""), rid))
        if r.get("exception"):
            out.append("  - 例外：%s" % r["exception"])
    out.append(END)
    return "\n".join(out)


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description="Apply default-rule rulings to the knowledge base")
    ap.add_argument("--kb", required=True)
    ap.add_argument("--reply", required=True)
    a = ap.parse_args()

    kb = Path(a.kb).expanduser().resolve()
    if not (kb / MARKER).is_file():
        fail("not an ac-stack knowledge base: %s" % kb)
    try:
        reply = Path(a.reply).expanduser().read_text(encoding="utf-8-sig")
    except OSError as error:
        fail("cannot read the reply: %s" % error)
    review_id, chosen, agreed, ask, untouched, ignored = parse_reply(reply)
    page = read_page(kb, review_id)
    rules = [r for r in page["rules"] if isinstance(r, dict) and r.get("id")]
    by_number = {"%02d" % (i + 1): r for i, r in enumerate(rules)}
    number_of = {r["id"]: n for n, r in by_number.items()}
    # a line may name the rule by its id (R-25) instead of its number on the page
    chosen = {number_of.get(k, k): v for k, v in chosen.items()}
    ask = {number_of.get(k, k): v for k, v in ask.items()}
    agreed = [number_of.get(k, k) for k in agreed]
    untouched = [number_of.get(k, k) for k in untouched]
    for n in ask:  # asked back wins: a rule both chosen and asked about is not decided yet
        chosen.pop(n, None)

    state = load_state(kb)
    to_ask = []
    for n, rule in by_number.items():
        rid = rule["id"]
        old = state["rules"].get(rid, {})
        entry = {"title": rule.get("title", ""), "text": rule.get("text", ""), "rec": rule.get("rec", ""),
                 "tier": rule.get("tier", ""), "version": page.get("rules_version", "")}
        default = "adopted" if rule.get("rec") == "採納" else "declined"
        if n in chosen:
            choice, note = chosen[n]
            entry.update(decision="declined" if choice == "不採納" else "adopted", by="user",
                         exception=note if choice == "採納但有例外" else "", note=note if choice != "採納但有例外" else "")
        elif n in agreed:
            entry.update(decision=default, by="user", exception="", note="")
        elif n in ask:
            to_ask.append(rid)
            if old.get("by") == "user":
                entry.update({k: old.get(k, "") for k in ("decision", "by", "exception", "note")})
            else:
                entry.update(decision="pending", by="", exception="", note=ask[n])
        else:  # untouched, or not mentioned at all: the recommendation, unless the owner chose before
            if old.get("by") == "user":
                entry.update({k: old.get(k, "") for k in ("decision", "by", "exception", "note")})
            else:
                entry.update(decision=default, by="default", exception="", note="")
        # which page the current decision came from; a kept earlier choice keeps its page
        decided_here = n in chosen or n in agreed or old.get("by") != "user"
        entry["review_id"] = review_id if decided_here else old.get("review_id", review_id)
        state["rules"][rid] = entry

    state_text = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    md_path = kb / RULES_MD
    block = render_block(state)
    if md_path.is_file():
        text = md_path.read_text(encoding="utf-8")
        s, e = text.find(START), text.find(END)
        if s != -1 and e > s:
            text = text[:s] + block + text[e + len(END):]
        else:
            text = text + ("" if text.endswith("\n") or not text else "\n") + "\n" + block + "\n"
    else:
        text = HEADER + block + "\n"
    write_text(kb / STATE, state_text)
    write_text(md_path, text)

    print(json.dumps({
        "review_id": review_id,
        "adopted": [rid for rid, r in state["rules"].items() if r.get("decision") == "adopted"],
        "declined": [rid for rid, r in state["rules"].items() if r.get("decision") == "declined"],
        "ask": to_ask,
        "ignored": ignored,
        "file": str(md_path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
