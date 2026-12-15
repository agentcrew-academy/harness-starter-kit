"""SPEC S3 (setup end state): setup is a list of facts about files, each red or green; setup is done when none is red. Turning down an edit to his own Claude files counts as settled, and the script itself never writes anything but the owner's standing choices."""
import json
from pathlib import Path
from _support import SpecTestCase, SYSTEM_CARD, tree_hash, PLUGIN

PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
DOORS = "# 決策分流\n\n## 單向門\n\n- 對外寄出\n\n## 雙向門\n\n- 改自己的筆記\n"


class SetupState(SpecTestCase):
    needs = ("setup_state.py", "kb_init.py", "snapshot.py", "make_review.py", "build_dashboard.py",
             "claude_md_pointer.py", "kb_access.py")

    def files(self):
        d = self.tmp()
        return d / "CLAUDE.md", d / "settings.json"

    def check(self, kb, *extra):
        md, st = self.files_
        r = self.run_script("setup_state.py", "check", "--kb", kb, "--claude-md", md, "--settings", st, *extra)
        return r, {i["key"]: i for i in json.loads(r.out)["items"]}

    def green(self):
        kb = self.new_kb()
        self.files_ = self.files()
        md, st = self.files_
        self.ok(self.run_script("snapshot.py", "take", "--kb", kb, "--pin", "--label", "整併前"))
        self.write(kb / "_system" / "migration.md", "# 整併紀錄\n\n沒有東西要整併。\n")
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        self.write(kb / "_system" / "doors.md", DOORS)
        rules = json.loads((PLUGIN / "rules" / "default-rules.json").read_text(encoding="utf-8"))["rules"]
        state = {"rules": {r["id"]: {"decision": "adopted", "by": "default"} for r in rules}}
        self.write(kb / "_system" / "rules-state.json", json.dumps(state))
        self.ok(self.run_script("build_dashboard.py", kb))
        self.ok(self.run_script("claude_md_pointer.py", "add", "--file", md, "--kb", kb))
        self.ok(self.run_script("kb_access.py", "add", "--settings", st, "--kb", kb))
        (kb / "shot.png").write_bytes(PNG_1PX)
        start = self.write(self.tmp() / "start.json", json.dumps({
            "story": [{"title": "早上", "body": "看板", "image": "shot.png"}],
            "done": [{"what": "建知識庫", "undo": "說「刪掉」"}]}, ensure_ascii=False))
        self.ok(self.run_script("make_review.py", "--start", start, "--kb", kb))
        self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--started", "2026-12-15"))
        return kb

    def test_fresh_knowledge_base_is_red_and_says_how_to_fix(self):
        kb = self.new_kb()
        self.files_ = self.files()
        r, items = self.check(kb)
        self.assertEqual(r.code, 1)
        for key in ("consolidate", "card", "doors", "rules", "dashboard", "pointer", "access", "start", "started"):
            self.assertFalse(items[key]["ok"], key)
            self.assertTrue(items[key]["fix"], key)

    def test_everything_in_place_is_green(self):
        kb = self.green()
        r, items = self.check(kb)
        self.assertEqual(r.code, 0, [i for i in items.values() if not i["ok"]])
        features = json.loads(r.out)["features"]
        self.assertIn("還原點", [f["name"] for f in features])

    def test_declined_edit_counts_as_settled(self):
        kb = self.green()
        md, st = self.files_
        self.ok(self.run_script("claude_md_pointer.py", "remove", "--file", md))
        r, items = self.check(kb)
        self.assertFalse(items["pointer"]["ok"])
        self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--decline", "pointer"))
        r, items = self.check(kb)
        self.assertTrue(items["pointer"]["ok"])
        self.assertEqual(r.code, 0)

    def test_doors_need_both_sides(self):
        kb = self.green()
        self.write(kb / "_system" / "doors.md", "## 單向門\n\n- 對外寄出\n\n## 雙向門\n\n")
        r, items = self.check(kb)
        self.assertFalse(items["doors"]["ok"])

    def test_undecided_rule_is_red_but_a_pending_one_is_green(self):
        kb = self.green()
        path = kb / "_system" / "rules-state.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        first = sorted(state["rules"])[0]
        state["rules"][first] = {"decision": "pending", "by": "user"}
        path.write_text(json.dumps(state), encoding="utf-8")
        r, items = self.check(kb)
        self.assertTrue(items["rules"]["ok"])
        del state["rules"][first]
        path.write_text(json.dumps(state), encoding="utf-8")
        r, items = self.check(kb)
        self.assertFalse(items["rules"]["ok"])

    def test_pro_adds_background_job_and_backfill(self):
        kb = self.green()
        r, items = self.check(kb, "--pro")
        self.assertFalse(items["schedule"]["ok"])
        self.assertFalse(items["backfill"]["ok"])
        self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--logs", "yes"))
        self.write(kb / "_system" / "harvest" / "backfill.json", json.dumps({"upto": "2026-12-01T10:00:00", "complete": False}))
        r, items = self.check(kb, "--pro")
        self.assertFalse(items["backfill"]["ok"], "a backfill that stopped halfway is not done")
        self.write(kb / "_system" / "harvest" / "backfill.json", json.dumps({"complete": True}))
        r, items = self.check(kb, "--pro")
        self.assertTrue(items["backfill"]["ok"])
        self.write(kb / "_system" / "harvest" / "backfill.json", json.dumps({"complete": True, "stopped": "2026-12-15"}))
        r, items = self.check(kb, "--pro")
        self.assertTrue(items["backfill"]["ok"])
        self.assertEqual(items["backfill"]["detail"], "一輪都沒讀就停", "a stop is reported as a stop, not as done")
        self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--logs", "no"))
        desktop = {"backend": "desktop-local", "jobs": ["morning"], "morning_at": "06:30", "confirmed": False}
        self.write(kb / "_system" / "schedule.json", json.dumps(desktop))
        r, items = self.check(kb, "--pro")
        self.assertFalse(items["schedule"]["ok"], "desktop tasks he has not made yet are not a running schedule")
        self.write(kb / "_system" / "schedule.json", json.dumps({"jobs": ["morning"], "morning_at": "06:30"}))
        r, items = self.check(kb, "--pro")
        self.assertEqual(r.code, 0, [i for i in items.values() if not i["ok"]])

    def test_an_installed_paid_plugin_puts_its_items_on_the_list_without_being_asked(self):
        kb = self.green()
        r, items = self.check(kb)
        self.assertNotIn("schedule", items)
        md, st = self.files_
        self.write(st.parent / "plugins" / "installed_plugins.json", json.dumps(
            {"version": 2, "plugins": {"ac-stack-pro@agentcrew-pro": [{"version": "0.3.0"}]}}))
        r, items = self.check(kb)
        self.assertIn("schedule", items, "setup must not end green while the paid half was never done")
        self.assertFalse(items["schedule"]["ok"])

    def test_check_writes_nothing(self):
        kb = self.green()
        before = tree_hash(kb)
        self.check(kb, "--pro")
        self.assertEqual(tree_hash(kb), before)

    def test_mark_keeps_the_first_start_day(self):
        kb = self.green()
        self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--started", "2027-01-01"))
        cfg = json.loads((kb / "_system" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["started"], "2026-12-15")

    def test_mark_records_days_he_never_wants_read(self):
        kb = self.green()
        for rng in ("2026-12-05:2026-12-03", "2026-12-03:2026-12-05", "2026-12-10:2026-12-10"):
            self.ok(self.run_script("setup_state.py", "mark", "--kb", kb, "--skip", rng))
        cfg = json.loads((kb / "_system" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["skip"], ["2026-12-03:2026-12-05", "2026-12-10:2026-12-10"])
        self.assertEqual(self.run_script("setup_state.py", "mark", "--kb", kb, "--skip", "12/3-12/5").code, 2)

    def test_not_a_knowledge_base_exits_2(self):
        self.files_ = self.files()
        r, _ = (self.run_script("setup_state.py", "check", "--kb", self.tmp()), None)
        self.assertEqual(r.code, 2)
