"""SPEC L1-L4 (lessons book): every correction is recorded in the knowledge base; the same kind of mistake seen on two different days asks the owner whether to make it a rule; a rule he accepts lands in his own part of rules.md; a mistake seen once and not again for 60 days is dropped."""
import json
import unittest
from _support import SpecTestCase, tree_hash

LESSON = {"title": "寫課程貼文忘了是線上課", "wrong": "寫成「做完帶回家」", "correction": "學員本來就在家裡做",
          "avoid": "寫課程文案前先確認上課方式是線上還是實體"}


class Lessons(SpecTestCase):
    needs = ("lessons.py", "kb_init.py")

    def lessons(self, kb, *args, ok=True):
        r = self.run_script("lessons.py", *args, "--kb", kb)
        return self.ok(r).json() if ok else r

    def add(self, kb, today="2026-12-10", **over):
        f = self.tmp() / "lesson.json"
        f.write_text(json.dumps(dict(LESSON, **over), ensure_ascii=False), encoding="utf-8")
        return self.lessons(kb, "add", "--json", f, "--today", today)

    def book(self, kb):
        return (kb / "_system" / "taste" / "lessons.md").read_text(encoding="utf-8")

    def test_a_correction_is_written_to_a_readable_book_in_the_knowledge_base(self):
        kb = self.new_kb()
        r = self.add(kb)
        self.assertEqual((r["id"], r["days"], r["due"]), ("L-0001", 1, False))
        text = self.book(kb)
        for value in LESSON.values():
            self.assertIn(value, text)
        self.assertIn("2026-12-10", text)

    def test_numbers_continue_and_old_entries_stay(self):
        kb = self.new_kb()
        self.add(kb)
        before = self.book(kb)
        r = self.add(kb, title="報價前沒查舊價", avoid="報價前先查主檔裡的舊報價")
        self.assertEqual(r["id"], "L-0002")
        self.assertTrue(self.book(kb).startswith(before.rstrip("\n")))

    def test_the_same_mistake_on_the_same_day_does_not_count_twice(self):
        kb = self.new_kb()
        self.add(kb)
        r = self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-10")
        self.assertEqual((r["days"], r["due"]), (1, False))
        self.assertEqual(self.lessons(kb, "due")["due"], [])

    def test_a_second_day_makes_it_due_for_his_decision(self):
        kb = self.new_kb()
        self.add(kb)
        r = self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-14")
        self.assertEqual((r["days"], r["due"]), (2, True))
        due = self.lessons(kb, "due")["due"]
        self.assertEqual([d["id"] for d in due], ["L-0001"])
        self.assertEqual(due[0]["avoid"], LESSON["avoid"])

    def test_accepting_writes_the_rule_outside_the_managed_block_and_closes_the_lesson(self):
        kb = self.new_kb()
        rules = kb / "_system" / "rules.md"
        managed = "# 我採納的規則\n\n<!-- ac-stack:rules:start -->\n- 預設規則一\n<!-- ac-stack:rules:end -->\n"
        self.write(rules, managed)
        self.add(kb)
        self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-14")
        r = self.lessons(kb, "decide", "--id", "L-0001", "--accept")
        self.assertEqual(r["status"], "accepted")
        text = rules.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(managed))
        self.assertIn(LESSON["avoid"], text.split("<!-- ac-stack:rules:end -->", 1)[1])
        self.assertEqual(self.lessons(kb, "due")["due"], [])
        # seeing it again does not ask again
        self.assertFalse(self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-20")["due"])

    def test_accepting_with_his_own_wording_uses_his_words(self):
        kb = self.new_kb()
        self.add(kb)
        self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-14")
        self.lessons(kb, "decide", "--id", "L-0001", "--accept", "--rule", "寫課程文案先問線上或實體")
        self.assertIn("寫課程文案先問線上或實體", (kb / "_system" / "rules.md").read_text(encoding="utf-8"))

    def test_declining_keeps_the_record_and_never_asks_again(self):
        kb = self.new_kb()
        self.add(kb)
        self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-14")
        r = self.lessons(kb, "decide", "--id", "L-0001", "--decline")
        self.assertEqual(r["status"], "declined")
        self.assertFalse(self.lessons(kb, "seen", "--id", "L-0001", "--today", "2026-12-21")["due"])
        self.assertIn(LESSON["title"], self.book(kb))
        self.assertFalse((kb / "_system" / "rules.md").exists() and LESSON["avoid"] in (kb / "_system" / "rules.md").read_text(encoding="utf-8"))

    def test_a_mistake_seen_once_and_not_again_for_60_days_is_dropped(self):
        kb = self.new_kb()
        self.add(kb, today="2026-10-01")
        self.add(kb, today="2026-11-20", title="另一件事", avoid="另一條")
        r = self.add(kb, today="2026-12-10", title="第三件事", avoid="第三條")
        self.assertEqual(r["dropped"], ["L-0001"])
        ids = [l["id"] for l in self.lessons(kb, "list")["lessons"]]
        self.assertEqual(ids, ["L-0002", "L-0003"])

    def test_listing_changes_nothing(self):
        kb = self.new_kb()
        self.add(kb)
        before = tree_hash(kb)
        self.lessons(kb, "list")
        self.lessons(kb, "due")
        self.assertEqual(tree_hash(kb), before)

    def test_refuses_a_folder_that_is_not_a_knowledge_base_and_an_unknown_id(self):
        r = self.lessons(self.tmp(), "list", ok=False)
        self.assertEqual(r.code, 2, repr(r))
        kb = self.new_kb()
        self.add(kb)
        r = self.lessons(kb, "seen", "--id", "L-0099", "--today", "2026-12-14", ok=False)
        self.assertEqual(r.code, 2, repr(r))

    def test_a_lesson_without_the_way_to_avoid_it_is_refused(self):
        kb = self.new_kb()
        f = self.tmp() / "bad.json"
        f.write_text(json.dumps(dict(LESSON, avoid=""), ensure_ascii=False), encoding="utf-8")
        r = self.lessons(kb, "add", "--json", f, "--today", "2026-12-10", ok=False)
        self.assertEqual(r.code, 2, repr(r))


if __name__ == "__main__":
    unittest.main(verbosity=2)
