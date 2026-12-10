"""SPEC D2 (read the knowledge base without asking every time): with the owner's consent, setup adds the knowledge base folder to permissions.additionalDirectories in his user settings; every other setting stays as it was, adding twice is adding once, and remove takes back only that entry."""
import json
import os
import unittest
from _support import SpecTestCase

OWN = {
    "permissions": {"allow": ["Bash(git status)"], "additionalDirectories": ["/srv/notes"]},
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "~/.claude/hooks/mine.sh"}]}]},
    "model": "sonnet",
}


class KbAccess(SpecTestCase):
    needs = ("kb_access.py", "kb_init.py")

    def settings(self, data=None, raw=None):
        path = self.tmp() / ".claude" / "settings.json"
        if raw is not None:
            self.write(path, raw)
        elif data is not None:
            self.write(path, json.dumps(data, ensure_ascii=False, indent=2))
        return path

    def access(self, action, settings, kb):
        return self.run_script("kb_access.py", action, "--settings", settings, "--kb", kb)

    def dirs(self, settings):
        return json.loads(settings.read_text(encoding="utf-8")).get("permissions", {}).get("additionalDirectories", [])

    def test_add_puts_the_resolved_folder_in_and_keeps_every_other_setting(self):
        kb = self.new_kb()
        s = self.settings(OWN)
        self.ok(self.access("add", s, kb))
        now = json.loads(s.read_text(encoding="utf-8"))
        self.assertEqual(now["hooks"], OWN["hooks"])
        self.assertEqual(now["model"], "sonnet")
        self.assertEqual(now["permissions"]["allow"], OWN["permissions"]["allow"])
        self.assertEqual(now["permissions"]["additionalDirectories"], ["/srv/notes", os.path.realpath(str(kb))])

    def test_adding_twice_is_adding_once(self):
        kb = self.new_kb()
        s = self.settings(OWN)
        self.ok(self.access("add", s, kb))
        once = s.read_bytes()
        self.assertIn("already-present", self.ok(self.access("add", s, kb)).out)
        self.assertEqual(s.read_bytes(), once)

    def test_a_missing_settings_file_is_created_with_only_that_entry(self):
        kb = self.new_kb()
        s = self.settings()
        self.ok(self.access("add", s, kb))
        self.assertEqual(json.loads(s.read_text(encoding="utf-8")),
                         {"permissions": {"additionalDirectories": [os.path.realpath(str(kb))]}})

    def test_remove_takes_back_only_its_entry(self):
        kb = self.new_kb()
        s = self.settings(OWN)
        self.ok(self.access("add", s, kb))
        self.ok(self.access("remove", s, kb))
        self.assertEqual(json.loads(s.read_text(encoding="utf-8")), OWN)

    def test_remove_on_a_file_it_created_leaves_no_empty_permissions_behind(self):
        kb = self.new_kb()
        s = self.settings()
        self.ok(self.access("add", s, kb))
        self.ok(self.access("remove", s, kb))
        self.assertEqual(json.loads(s.read_text(encoding="utf-8")), {})

    def test_preview_and_status_write_nothing(self):
        kb = self.new_kb()
        s = self.settings(OWN)
        before = s.read_bytes()
        self.assertIn("will-add", self.ok(self.access("preview", s, kb)).out)
        self.assertFalse(json.loads(self.ok(self.access("status", s, kb)).out)["present"])
        self.assertEqual(s.read_bytes(), before)
        missing = self.settings()
        self.ok(self.access("preview", missing, kb))
        self.assertFalse(missing.exists())

    def test_a_folder_that_is_not_a_knowledge_base_is_refused(self):
        s = self.settings(OWN)
        before = s.read_bytes()
        r = self.access("add", s, self.tmp())
        self.assertEqual(r.code, 2)
        self.assertEqual(s.read_bytes(), before)

    def test_a_settings_file_it_cannot_safely_rewrite_is_left_untouched(self):
        kb = self.new_kb()
        for raw in ("{not json", "[1, 2]", '{"permissions": []}', '{"permissions": {"additionalDirectories": "x"}}'):
            s = self.settings(raw=raw)
            r = self.access("add", s, kb)
            self.assertEqual(r.code, 2, raw)
            self.assertEqual(s.read_text(encoding="utf-8"), raw)


if __name__ == "__main__":
    unittest.main(verbosity=2)
