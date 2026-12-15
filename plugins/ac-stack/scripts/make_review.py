#!/usr/bin/env python3
"""Build a review page into the knowledge base.

Usage:
  python3 make_review.py ITEMS.json --kb K               # questions that need the owner's call
  python3 make_review.py --from-rules RULES.json --kb K  # the default-rules page
  python3 make_review.py --start START.json --kb K       # the one page handed over at the end of setup

START.json (the end of setup: what needs him, his day with ac-stack, what was already done):
{
  "title": "開始使用 ac-stack",            # optional
  "intro": "一句話：這頁三段怎麼看",         # optional
  "items": [ …0 to 5 items, same shape as ITEMS.json; because/card optional… ],
  "story_lead": "照你平常的習慣，接下來一天會這樣過",   # optional
  "story": [{"when": "早上 9:00", "title": "打開看板", "mode": "自動"|"說一句",
             "body": "會發生什麼", "feel": "你會感覺到的改變",
             "image": "screenshot.png (kb-relative or absolute; embedded, ≤ 2 MB)"}],   # 1 to 12
  "done": [{"what": "做了什麼", "why": "根據（可省）", "undo": "不要的話跟我說「……」"}]   # every one needs undo
}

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
import base64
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
MAX_START_ITEMS = 5
MAX_IMAGE = 2 * 1024 * 1024
IMAGE_TYPES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".gif": "gif", ".webp": "webp", ".svg": "svg+xml"}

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


def embed_image(kb, value, problems, where):
    """A story picture travels inside the page, so the page opens offline and from anywhere."""
    if not value:
        return ""
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = kb / path
    kind = IMAGE_TYPES.get(path.suffix.lower())
    if not kind or not path.is_file():
        problems.append("%s: image not found or not png/jpg/gif/webp/svg: %s" % (where, value))
        return ""
    if path.stat().st_size > MAX_IMAGE:
        problems.append("%s: image over 2 MB, shrink it first: %s" % (where, value))
        return ""
    return "data:image/%s;base64,%s" % (kind, base64.b64encode(path.read_bytes()).decode("ascii"))


def start_payload(kb, data):
    problems = []
    items = data.get("items") or []
    if items:
        problems += check_items(items, None, limit=False)
    if len(items) > MAX_START_ITEMS:
        problems.append("%d items: the start page asks at most %d. Decide the rest yourself from the evidence "
                        "and list them under done with why and undo" % (len(items), MAX_START_ITEMS))
    story = data.get("story")
    if not isinstance(story, list) or not 1 <= len(story) <= 12:
        problems.append("story needs 1 to 12 scenes of his day")
        story = []
    scenes = []
    for i, s in enumerate(story, 1):
        if not isinstance(s, dict) or not str(s.get("title") or "").strip() or not str(s.get("body") or "").strip():
            problems.append("story %d: title and body are required" % i)
            continue
        scene = {k: str(s.get(k) or "") for k in ("when", "title", "mode", "body", "feel", "image_alt")}
        scene["image"] = embed_image(kb, s.get("image"), problems, "story %d" % i)
        scenes.append(scene)
    done = data.get("done") or []
    if not isinstance(done, list):
        problems.append("done must be a list")
        done = []
    for i, d in enumerate(done, 1):
        if not isinstance(d, dict) or not str(d.get("what") or "").strip() or not str(d.get("undo") or "").strip():
            problems.append("done %d: what and undo are required (everything done for him must be undoable)" % i)
    if problems:
        fail(problems)
    return {
        "kind": "start",
        "title": data.get("title") or "開始使用 ac-stack",
        "subtitle": "%d 題要你拍板" % len(items) if items else "沒有要你拍板的事",
        "intro": data.get("intro") or "",
        "items": items,
        "story_title": data.get("story_title") or "你的一天",
        "story_lead": data.get("story_lead") or "",
        "story": scenes,
        "done": [{k: str(d.get(k) or "") for k in ("what", "why", "undo")} for d in done],
    }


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
    ap.add_argument("--start", dest="start_json")
    ap.add_argument("--kb", required=True)
    a = ap.parse_args()

    kb = Path(a.kb).expanduser().resolve()
    if not (kb / MARKER).is_file():
        fail(["not an ac-stack knowledge base: %s" % kb])
    if sum(bool(x) for x in (a.items_json, a.rules_json, a.start_json)) != 1:
        fail(["give one of ITEMS.json, --from-rules RULES.json or --start START.json"])

    if a.start_json:
        data = load_json(a.start_json)
        if not isinstance(data, dict):
            fail(["START.json must be an object"])
        write_page(kb, "start", start_payload(kb, data))
        return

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
