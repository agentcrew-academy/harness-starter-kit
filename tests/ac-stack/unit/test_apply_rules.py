"""SPEC R2 (default rules become the owner's starting settings): the rulings pasted back from the default-rules page decide which rules are written into the knowledge base, and the owner's own choices are never overridden later."""
import json
import unittest
from pathlib import Path
from _support import SpecTestCase, tree_hash

START, END = "<!-- ac-stack:rules:start -->", "<!-- ac-stack:rules:end -->"


class ApplyRules(SpecTestCase):
    needs = ("apply_rules.py", "make_review.py", "kb_init.py")

    def rules(self):
        return {"version": "2026.12", "rules": [
            {"id": "R-01", "title": "可逆的直接做", "text": "可以改回來的事直接做，做完列給我抽查。", "why": "w", "rec": "採納", "tier": "free"},
            {"id": "R-02", "title": "對外送出先問", "text": "信件與訊息只擬稿，送出前一定問我。", "why": "w", "rec": "採納", "tier": "free"},
            {"id": "R-03", "title": "不用表情符號", "text": "文件與回覆不放表情符號。", "why": "w", "rec": "不採納", "tier": "free"},
            {"id": "R-04", "title": "假完成不算完成", "text": "說做完之前先實際檢查一次。", "why": "w", "rec": "採納", "tier": "free"},
        ]}

    def page(self, kb, rules=None):
        f = self.write(self.tmp() / "rules.json", json.dumps(rules or self.rules(), ensure_ascii=False))
        path = Path(self.ok(self.run_script("make_review.py", "--from-rules", f, "--kb", kb)).out.strip().splitlines()[-1])
        return path.stem

    def reply(self, review_id, body):
        return self.write(self.tmp() / "reply.txt", "審閱回覆｜預設規則｜%s\n\n%s\n" % (review_id, body))

    def state(self, kb):
        return json.loads((kb / "_system" / "rules-state.json").read_text(encoding="utf-8"))["rules"]

    def test_untouched_rules_follow_the_recommendation(self):
        kb = self.new_kb()
        rid = self.page(kb)
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply",
                                self.reply(rid, "（沒有跟建議不同的題目）\n沒有逐題選、照建議：01 02 03 04")))
        text = (kb / "_system" / "rules.md").read_text(encoding="utf-8")
        self.assertIn("可以改回來的事直接做", text)
        self.assertNotIn("不放表情符號", text)
        s = self.state(kb)
        self.assertEqual((s["R-01"]["decision"], s["R-01"]["by"]), ("adopted", "default"))
        self.assertEqual((s["R-03"]["decision"], s["R-03"]["by"]), ("declined", "default"))

    def test_a_ruling_that_differs_from_the_recommendation_wins(self):
        kb = self.new_kb()
        rid = self.page(kb)
        body = "01 可逆的直接做 — 不採納｜我想每件都先看\n03 不用表情符號 — 採納\n\n明確同意建議：02\n沒有逐題選、照建議：04"
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, body)))
        text = (kb / "_system" / "rules.md").read_text(encoding="utf-8")
        self.assertNotIn("可以改回來的事直接做", text)
        self.assertIn("不放表情符號", text)
        s = self.state(kb)
        self.assertEqual((s["R-01"]["decision"], s["R-01"]["by"]), ("declined", "user"))
        self.assertEqual((s["R-02"]["decision"], s["R-02"]["by"]), ("adopted", "user"))

    def test_an_exception_is_kept_next_to_the_rule(self):
        kb = self.new_kb()
        rid = self.page(kb)
        body = "02 對外送出先問 — 採納但有例外｜回覆家人的訊息可以直接送\n沒有逐題選、照建議：01 03 04"
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, body)))
        text = (kb / "_system" / "rules.md").read_text(encoding="utf-8")
        self.assertIn("送出前一定問我", text)
        self.assertIn("回覆家人的訊息可以直接送", text)

    def test_a_comment_without_a_choice_is_asked_back_not_guessed(self):
        kb = self.new_kb()
        rid = self.page(kb)
        body = "（沒有跟建議不同的題目）\n\n只寫了意見、沒選採不採納（請先問我）：\n04 假完成不算完成｜什麼叫實際檢查\n沒有逐題選、照建議：01 02 03"
        out = self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, body))).json()
        self.assertEqual(out["ask"], ["R-04"])
        self.assertEqual(self.state(kb)["R-04"]["decision"], "pending")
        self.assertNotIn("先實際檢查一次", (kb / "_system" / "rules.md").read_text(encoding="utf-8"))

    def test_asked_rules_survive_bullets_blank_lines_ids_and_a_stray_choice(self):
        kb = self.new_kb()
        rid = self.page(kb)
        body = ("01 先講結論 — 採納\n04 假完成不算完成 — 採納\n02 說人話 — 好像可以\n\n只寫了意見、沒選採不採納（請先問我）：\n\n"
                "- 04 假完成不算完成｜什麼叫實際檢查\n- R-03｜要問他\n\n沒有逐題選、照建議：")
        out = self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, body))).json()
        self.assertEqual(sorted(out["ask"]), ["R-03", "R-04"])
        self.assertEqual(self.state(kb)["R-04"]["decision"], "pending")
        self.assertEqual(out["ignored"], ["02 說人話 — 好像可以"], "an unreadable line is reported, not swallowed")

    def test_prose_inside_the_ask_section_and_ids_in_agreed_lists_are_read_right(self):
        kb = self.new_kb()
        rid = self.page(kb)
        body = ("只寫了意見、沒選採不採納（請先問我）：\n- 03｜想問\n這是補充說明\n04：另一個\n\n"
                "明確同意建議：R-02\n沒有逐題選、照建議：01")
        out = self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, body))).json()
        self.assertEqual(sorted(out["ask"]), ["R-03", "R-04"])
        self.assertEqual(self.state(kb)["R-04"]["note"], "另一個")
        self.assertEqual(self.state(kb)["R-02"]["by"], "user", "R-02 is the rule id, not page number 02 by accident")
        self.assertEqual(out["ignored"], [])

    def test_a_reply_for_some_other_page_is_refused(self):
        kb = self.new_kb()
        self.page(kb)
        before = tree_hash(kb)
        r = self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply("2026-01-01-other-000000-abcdef", "沒有逐題選、照建議：01 02 03 04"))
        self.assertEqual(r.code, 2, repr(r))
        self.assertEqual(tree_hash(kb), before)

    def test_what_the_owner_wrote_around_the_generated_block_is_kept(self):
        kb = self.new_kb()
        rid = self.page(kb)
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, "沒有逐題選、照建議：01 02 03 04")))
        f = kb / "_system" / "rules.md"
        text = f.read_text(encoding="utf-8")
        self.assertIn(START, text)
        self.assertIn(END, text)
        f.write_text("我自己加的規則：早上不排會議\n" + text + "\n結尾也是我寫的\n", encoding="utf-8")
        rid2 = self.page(kb)
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid2, "03 不用表情符號 — 採納\n沒有逐題選、照建議：01 02 04")))
        again = f.read_text(encoding="utf-8")
        self.assertTrue(again.startswith("我自己加的規則：早上不排會議\n"))
        self.assertTrue(again.rstrip("\n").endswith("結尾也是我寫的"))
        self.assertIn("不放表情符號", again)

    def test_a_later_default_never_overrides_what_the_owner_chose(self):
        kb = self.new_kb()
        rid = self.page(kb)
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply",
                                self.reply(rid, "01 可逆的直接做 — 不採納\n沒有逐題選、照建議：02 03 04")))
        rid2 = self.page(kb)  # same rules shown again, owner does not touch anything this time
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid2, "沒有逐題選、照建議：01 02 03 04")))
        s = self.state(kb)
        self.assertEqual((s["R-01"]["decision"], s["R-01"]["by"]), ("declined", "user"))
        self.assertNotIn("可以改回來的事直接做", (kb / "_system" / "rules.md").read_text(encoding="utf-8"))

    def test_the_same_reply_pasted_twice_is_applied_once(self):
        kb = self.new_kb()
        rid = self.page(kb)
        rep = self.reply(rid, "沒有逐題選、照建議：01 02 03 04")
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", rep))
        once = tree_hash(kb)
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", rep))
        self.assertEqual(tree_hash(kb), once)

    def test_writes_only_the_two_rules_files(self):
        kb = self.new_kb()
        rid = self.page(kb)
        before = set(tree_hash(kb))
        self.ok(self.run_script("apply_rules.py", "--kb", kb, "--reply", self.reply(rid, "沒有逐題選、照建議：01 02 03 04")))
        self.assertEqual(set(tree_hash(kb)) - before, {"_system/rules.md", "_system/rules-state.json"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
