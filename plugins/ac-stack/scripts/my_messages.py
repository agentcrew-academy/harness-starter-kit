#!/usr/bin/env python3
"""Extract only the messages the person typed themselves from AI chat logs.

Sources:
  - Claude Code / desktop Code tab: <config dir>/projects/**/*.jsonl
    (config dir = $CLAUDE_CONFIG_DIR or ~/.claude; override with --root)
  - claude.ai export: conversations.json (chat_messages, sender == "human")
  - ChatGPT export: conversations.json (visible branch only, author.role == "user")
  - Codex CLI: ~/.codex/sessions/**/rollout-*.jsonl (interactive sessions only)
  - Antigravity CLI (agy): ~/.gemini/antigravity-cli/history.jsonl (lines you typed)
  - Gemini web app: Google Takeout "My Activity > Gemini Apps" (MyActivity.json or .html)

Skips text the person did not write: subagent/sidechain turns, headless
(claude -p / scheduled) sessions, tool results, skill bodies, slash-command
wrappers, system notifications. Prompts an agent typed into an interactive
window cannot be told apart here; the model reading the output judges voice.

Usage:
  python3 my_messages.py --claude-code [--since 2026-10-01] [--out FILE]
  python3 my_messages.py --export a/conversations.json [--export b/conversations.json]
  python3 my_messages.py --codex | --antigravity
  python3 my_messages.py --gemini-export "Takeout/My Activity/Gemini Apps/MyActivity.json"
  --max-chars 300000   keep newest first up to this size

Standard library only. Read-only: never modifies the source logs.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

# Windows pipes default to the ANSI code page (cp1252, cp950...), which cannot print every
# character in Chinese text; Claude Code reads UTF-8. Speak UTF-8 on every platform.
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# wrappers Claude Code puts into user turns; anything else starting with "<" is kept
WRAPPER_PREFIXES = (
    "<command-name>", "<command-message>", "<command-args>", "<local-command",
    "<system-reminder>", "<task-notification>", "<user-prompt-submit-hook>",
    "<bash-input>", "<bash-stdout>", "<bash-stderr>",
    "Base directory for this skill", "[SYSTEM NOTIFICATION", "Caveat:",
    "This session is being continued", "[Request interrupted",
)
LOCAL_TZ = dt.datetime.now().astimezone().tzinfo
stats = {"files": 0, "bad_rows": 0, "skipped_long": 0, "skipped_branchy": 0, "skipped_range": 0}


def keep(text):
    t = (text or "").strip()
    return bool(t) and not t.startswith(WRAPPER_PREFIXES)


def to_dt(value):
    """Parse ISO string or unix seconds to an aware datetime; None if unusable."""
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)):
            d = dt.datetime.fromtimestamp(value, dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except (ValueError, OSError, OverflowError, TypeError):
        return None


def text_of(blocks):
    out = []
    for c in blocks or []:
        if isinstance(c, dict) and c.get("type", "text") == "text" and isinstance(c.get("text"), str):
            out.append(c["text"])
    return "\n".join(out)


def from_claude_code(root):
    for path in sorted(Path(root).expanduser().glob("**/*.jsonl")):
        if "subagents" in path.parts:
            continue
        stats["files"] += 1
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    stats["bad_rows"] += 1
                    continue
                if not isinstance(row, dict) or row.get("type") != "user":
                    continue
                if row.get("isSidechain") or row.get("isMeta"):
                    continue
                # headless runs (claude -p, scheduled jobs) were written by a program
                if str(row.get("entrypoint", "")).startswith("sdk"):
                    continue
                content = (row.get("message") or {}).get("content")
                if isinstance(content, list):
                    if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                        continue
                    content = text_of(content)
                if isinstance(content, str) and keep(content):
                    key = row.get("uuid") or f"{path}:{row.get('timestamp')}"
                    yield key, to_dt(row.get("timestamp")), path.parent.name, content.strip()


def chatgpt_visible_nodes(mapping, current):
    seen = set()
    node_id = current
    while node_id and node_id in mapping and node_id not in seen:
        seen.add(node_id)
        yield mapping[node_id] or {}
        node_id = (mapping[node_id] or {}).get("parent")


def from_export(file):
    stats["files"] += 1
    data = json.loads(Path(file).expanduser().read_text(encoding="utf-8-sig", errors="replace"))
    if not isinstance(data, list):
        raise SystemExit(f"{file}: not a conversations.json export (expected a list)")
    for conv in data:
        if not isinstance(conv, dict):
            stats["bad_rows"] += 1
            continue
        title = conv.get("title") or conv.get("name") or "(untitled)"
        if "chat_messages" in conv:  # claude.ai
            for m in conv.get("chat_messages") or []:
                if not isinstance(m, dict) or m.get("sender") != "human":
                    continue
                text = m.get("text") if isinstance(m.get("text"), str) else ""
                if not text.strip():
                    text = text_of(m.get("content"))
                if keep(text):
                    yield m.get("uuid") or id(m), to_dt(m.get("created_at")), title, text.strip()
        elif isinstance(conv.get("mapping"), dict):  # ChatGPT
            mapping = conv["mapping"]
            if conv.get("current_node") in mapping:
                nodes = chatgpt_visible_nodes(mapping, conv["current_node"])
            elif all(len((n or {}).get("children") or []) <= 1 for n in mapping.values()):
                nodes = mapping.values()  # no edits anywhere: a single line, safe to read all
            else:
                stats["skipped_branchy"] += 1  # edited messages but no final branch: do not mix versions
                continue
            for node in nodes:
                m = (node or {}).get("message") or {}
                if ((m.get("author") or {}).get("role")) != "user":
                    continue
                if (m.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
                    continue
                parts = (m.get("content") or {}).get("parts") or []
                text = "\n".join(p for p in parts if isinstance(p, str))
                if keep(text):
                    yield m.get("id") or id(m), to_dt(m.get("create_time")), title, text.strip()

# text Codex injects into user turns (context, instructions, hooks, skill bodies)
CODEX_WRAPPER_PREFIXES = (
    "<environment_context>", "# AGENTS.md instructions", "<user_instructions>",
    "<hook_prompt", "<skill>", "<image", "</image>", "<turn_aborted>", "<permissions",
    "<guardian", "<subagent_notification>", "<user_action>",
) + WRAPPER_PREFIXES


def from_codex(root):
    """Codex CLI rollout files. Keeps role=user messages of interactive sessions only:
    source == "cli" (or any plain string except "exec"); skips headless `codex exec`
    runs and subagent/guardian sessions (source is an object)."""
    root = Path(root).expanduser()
    files = sorted(root.glob("**/*.jsonl"))
    archived = root.parent / "archived_sessions"
    if root.name == "sessions" and archived.is_dir():
        files += sorted(archived.glob("**/*.jsonl"))
    for path in files:
        try:
            rows = []
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        stats["bad_rows"] += 1
        except OSError:
            continue
        meta = next((r.get("payload") for r in rows if isinstance(r, dict) and r.get("type") == "session_meta"), None)
        meta = meta if isinstance(meta, dict) else {}
        source = meta.get("source")
        if not isinstance(source, str) or source == "exec" or meta.get("thread_source") in ("guardian_review", "subagent"):
            continue
        stats["files"] += 1
        for i, row in enumerate(rows):
            p = row.get("payload") if isinstance(row, dict) else None
            if not (isinstance(p, dict) and row.get("type") == "response_item"
                    and p.get("type") == "message" and p.get("role") == "user"):
                continue
            for j, c in enumerate(p.get("content") or []):
                if not (isinstance(c, dict) and c.get("type") == "input_text"):
                    continue
                t = (c.get("text") or "").strip()
                if t and not t.startswith(CODEX_WRAPPER_PREFIXES):
                    yield f"{path.name}:{i}:{j}", to_dt(row.get("timestamp")), path.parent.name, t


def from_antigravity(root):
    """Antigravity CLI (agy) history.jsonl: one line per thing typed at the prompt.
    Lines tagged type slash_command or shell are commands, not writing: skipped."""
    root = Path(root).expanduser()
    path = root / "history.jsonl" if root.is_dir() else root
    if not path.is_file():
        raise SystemExit(f"no Antigravity CLI history at {path}")
    stats["files"] += 1
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh):
            try:
                row = json.loads(line)
            except ValueError:
                stats["bad_rows"] += 1
                continue
            if not isinstance(row, dict) or row.get("type") in ("slash_command", "shell"):
                continue
            text = row.get("display")
            if isinstance(text, str) and keep(text):
                ts = row.get("timestamp")  # milliseconds
                ts = ts / 1000 if isinstance(ts, (int, float)) else ts
                yield f"agy:{n}", to_dt(ts), str(row.get("workspace") or "antigravity"), text.strip()


# Takeout titles an activity "<verb> <your text>"; the verb follows the account language.
# English is documented by public samples; the others are best guesses.
GEMINI_PROMPT_PREFIXES = (
    "Prompted ", "已提示：", "已提示:", "提示：", "已發出提示：", "已发起提示：", "已发出提示：",
    "プロンプト：", "프롬프트:", "Eingegebener Prompt:", "Prompt:", "Prompt envoyé :",
    "Preguntaste:", "Solicitaste:",
)
DATE_LINE = re.compile(r"(19|20)\d\d.*\d{1,2}:\d\d|\d{1,2}:\d\d.*(19|20)\d\d")


def strip_prompt_prefix(title):
    for pre in GEMINI_PROMPT_PREFIXES:
        if title.startswith(pre):
            return title[len(pre):].strip()
    return None


class _ActivityHTML(HTMLParser):
    """Collect, per Takeout outer-cell, the lines (split at <br>) of its first body-1 content cell."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells, self._cur, self._depth, self._div_stack = [], None, 0, []

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class", "") or ""
        if tag == "div":
            is_body = "content-cell" in cls and "mdl-typography--body-1" in cls and "mdl-typography--text-right" not in cls
            if "outer-cell" in cls:
                self._cur = None
            if self._cur is None and is_body and self._div_stack is not None:
                self._cur = [""]
                self.cells.append(self._cur)
                self._div_stack = [True]
            elif self._cur is not None:
                self._div_stack.append(False)
        elif tag == "br" and self._cur is not None:
            self._cur.append("")

    def handle_endtag(self, tag):
        if tag == "div" and self._cur is not None and self._div_stack:
            if self._div_stack.pop():
                self._cur = None
                self._div_stack = []

    def handle_data(self, data):
        if self._cur is not None:
            self._cur[-1] += data


def _gemini_html_rows(text):
    parser = _ActivityHTML()
    parser.feed(text)
    for lines in parser.cells:
        lines = [l.replace("\xa0", " ").strip() for l in lines]
        for i, line in enumerate(lines):
            prompt = strip_prompt_prefix(line)
            if prompt is None:
                continue
            body = [prompt] if prompt else []
            when = None
            for nxt in lines[i + 1:]:
                if DATE_LINE.search(nxt):  # first date-looking line ends the prompt
                    when = nxt
                    break
                body.append(nxt)
            yield "\n".join(b for b in body if b), when
            break
        else:
            stats["skipped_not_prompt"] = stats.get("skipped_not_prompt", 0) + 1


def parse_activity_time(value):
    d = to_dt(value) if isinstance(value, (int, float)) or (isinstance(value, str) and re.match(r"\d{4}-\d\d-\d\d", value)) else None
    if d or not isinstance(value, str):
        return d
    cleaned = re.sub(r"\s*(GMT|UTC)([+-]\d{1,2}(:\d\d)?)?$", "", value.replace("\u202f", " ")).strip()
    for fmt in ("%b %d, %Y, %I:%M:%S %p", "%b %d, %Y, %H:%M:%S", "%d %b %Y, %H:%M:%S", "%Y/%m/%d %H:%M:%S",
                "%Y年%m月%d日 %H:%M:%S", "%Y年%m月%d日 %p%I:%M:%S"):
        try:
            return dt.datetime.strptime(cleaned, fmt).replace(tzinfo=LOCAL_TZ)
        except ValueError:
            continue
    return None


def from_gemini_export(file):
    path = Path(file).expanduser()
    if path.is_dir():
        found = sorted(path.glob("**/Gemini Apps/MyActivity.*")) or sorted(path.glob("**/MyActivity.*"))
        if not found:
            raise SystemExit(f"no MyActivity.json/.html under {path}")
        for f in found:
            yield from from_gemini_export(f)
        return
    stats["files"] += 1
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        if not isinstance(data, list):
            raise SystemExit(f"{file}: not a MyActivity.json export (expected a list)")
        for n, item in enumerate(data):
            if not isinstance(item, dict):
                stats["bad_rows"] += 1
                continue
            if "Gemini" not in str(item.get("header", "Gemini")):
                continue
            prompt = strip_prompt_prefix(str(item.get("title") or ""))
            if not prompt:
                stats["skipped_not_prompt"] = stats.get("skipped_not_prompt", 0) + 1
                continue
            if keep(prompt):
                yield f"{path.name}:{n}", to_dt(item.get("time")), "Gemini", prompt
    else:
        for n, (prompt, when) in enumerate(_gemini_html_rows(raw)):
            if keep(prompt):
                yield f"{path.name}:{n}", parse_activity_time(when), "Gemini", prompt


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--claude-code", action="store_true")
    src.add_argument("--export", action="append", help="conversations.json; repeat for split exports")
    src.add_argument("--codex", action="store_true", help="local Codex CLI sessions")
    src.add_argument("--antigravity", action="store_true", help="local Antigravity CLI (agy) history")
    src.add_argument("--gemini-export", action="append",
                     help="Takeout MyActivity.json/.html (or the Takeout folder); repeat for several")
    ap.add_argument("--root", default=os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude"), "projects"))
    ap.add_argument("--codex-root", default="~/.codex/sessions")
    ap.add_argument("--antigravity-root", default="~/.gemini/antigravity-cli")
    ap.add_argument("--since", help="YYYY-MM-DD, local date")
    ap.add_argument("--skip", action="append", default=[],
                    help="YYYY-MM-DD:YYYY-MM-DD local dates to leave out (inclusive); repeatable")
    ap.add_argument("--out")
    ap.add_argument("--max-chars", type=int, default=300000)
    a = ap.parse_args()

    since = None
    if a.since:
        try:
            since = dt.datetime.strptime(a.since, "%Y-%m-%d").date()
        except ValueError:
            raise SystemExit(f"--since must look like 2026-10-01, got {a.since!r}")
    skips = []
    for rng in a.skip:
        try:
            lo, hi = (dt.datetime.strptime(x.strip(), "%Y-%m-%d").date() for x in rng.split(":"))
        except ValueError:
            raise SystemExit(f"--skip must look like 2026-10-01:2026-10-15, got {rng!r}")
        skips.append((min(lo, hi), max(lo, hi)))

    if a.claude_code:
        root = Path(a.root).expanduser()
        if not root.is_dir():
            raise SystemExit(f"no Claude Code history folder at {root}")
        rows = list(from_claude_code(root))
    elif a.codex:
        if not Path(a.codex_root).expanduser().is_dir():
            raise SystemExit(f"no Codex session folder at {a.codex_root}")
        rows = list(from_codex(a.codex_root))
    elif a.antigravity:
        rows = list(from_antigravity(a.antigravity_root))
    elif a.gemini_export:
        rows = []
        for f in a.gemini_export:
            if not Path(f).expanduser().exists():
                raise SystemExit(f"export not found: {f}")
            rows += list(from_gemini_export(f))
    else:
        rows = []
        for f in a.export:
            if not Path(f).expanduser().is_file():
                raise SystemExit(f"export file not found: {f}")
            rows += list(from_export(f))

    epoch = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    found = len(rows)
    def local_day(ts):
        return ts.astimezone().date()  # system zone, DST resolved per message
    if since:
        rows = [r for r in rows if r[1] and local_day(r[1]) >= since]
    if skips:
        before = len(rows)
        # undated messages cannot be proven outside a skipped range, so drop them too
        rows = [r for r in rows if r[1] and not any(lo <= local_day(r[1]) <= hi for lo, hi in skips)]
        stats["skipped_range"] = before - len(rows)
    rows.sort(key=lambda r: r[1] or epoch, reverse=True)

    out, size, seen = [], 0, set()
    for key, ts, where, text in rows:
        if key in seen:
            continue
        seen.add(key)
        day = local_day(ts) if ts else "?"
        block = f"## {day} | {where}\n{text}\n"
        if len(block) > a.max_chars // 10:  # one pasted document, not the person's voice
            stats["skipped_long"] += 1
            continue
        if size + len(block) > a.max_chars:
            stats["truncated_before"] = str(day)
            break
        out.append(block)
        size += len(block)

    summary = (f"scanned {stats['files']} file(s), found {found} messages, "
               f"kept {len(out)}" + (f" since {a.since}" if a.since else "")
               + f", skipped {stats['skipped_long']} very long, {stats['bad_rows']} unreadable rows"
               + (f", {stats['skipped_range']} in --skip ranges or undated" if stats.get("skipped_range") else "")
               + (f", {stats['skipped_not_prompt']} activity entries that are not prompts" if stats.get("skipped_not_prompt") else "")
               + (f", {stats['skipped_branchy']} conversations with unknown branch" if stats.get("skipped_branchy") else "")
               + (f"; HIT SIZE LIMIT: messages on or before {stats['truncated_before']} not read"
                  if stats.get("truncated_before") else ""))
    report = f"<!-- {summary} -->\n" + "\n".join(out)
    if a.out:
        p = Path(a.out).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(report, encoding="utf-8")
        print(f"wrote {p}: {summary}")
    else:
        sys.stdout.write(report)
        print(summary, file=sys.stderr)
    if not out:
        print("no messages kept: check the source path or the --since date", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
