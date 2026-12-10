#!/usr/bin/env python3
"""Build a review page into the knowledge base.

Usage:
  python3 make_review.py ITEMS.json --kb K               # questions that need the owner's call
  python3 make_review.py --from-rules RULES.json --kb K  # the default-rules page

ITEMS.json:
{
  "topic": "client-reply",                 # short, letters/digits/hyphens
  "title": "回覆加做影片的詢問",
  "subtitle": "4 題待你拍板",               # optional
  "intro": "已照辦 2 項：……",               # optional
  "items": [
    {"id": "r01", "title": "一句話主張", "why": "兩邊的取捨", "rec": "採納",
     "because": "用「你」寫的一句白話：這題碰到你在意的什麼",
     "card": [{"section": "§2 核心特質", "quote": "系統卡裡的原句（逐字，不顯示，只比對）"}],
     "judge": {"verdict": "precedent"|"new", "decision": "…", "source": "…"}}
  ]
}

Rules for ITEMS.json (the rules page is exempt from the last two):
  * 1 to 7 items, unique ids, rec is 採納 or 不採納, title and why are required;
  * at most 7 items: filter first, send only what needs the owner;
  * once <kb>/_system/taste/system-card.md exists, every item needs `because` and at least
    one `card` entry whose quote appears word for word in the card.

RULES.json: {"version": "2026.12", "rules": [{"id","title","text","why","rec","tier"}, …]}.
The rule list is embedded in the page so apply_rules.py can read it back from the review_id.

Writes only <kb>/_system/taste/reviews/<review_id>.html and prints that path as the last line.
Text travels as JSON data (with "<" escaped), never pasted into the page's code, so quotes,
line breaks or tags in the content cannot break the page. The page needs no network.
Standard library only.
"""
import argparse
import datetime as dt
import json
import re
import sys
import uuid
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "assets" / "review-template.html"
MARKER = Path("_system") / "ac-stack.json"
CARD = Path("_system") / "taste" / "system-card.md"
REVIEWS = Path("_system") / "taste" / "reviews"
OPTIONS = ("採納", "不採納")
MAX_ITEMS = 7

RULES_INTRO = ("這些是預設規則。每條都已經標好建議（採納或不採納），不標記就照建議；"
               "跟建議不同的才需要點選。採納的規則會寫進你知識庫裡的 _system/rules.md，"
               "那是你自己的檔案，之後隨時可以改、可以刪，也可以加你自己的規則。")


def fail(problems):
    print("cannot build page:\n- " + "\n- ".join(problems), file=sys.stderr)
    sys.exit(2)


def load_json(path):
    try:
        return json.loads(Path(path).expanduser().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        fail(["cannot read %s: %s" % (path, error)])


def check_items(items, card_text, limit=True):
    problems = []
    if not isinstance(items, list) or not items:
        return ["items is empty"]
    ids = [it.get("id") if isinstance(it, dict) else None for it in items]
    if not all(ids) or len(set(ids)) != len(ids):
        problems.append("every item needs a unique id")
    for it in items:
        if not isinstance(it, dict):
            problems.append("every item must be an object")
            continue
        if it.get("rec") not in OPTIONS:
            problems.append("%s: rec must be 採納 or 不採納" % it.get("id"))
        if not str(it.get("title") or "").strip() or not str(it.get("why") or "").strip():
            problems.append("%s: title and why are required" % it.get("id"))
    if limit and len(items) > MAX_ITEMS:
        problems.append("%d items: send at most %d. Do the checkable, reversible ones yourself and list them "
                        "as done; send only what needs the owner's judgement" % (len(items), MAX_ITEMS))
    if card_text is not None:
        for it in items:
            if not isinstance(it, dict):
                continue
            if not str(it.get("because") or "").strip():
                problems.append("%s: add because: one plain sentence, addressed to 你, on why this needs them"
                                % it.get("id"))
            cards = it.get("card")
            if not isinstance(cards, list) or not cards:
                problems.append("%s: add card: which line of the system card this item touches" % it.get("id"))
                continue
            for c in cards:
                c = c if isinstance(c, dict) else {}
                q = str(c.get("quote") or "").replace("**", "")
                if not q or not c.get("section"):
                    problems.append("%s: each card entry needs section and quote" % it.get("id"))
                elif q not in card_text:
                    problems.append("%s: quote not found word for word in the system card: %s" % (it.get("id"), q))
    return problems


def rules_to_items(rules):
    items = []
    for r in rules:
        if not isinstance(r, dict):
            continue
        why = str(r.get("text") or "").strip()
        if str(r.get("why") or "").strip():
            why += "\n為什麼：" + str(r["why"]).strip()
        items.append({"id": r.get("id"), "title": r.get("title"), "why": why, "rec": r.get("rec")})
    return items


def write_page(kb, topic, payload):
    now = dt.datetime.now()
    topic = re.sub(r"[^A-Za-z0-9-]+", "-", str(topic or "review")).strip("-") or "review"
    review_id = "%s-%s-%s-%s" % (now.strftime("%Y-%m-%d"), topic, now.strftime("%H%M%S"), uuid.uuid4().hex[:6])
    payload = dict(payload, review_id=review_id)
    blob = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__REVIEW_DATA__", blob, 1)
    out_dir = kb / REVIEWS
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ("%s.html" % review_id)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print(out)


def main():
    ap = argparse.ArgumentParser(description="Build a review page into the knowledge base")
    ap.add_argument("items_json", nargs="?")
    ap.add_argument("--from-rules", dest="rules_json")
    ap.add_argument("--kb", required=True)
    a = ap.parse_args()

    kb = Path(a.kb).expanduser().resolve()
    if not (kb / MARKER).is_file():
        fail(["not an ac-stack knowledge base: %s" % kb])
    if bool(a.items_json) == bool(a.rules_json):
        fail(["give either ITEMS.json or --from-rules RULES.json"])

    if a.rules_json:
        data = load_json(a.rules_json)
        rules = data.get("rules") if isinstance(data, dict) else None
        items = rules_to_items(rules or [])
        problems = check_items(items, None, limit=False)
        if problems:
            fail(problems)
        write_page(kb, "default-rules", {
            "kind": "rules",
            "title": data.get("title") or "預設規則",
            "subtitle": "%d 條預設規則，版本 %s" % (len(items), data.get("version", "")),
            "intro": RULES_INTRO,
            "items": items,
            "rules_version": data.get("version", ""),
            "rules": [r for r in rules if isinstance(r, dict)],
        })
        return

    data = load_json(a.items_json)
    if not isinstance(data, dict):
        fail(["ITEMS.json must be an object with an items list"])
    items = data.get("items") or []
    card = kb / CARD
    card_text = card.read_text(encoding="utf-8").replace("**", "") if card.is_file() else None
    problems = check_items(items, card_text)
    if problems:
        fail(problems)
    write_page(kb, data.get("topic"), {
        "kind": "review",
        "title": data.get("title") or data.get("topic") or "審閱",
        "subtitle": data.get("subtitle") or "%d 題待你拍板" % len(items),
        "intro": data.get("intro") or "",
        "items": items,
    })


if __name__ == "__main__":
    main()
