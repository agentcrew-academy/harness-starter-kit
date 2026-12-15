"""SPEC R1 (review page): a review page is built from a small JSON file into the knowledge base, refuses malformed or oversized input, cannot be broken by the text it carries, and works offline."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from _support import SpecTestCase, tree_hash, SYSTEM_CARD


def item(i, **over):
    base = {"id": "r%02d" % i, "title": "主張 %d" % i, "why": "兩邊的取捨 %d" % i, "rec": "採納"}
    base.update(over)
    return base


class MakeReview(SpecTestCase):
    needs = ("make_review.py", "kb_init.py")

    def build(self, kb, items, **top):
        spec = {"topic": "client-reply", "title": "回覆加做影片詢問", "items": items}
        spec.update(top)
        f = self.write(self.tmp() / "items.json", json.dumps(spec, ensure_ascii=False))
        return self.run_script("make_review.py", f, "--kb", kb)

    def page(self, result):
        return Path(self.ok(result).out.strip().splitlines()[-1])

    def test_page_lands_in_the_knowledge_base_reviews_folder(self):
        kb = self.new_kb()
        page = self.page(self.build(kb, [item(1), item(2)]))
        self.assertEqual(page.parent, kb / "_system" / "taste" / "reviews")
        html = page.read_text(encoding="utf-8")
        self.assertIn("主張 1", html)
        self.assertIn("兩邊的取捨 2", html)

    def test_writes_nowhere_else(self):
        kb = self.new_kb()
        before = tree_hash(kb, skip=("_system/taste/reviews",))
        self.page(self.build(kb, [item(1)]))
        self.assertEqual(tree_hash(kb, skip=("_system/taste/reviews",)), before)

    def test_two_pages_built_back_to_back_do_not_collide(self):
        kb = self.new_kb()
        a = self.page(self.build(kb, [item(1)]))
        b = self.page(self.build(kb, [item(1)]))
        self.assertNotEqual(a, b)
        self.assertTrue(a.exists() and b.exists())

    def test_refuses_more_than_seven_questions(self):
        kb = self.new_kb()
        r = self.build(kb, [item(i) for i in range(1, 9)])
        self.assertNotEqual(r.code, 0)
        self.assertEqual(list((kb / "_system" / "taste" / "reviews").iterdir()), [])

    def test_refuses_malformed_items(self):
        kb = self.new_kb()
        bad_sets = {
            "empty list": [],
            "duplicate ids": [item(1), item(1)],
            "recommendation outside the two options": [item(1, rec="都可以")],
            "missing why": [item(1, why="")],
        }
        for label, items in bad_sets.items():
            r = self.build(kb, items)
            self.assertNotEqual(r.code, 0, label)
        self.assertEqual(list((kb / "_system" / "taste" / "reviews").iterdir()), [])

    def test_text_carried_by_the_page_cannot_break_out_of_it(self):
        kb = self.new_kb()
        hostile = '</script><img src=x onerror=alert(1)> "quoted" \\n line'
        page = self.page(self.build(kb, [item(1, title=hostile, why=hostile)]))
        html = page.read_text(encoding="utf-8")
        self.assertNotIn("<img src=x", html)
        benign = self.page(self.build(kb, [item(1)])).read_text(encoding="utf-8")
        self.assertEqual(html.lower().count("</script>"), benign.lower().count("</script>"))

    def test_page_script_is_valid_javascript(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "environment: node is needed to syntax-check the page")
        kb = self.new_kb()
        html = self.page(self.build(kb, [item(1, title="含 ` 反引號與 ${x}")])).read_text(encoding="utf-8")
        scripts = re.findall(r"<script(?![^>]*application/json)[^>]*>(.*?)</script>", html, flags=re.S)
        self.assertTrue(scripts, "the page needs a script to collect rulings")
        js = self.write(self.tmp() / "page.js", scripts[-1])
        proc = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_page_opens_offline(self):
        kb = self.new_kb()
        html = self.page(self.build(kb, [item(1)])).read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']?https?://""", html), [])

    def test_reasons_must_quote_the_system_card_word_for_word_once_a_card_exists(self):
        kb = self.new_kb()
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        good = item(1, because="日期一寫出去對方就會當真。",
                    card=[{"section": "§4 留給自己", "quote": "日期、報價與折扣、預算"}])
        invented = item(1, because="你很在意速度。", card=[{"section": "§2 核心特質", "quote": "他最重視速度"}])
        self.assertEqual(self.build(kb, [good]).code, 0)
        self.assertNotEqual(self.build(kb, [invented]).code, 0)
        self.assertNotEqual(self.build(kb, [item(1)]).code, 0, "an item without a reason is refused once a card exists")

    def test_free_tier_builds_a_page_without_any_precedent_book(self):
        kb = self.new_kb()
        self.page(self.build(kb, [item(1, judge={"verdict": "new"})]))
        self.assertEqual([p.name for p in kb.rglob("precedents*")], [])


class DefaultRulesPage(SpecTestCase):
    needs = ("make_review.py", "kb_init.py")

    def rules(self, n=12):
        return {"version": "2026.12", "rules": [
            {"id": "R-%02d" % i, "title": "規則 %d" % i, "text": "規則內文 %d" % i, "why": "理由 %d" % i,
             "rec": "採納" if i % 4 else "不採納", "tier": "free"} for i in range(1, n + 1)]}

    def test_rules_page_lists_every_rule_even_beyond_seven(self):
        kb = self.new_kb()
        f = self.write(self.tmp() / "rules.json", json.dumps(self.rules(), ensure_ascii=False))
        page = Path(self.ok(self.run_script("make_review.py", "--from-rules", f, "--kb", kb)).out.strip().splitlines()[-1])
        html = page.read_text(encoding="utf-8")
        for i in range(1, 13):
            self.assertIn("規則內文 %d" % i, html)

    def test_rules_page_explains_that_defaults_can_be_overridden(self):
        kb = self.new_kb()
        f = self.write(self.tmp() / "rules.json", json.dumps(self.rules(3), ensure_ascii=False))
        page = Path(self.ok(self.run_script("make_review.py", "--from-rules", f, "--kb", kb)).out.strip().splitlines()[-1])
        html = page.read_text(encoding="utf-8")
        self.assertRegex(html, "預設|建議")
        self.assertRegex(html, "不採納")
        self.assertRegex(html, "之後.{0,12}(改|調整)|隨時.{0,12}(改|調整)")


if __name__ == "__main__":
    unittest.main(verbosity=2)


PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


class StartPage(SpecTestCase):
    """SPEC R1 (start page): the one page handed over at the end of setup: 0 to 5 calls, his day, what was done."""
    needs = ("make_review.py", "kb_init.py")

    def start(self, kb, **over):
        spec = {
            "items": [],
            "story": [{"when": "早上", "title": "打開看板", "mode": "自動", "body": "看板只放三區",
                       "feel": "不用再翻整個資料夾", "image": "shot.png"}],
            "done": [{"what": "把兩份待辦合成一份", "why": "兩份重複八成", "undo": "跟我說「還原合併前」"}],
        }
        spec.update(over)
        f = self.write(self.tmp() / "start.json", json.dumps(spec, ensure_ascii=False))
        return self.run_script("make_review.py", "--start", f, "--kb", kb)

    def kb_with_shot(self):
        kb = self.new_kb()
        (kb / "shot.png").write_bytes(PNG_1PX)
        return kb

    def test_start_page_carries_story_done_list_and_embedded_screenshot(self):
        kb = self.kb_with_shot()
        page = Path(self.ok(self.start(kb)).out.strip().splitlines()[-1])
        self.assertIn("-start-", page.name)
        html = page.read_text(encoding="utf-8")
        for text in ("打開看板", "不用再翻整個資料夾", "把兩份待辦合成一份", "還原合併前", "data:image/png;base64,"):
            self.assertIn(text, html)
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']?https?://""", html), [])

    def test_zero_decisions_is_allowed_and_six_is_refused(self):
        kb = self.kb_with_shot()
        self.assertEqual(self.start(kb).code, 0)
        self.assertNotEqual(self.start(kb, items=[item(i) for i in range(1, 7)]).code, 0)
        self.assertEqual(self.start(kb, items=[item(i) for i in range(1, 6)]).code, 0)

    def test_decisions_on_the_start_page_need_no_card_quote(self):
        kb = self.kb_with_shot()
        self.write(kb / "_system" / "taste" / "system-card.md", SYSTEM_CARD)
        self.assertEqual(self.start(kb, items=[item(1)]).code, 0)

    def test_everything_done_for_him_must_say_how_to_undo_it(self):
        kb = self.kb_with_shot()
        self.assertNotEqual(self.start(kb, done=[{"what": "合併待辦"}]).code, 0)

    def test_needs_a_story_and_a_real_picture(self):
        kb = self.kb_with_shot()
        self.assertNotEqual(self.start(kb, story=[]).code, 0)
        bad = [{"title": "t", "body": "b", "image": "missing.png"}]
        self.assertNotEqual(self.start(kb, story=bad).code, 0)
        self.assertEqual(list((kb / "_system" / "taste" / "reviews").glob("*.html")), [])

    def test_start_page_script_is_valid_javascript(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "environment: node is needed to syntax-check the page")
        kb = self.kb_with_shot()
        html = Path(self.ok(self.start(kb)).out.strip().splitlines()[-1]).read_text(encoding="utf-8")
        scripts = re.findall(r"<script(?![^>]*application/json)[^>]*>(.*?)</script>", html, flags=re.S)
        js = self.write(self.tmp() / "page.js", scripts[-1])
        proc = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
