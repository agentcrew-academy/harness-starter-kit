"""SPEC S1 (system card evidence comes only from what the owner typed): the log reader keeps the owner's own typed messages from each supported AI tool, drops everything a program wrote, and never modifies the logs."""
# Ported from the 11/28 workshop skill (taste-system/scripts/test_my_messages.py); fixtures are synthetic.
import json
import tempfile
import unittest
from pathlib import Path
from _support import SpecTestCase, tree_hash

_CASE = None


def run(*args):
    r = _CASE.run_script("my_messages.py", *args)
    return r.code, r.out, r.err


class _Base(SpecTestCase):
    needs = ("my_messages.py",)

    def setUp(self):
        super().setUp()
        global _CASE
        _CASE = self

def jl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def codex_session(path, source, texts, thread_source="user"):
    rows = [{"type": "session_meta", "payload": {"source": source, "thread_source": thread_source}}]
    for i, (role, text) in enumerate(texts):
        rows.append({"type": "response_item", "timestamp": f"2026-11-0{i + 1}T01:00:00Z",
                     "payload": {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}})
    jl(path, rows)


class Codex(_Base):
    def test_keeps_only_typed_text_of_interactive_sessions(self):
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "sessions"
            codex_session(s / "2026/11/01/a.jsonl", "cli", [
                ("user", "<environment_context>\n x"), ("user", "# AGENTS.md instructions for /x"),
                ("user", "CODEX-TYPED-ONE"), ("assistant", "ASSISTANT-ANSWER"),
                ("user", "<skill>\n<name>x</name>"), ("user", "#1 agree, #2 agree")])
            codex_session(s / "2026/11/01/b.jsonl", "exec", [("user", "HEADLESS")])
            codex_session(s / "2026/11/01/c.jsonl", {"subagent": {"other": "guardian"}}, [("user", "GUARDIAN")], "guardian_review")
            code, out, err = run("--codex", "--codex-root", str(s))
            self.assertEqual(code, 0, err)
            self.assertIn("CODEX-TYPED-ONE", out); self.assertIn("#1 agree", out)
            for bad in ("ASSISTANT-ANSWER", "HEADLESS", "GUARDIAN", "environment_context", "AGENTS.md", "<skill>"):
                self.assertNotIn(bad, out)
            self.assertIn("scanned 1 file", err)

    def test_newest_first(self):
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "sessions"
            codex_session(s / "a.jsonl", "cli", [("user", "OLDER-ONE"), ("user", "NEWER-ONE")])
            _, out, _ = run("--codex", "--codex-root", str(s))
            self.assertLess(out.index("NEWER-ONE"), out.index("OLDER-ONE"))


class Antigravity(_Base):
    def test_skips_commands(self):
        with tempfile.TemporaryDirectory() as d:
            jl(Path(d) / "history.jsonl", [
                {"display": "AGY-TYPED", "timestamp": 1790000000000, "workspace": "/w", "conversationId": "c"},
                {"display": "/model", "timestamp": 1790000001000, "workspace": "/w", "type": "slash_command"},
                {"display": "ls -la", "timestamp": 1790000002000, "workspace": "/w", "type": "shell"}])
            code, out, err = run("--antigravity", "--antigravity-root", d)
            self.assertEqual(code, 0, err)
            self.assertIn("AGY-TYPED", out); self.assertNotIn("/model", out); self.assertNotIn("ls -la", out)


GEMINI_HTML = """<html><body>
<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid">
<div class="header-cell mdl-cell mdl-cell--12-col"><p class="mdl-typography--title">Gemini Apps<br></p></div>
<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">Prompted GEM-HTML-ONE<br>second line<br>Nov 3, 2026, 9:15:00 AM GMT+07:00<br><p>MODEL-ANSWER-HTML</p></div>
<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div>
<div class="content-cell mdl-cell mdl-cell--12-col mdl-typography--caption"><b>Products:</b><br>Gemini Apps<br></div>
</div></div>
<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid">
<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">Used Gemini Apps<br>Nov 3, 2026, 9:16:00 AM GMT+07:00<br></div>
</div></div></body></html>"""


class Gemini(_Base):
    def test_json(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "MyActivity.json"
            f.write_text(json.dumps([
                {"header": "Gemini Apps", "title": "Prompted GEM-JSON-ONE", "time": "2026-11-02T01:00:00.000Z",
                 "products": ["Gemini Apps"], "safeHtmlItem": [{"html": "<p>MODEL-ANSWER-JSON</p>"}]},
                {"header": "Gemini Apps", "title": "已提示：GEM-ZH-ONE", "time": "2026-11-02T02:00:00Z"},
                {"header": "Gemini Apps", "title": "Used Gemini Apps", "time": "2026-11-02T03:00:00Z"}]), encoding="utf-8")
            code, out, err = run("--gemini-export", str(f))
            self.assertEqual(code, 0, err)
            self.assertIn("GEM-JSON-ONE", out); self.assertIn("GEM-ZH-ONE", out)
            self.assertNotIn("MODEL-ANSWER-JSON", out); self.assertNotIn("Used Gemini", out)
            self.assertIn("1 activity entries that are not prompts", err)

    def test_html_and_takeout_folder(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "Takeout/My Activity/Gemini Apps/MyActivity.html"
            f.parent.mkdir(parents=True)
            f.write_text(GEMINI_HTML, encoding="utf-8")
            code, out, err = run("--gemini-export", d)
            self.assertEqual(code, 0, err)
            self.assertIn("GEM-HTML-ONE\nsecond line", out)
            self.assertIn("2026-11-03", out)
            self.assertNotIn("MODEL-ANSWER-HTML", out); self.assertNotIn("Used Gemini", out)


class ClaudeCodeStillWorks(_Base):
    def test_claude_code(self):
        with tempfile.TemporaryDirectory() as d:
            jl(Path(d) / "p/s.jsonl", [
                {"type": "user", "uuid": "1", "timestamp": "2026-11-01T01:00:00Z", "message": {"content": "CC-TYPED"}},
                {"type": "user", "uuid": "2", "timestamp": "2026-11-01T01:01:00Z", "message": {"content": "<system-reminder>x"}}])
            _, out, _ = run("--claude-code", "--root", d)
            self.assertIn("CC-TYPED", out); self.assertNotIn("system-reminder", out)



class ReadOnlyAndConsentBoundaries(_Base):
    def test_reading_logs_never_changes_them(self):
        d = self.tmp()
        jl(d / "p/s.jsonl", [{"type": "user", "uuid": "1", "timestamp": "2026-11-01T01:00:00Z", "message": {"content": "CC-TYPED"}}])
        before = tree_hash(d)
        code, out, err = run("--claude-code", "--root", str(d))
        self.assertEqual(code, 0, err)
        self.assertEqual(tree_hash(d), before)

    def test_out_file_is_the_only_thing_written(self):
        d, dest = self.tmp(), self.tmp()
        jl(d / "p/s.jsonl", [{"type": "user", "uuid": "1", "timestamp": "2026-11-01T01:00:00Z", "message": {"content": "CC-TYPED"}}])
        code, out, err = run("--claude-code", "--root", str(d), "--out", str(dest / "mine.txt"))
        self.assertEqual(code, 0, err)
        self.assertEqual([p.name for p in dest.iterdir()], ["mine.txt"])
        self.assertIn("CC-TYPED", (dest / "mine.txt").read_text(encoding="utf-8"))

    def test_since_keeps_only_newer_messages(self):
        d = self.tmp()
        jl(d / "p/s.jsonl", [
            {"type": "user", "uuid": "1", "timestamp": "2026-10-01T01:00:00Z", "message": {"content": "OLD-MESSAGE"}},
            {"type": "user", "uuid": "2", "timestamp": "2026-11-20T01:00:00Z", "message": {"content": "NEW-MESSAGE"}}])
        code, out, err = run("--claude-code", "--root", str(d), "--since", "2026-11-01")
        self.assertEqual(code, 0, err)
        self.assertIn("NEW-MESSAGE", out)
        self.assertNotIn("OLD-MESSAGE", out)

    def test_headless_and_subagent_turns_are_not_the_owner(self):
        d = self.tmp()
        jl(d / "p/s.jsonl", [
            {"type": "user", "uuid": "1", "timestamp": "2026-11-01T01:00:00Z", "entrypoint": "sdk-cli", "message": {"content": "HEADLESS-PROMPT"}},
            {"type": "user", "uuid": "2", "timestamp": "2026-11-01T01:01:00Z", "isSidechain": True, "message": {"content": "SUBAGENT-PROMPT"}},
            {"type": "user", "uuid": "3", "timestamp": "2026-11-01T01:02:00Z", "message": {"content": "REALLY-TYPED"}}])
        code, out, err = run("--claude-code", "--root", str(d))
        self.assertEqual(code, 0, err)
        self.assertIn("REALLY-TYPED", out)
        self.assertNotIn("HEADLESS-PROMPT", out)
        self.assertNotIn("SUBAGENT-PROMPT", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
