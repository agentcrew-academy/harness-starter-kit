"""SPEC B1 (dashboard is a read-only view of the master files): the dashboard page is generated only from projects/*.md, never invents or drops a todo silently, and writes nothing but its own page."""
import json
import re
import unittest
from _support import SpecTestCase, tree_hash, MASTER_A, MASTER_B

TODAY = "2026-12-13"


def counts(stdout):
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", stdout)}


class BuildDashboard(SpecTestCase):
    needs = ("build_dashboard.py", "kb_init.py")

    def kb(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", MASTER_A)
        self.write(kb / "projects" / "b.md", MASTER_B)
        return kb

    def build(self, kb):
        return self.run_script("build_dashboard.py", kb, "--today", TODAY)

    def html(self, kb):
        return (kb / "dashboard" / "index.html").read_text(encoding="utf-8")

    def test_counts_match_the_master_files(self):
        kb = self.kb()
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["masters"], c["open"], c["review"]), (2, 4, 1))

    def test_every_open_todo_is_on_the_page_and_done_ones_are_not(self):
        kb = self.kb()
        self.ok(self.build(kb))
        html = self.html(kb)
        for text in ("確認最終定價", "把海報文案整理成三個版本", "財務回覆成本表", "訂住宿", "擬給通路的上架通知信"):
            self.assertIn(text, html)
        self.assertNotIn("收齊三家通路的上架規格", html)

    def test_overdue_is_computed_from_the_given_day(self):
        kb = self.kb()
        self.ok(self.build(kb))
        self.assertIn("逾期 3 天", self.html(kb))
        self.ok(self.run_script("build_dashboard.py", kb, "--today", "2026-12-10"))
        self.assertNotRegex(self.html(kb), r"逾期 \d+ 天")  # a fixed heading may say the word; no item may be marked late

    def test_writes_only_its_own_page(self):
        kb = self.kb()
        before = tree_hash(kb, skip=("dashboard/index.html",))
        self.ok(self.build(kb))
        self.assertEqual(tree_hash(kb, skip=("dashboard/index.html",)), before)

    def test_a_todo_written_outside_a_master_file_is_surfaced(self):
        kb = self.kb()
        self.write(kb / "notes" / "meeting.md", "- [ ] 漏在會議筆記裡的待辦\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["stray"], 1)
        html = self.html(kb)
        self.assertIn("漏在會議筆記裡的待辦", html)
        self.assertIn("notes/meeting.md", html)

    def test_a_deadline_it_cannot_read_is_reported_not_dropped(self):
        kb = self.kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n- [ ] 交報告 期限:下週三\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["unread"], 1)
        self.assertIn("交報告", self.html(kb))

    def test_todo_text_cannot_inject_markup(self):
        kb = self.kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n- [ ] <script>alert(1)</script> 檢查\n")
        self.ok(self.build(kb))
        self.assertNotIn("<script>alert(1)</script>", self.html(kb))

    def test_a_finished_draft_links_to_its_file_and_only_ai_work_gets_a_hand_off_button(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n"
                   "- [/] 擬回信 誰:AI 成果:outputs/c/回信.md\n"
                   "- [ ] 自己寄出回信 誰:我\n"
                   "- [ ] 整理三個標題 誰:AI\n")
        self.ok(self.build(kb))
        html = self.html(kb)
        self.assertIn('href="../outputs/c/%E5%9B%9E%E4%BF%A1.md"', html)
        self.assertNotIn("成果:outputs", html)
        mine = re.search(r"<li>(?:(?!</li>).)*自己寄出回信.*?</li>", html, re.S).group(0)
        ai = re.search(r"<li>(?:(?!</li>).)*整理三個標題.*?</li>", html, re.S).group(0)
        self.assertNotIn("button", mine)
        self.assertIn("button", ai)

    def test_the_newest_log_line_is_shown_whichever_way_the_log_is_ordered(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "c.md", "# c\n\n## 待辦\n- [ ] x\n\n## 進度日誌\n"
                   "- 2026-12-01：舊的那一條\n- 2026-12-09：新的那一條\n")
        self.ok(self.build(kb))
        self.assertIn("新的那一條", self.html(kb))
        self.assertNotIn("舊的那一條", self.html(kb))

    def test_page_opens_offline(self):
        kb = self.kb()
        self.ok(self.build(kb))
        self.assertEqual(re.findall(r"""(?:src|href)\s*=\s*["']?https?://""", self.html(kb)), [])

    def test_owner_layout_choices_are_respected_and_a_broken_config_does_not_stop_the_build(self):
        kb = self.kb()
        self.write(kb / "dashboard" / "config.json", json.dumps({"page_title": "我的中控台"}, ensure_ascii=False))
        self.ok(self.build(kb))
        self.assertIn("我的中控台", self.html(kb))
        self.write(kb / "dashboard" / "config.json", "{broken")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["masters"], 2)

    def test_owner_builder_in_dashboard_folder_takes_over(self):
        # A builder the owner customised (dashboard/build.py, e.g. from the workshop skill)
        # must win over the stock one, or scheduled rebuilds would wipe his own sections.
        kb = self.kb()
        self.write(kb / "dashboard" / "build.py",
                   "import sys, pathlib\n"
                   "kb = pathlib.Path(sys.argv[1])\n"
                   "(kb / 'dashboard' / 'index.html').write_text('OWNER ' + ' '.join(sys.argv[2:]), encoding='utf-8')\n"
                   "print('masters=7 open=0 review=0 stray=0 unread=0')\n")
        r = self.ok(self.build(kb))
        self.assertEqual(counts(r.out)["masters"], 7)
        self.assertEqual(self.html(kb), "OWNER --today " + TODAY)

    def test_a_broken_owner_builder_falls_back_to_the_stock_page_and_says_so(self):
        kb = self.kb()
        self.write(kb / "dashboard" / "build.py", "import sys\nsys.exit(2)\n")
        r = self.ok(self.build(kb))
        self.assertEqual(counts(r.out)["masters"], 2)
        self.assertIn("owner-builder-failed=2", r.err)
        self.assertIn("確認最終定價", self.html(kb))

    def test_an_owner_wrapper_that_calls_the_stock_builder_does_not_loop(self):
        kb = self.kb()
        stock = self.script("build_dashboard.py")
        self.write(kb / "dashboard" / "build.py",
                   "import subprocess, sys\n"
                   "sys.exit(subprocess.call([sys.executable, %r] + sys.argv[1:]))\n" % str(stock))
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["masters"], 2)

    def test_a_copy_of_the_stock_builder_in_dashboard_folder_runs_itself(self):
        kb = self.kb()
        own = kb / "dashboard" / "build.py"
        self.write(own, self.script("build_dashboard.py").read_text(encoding="utf-8"))
        c = counts(self.ok(self.run_script("build_dashboard.py", kb, "--today", TODAY, path=own)).out)
        self.assertEqual(c["masters"], 2)

    def test_masters_without_the_todo_section_say_unreadable_not_zero(self):
        # An owner bringing his own system names the section differently; an empty page
        # saying "0 to-dos" would read as "nothing to do".
        kb = self.new_kb()
        for name in ("a", "b"):
            self.write(kb / "projects" / ("%s.md" % name), "# %s\n\n## TODO\n- [ ] 寫提案 %s\n" % (name, name))
        r = self.ok(self.build(kb))
        c = counts(r.out)
        self.assertEqual((c["open"], c["unreadable"]), (0, 1))
        self.assertIn("warning=", r.out)
        html = self.html(kb)
        self.assertIn("讀不到待辦", html)
        self.assertIn("todo_section", html)
        self.assertNotIn("未完成 0 條", html)

    def test_an_empty_projects_folder_says_unreadable(self):
        kb = self.new_kb()
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["masters"], c["unreadable"]), (0, 1))
        self.assertIn("讀不到任何主檔", self.html(kb))

    def test_section_names_can_be_set_to_the_owners_own_and_listed(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", "# a\n\n## TODO\n- [ ] 寫提案\n")
        self.write(kb / "projects" / "b.md", "# b\n\n## 待辦事項\n- [ ] 回覆廠商\n")
        self.write(kb / "dashboard" / "config.json",
                   json.dumps({"todo_section": ["TODO", "待辦事項"]}, ensure_ascii=False))
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["open"], c["unreadable"], c["no_todo_section"]), (2, 0, 0))
        html = self.html(kb)
        self.assertIn("寫提案", html)
        self.assertIn("回覆廠商", html)

    def test_masters_missing_the_section_are_named_when_others_have_it(self):
        kb = self.kb()
        self.write(kb / "projects" / "c.md", "---\ntitle: 年度盤點\n---\n# c\n\n## Tasks\n- [ ] 盤點\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["unreadable"], c["no_todo_section"]), (0, 1))
        self.assertIn("年度盤點", self.html(kb))

    def test_status_is_read_from_the_body_when_the_top_has_none(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "甲案.md", "# 甲案\n\n狀態：等別人\n\n## 待辦\n- [ ] x\n")
        self.write(kb / "projects" / "乙案.md", "# 乙案\n\n## 狀態\n暫停\n\n## 待辦\n- [ ] y\n")
        self.write(kb / "projects" / "丙案.md", "---\nstatus: 進行中\n---\n# 丙案\n\n狀態：暫停\n\n## 待辦\n- [ ] z\n")
        self.write(kb / "projects" / "丁案.md", "# 丁案\n\n狀態：結束\n\n## 待辦\n- [ ] w\n")
        self.ok(self.build(kb))
        html = self.html(kb)
        row = lambda name: re.search(r"<tr><td>%s</td><td>([^<]*)</td>" % name, html)
        self.assertEqual(row("甲案").group(1), "等別人")
        self.assertEqual(row("乙案").group(1), "暫停")
        self.assertEqual(row("丙案").group(1), "進行中")  # the top of the file wins
        self.assertIsNone(row("丁案"))  # a finished project read from the body is hidden like one from the top

    def test_a_long_overdue_list_shows_the_first_few_and_folds_the_rest(self):
        kb = self.new_kb()
        lines = ["- [ ] 舊帳%03d 期限:2026-0%d-%02d" % (i, 1 + i // 28, 1 + i % 28) for i in range(120)]
        lines.append("- [ ] 今天要交的報告 期限:%s 誰:我" % TODAY)
        lines.append("- [ ] 給AI的今天任務 期限:%s 誰:AI" % TODAY)
        self.write(kb / "projects" / "a.md", "# a\n\n## 待辦\n" + "\n".join(lines) + "\n")
        self.ok(self.build(kb))
        html = self.html(kb)
        today = re.search(r"<h2>今天要你處理.*?</section>", html, re.S).group(0)
        shown, hidden = today.split("<details>", 1)
        self.assertEqual(shown.count('<span class="t">'), 5)
        self.assertIn("今天要交的報告", shown)  # the owner's own work due today comes first
        self.assertIn("其餘 117 條", hidden)
        self.assertEqual(hidden.count('<span class="t">'), 117)  # folded, not dropped

    def test_how_many_are_shown_first_is_set_in_the_config(self):
        kb = self.new_kb()
        lines = ["- [ ] 事%02d 期限:2026-12-0%d" % (i, 1 + i % 9) for i in range(30)]
        self.write(kb / "projects" / "a.md", "# a\n\n## 待辦\n" + "\n".join(lines) + "\n")
        self.write(kb / "dashboard" / "config.json", json.dumps({"focus_limit": 12}))
        self.ok(self.build(kb))
        today = re.search(r"<h2>今天要你處理.*?</section>", self.html(kb), re.S).group(0)
        self.assertEqual(today.split("<details>", 1)[0].count('<span class="t">'), 12)

    def test_projects_folder_may_be_a_link_to_the_owners_own_masters(self):
        own = self.tmp() / "我的主檔"
        self.write(own / "a.md", MASTER_A)
        kb = self.new_kb()
        (kb / "projects").rmdir()
        try:
            (kb / "projects").symlink_to(own, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this system cannot make folder links")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["masters"], 1)
        self.assertGreater(c["open"], 0)

    def test_when_nothing_is_readable_no_empty_todo_block_says_there_is_nothing(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", "# a\n\n## TODO\n- [ ] 寫提案\n")
        self.ok(self.build(kb))
        html = self.html(kb)
        self.assertNotIn("今天與逾期", html)
        self.assertNotIn("目前沒有", html)

    def test_hiding_every_project_on_purpose_is_not_called_unreadable(self):
        kb = self.kb()
        self.write(kb / "dashboard" / "config.json", json.dumps({"hide_projects": ["a.md", "b.md"]}))
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["masters"], c["unreadable"]), (0, 0))

    def test_only_the_first_paragraph_counts_for_a_body_status(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "甲案.md", "# 甲案\n\n摘要一段。\n\n舊紀錄 狀態：結束\n狀態：結束\n\n"
                   "## 狀態\n進行中\n\n## 待辦\n- [ ] x\n")
        self.write(kb / "projects" / "乙案.md", "# 乙案\n\nStatus: On Hold\n\n## 待辦\n- [ ] y\n")
        self.ok(self.build(kb))
        html = self.html(kb)
        self.assertRegex(html, r"<tr><td>甲案</td><td>進行中</td>")
        self.assertRegex(html, r"<tr><td>乙案</td><td>On Hold</td>")
        self.write(kb / "projects" / "丙案.md", "# 丙案\n目前正在執行\n### 歷史紀錄\n狀態：結束\n\n## 待辦\n- [ ] z\n")
        self.ok(self.build(kb))
        self.assertRegex(self.html(kb), r"<tr><td>丙案</td><td></td>")  # a deeper heading ends the first paragraph

    def test_a_link_to_masters_inside_the_kb_does_not_count_them_as_strays(self):
        kb = self.new_kb()
        self.write(kb / "案件" / "a.md", MASTER_A)
        (kb / "projects").rmdir()
        try:
            (kb / "projects").symlink_to(kb / "案件", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this system cannot make folder links")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual((c["masters"], c["stray"]), (1, 0))
        self.write(kb / "案件" / "會議紀錄" / "討論.md", "- [ ] 會議裡冒出來的待辦\n")
        c = counts(self.ok(self.build(kb)).out)
        self.assertEqual(c["stray"], 1)  # notes in a subfolder of the linked folder are still checked

    def test_without_master_files_folder_it_fails_and_writes_no_page(self):
        empty = self.tmp()
        r = self.run_script("build_dashboard.py", empty, "--today", TODAY)
        self.assertNotEqual(r.code, 0)
        self.assertFalse((empty / "dashboard" / "index.html").exists())


class MinimalLayout(SpecTestCase):
    """SPEC B3 (minimal by default, Dustin 2026-12-15): three blocks up front, everything else behind one click; feature lights and the inbox show what ac-stack is doing."""
    needs = ("build_dashboard.py", "kb_init.py")

    def build(self, kb):
        self.ok(self.run_script("build_dashboard.py", kb, "--today", TODAY))
        return (kb / "dashboard" / "index.html").read_text(encoding="utf-8")

    def kb(self):
        kb = self.new_kb()
        self.write(kb / "projects" / "a.md", MASTER_A)
        self.write(kb / "projects" / "b.md", MASTER_B)
        return kb

    def test_three_blocks_up_front_and_the_rest_folded(self):
        html = self.build(self.kb())
        front, rest = html.split('<details class="all">', 1)
        for title in ("等你驗收", "今天要你處理", "在等別人"):
            self.assertIn("<h2>%s" % title, front)
        for title in ("每件事現在到哪", "這週", "沒期限，可以先做"):
            self.assertNotIn("<h2>%s" % title, front)
            self.assertIn("<h2>%s" % title, rest)  # folded, not dropped
        self.assertIn('data-layout="minimal"', html)

    def test_an_owner_who_chose_his_blocks_keeps_the_full_page(self):
        kb = self.kb()
        self.write(kb / "dashboard" / "config.json", json.dumps({"blocks": ["projects", "today"]}))
        html = self.build(kb)
        self.assertNotIn('<details class="all">', html)
        self.assertLess(html.index("<h2>每件事現在到哪"), html.index("<h2>今天要你處理"))
        self.write(kb / "dashboard" / "config.json", json.dumps({"layout": "full"}))
        self.assertNotIn('<details class="all">', self.build(kb))

    def test_feature_lights_say_what_is_on(self):
        kb = self.kb()
        html = self.build(kb)
        self.assertIn('<span class="light off">系統卡：還沒建</span>', html)
        self.write(kb / "_system/taste/system-card.md", "---\nupdated: 2026-12-15\n---\n# 卡\n")
        self.write(kb / "_system/doors.md", "# 決策分流\n")
        self.write(kb / "_system/taste/precedents.md", "# 判例簿\n\n### P-0001｜2026-12-15｜不打折\n")
        self.write(kb / "_system/schedule.json", "{}")
        self.write(kb / "_system/logs/jobs.log", "2026-12-16 morning ok done\n")
        html = self.build(kb)
        self.assertIn('<span class="light on">系統卡：12/15 更新</span>', html)
        self.assertIn('<span class="light on">決策分流：已建</span>', html)
        self.assertIn('<span class="light on">判例簿：1 筆</span>', html)
        self.assertIn('<span class="light on">背景工作：12/16 跑過</span>', html)

    def test_inbox_reports_wait_for_his_check_and_the_day_card_is_on_top(self):
        kb = self.kb()
        self.write(kb / "_system/inbox/morning-2026-12-16.md", "# 早晨派工 2026-12-16\n\n做完 2 件。\n")
        self.write(kb / "_system/inbox/day-card.md", "# 第 2 天\n\n- 今天早上看板最上面會有昨晚做完的事。\n")
        before = tree_hash(kb / "_system")
        html = self.build(kb)
        review = re.search(r"<h2>等你驗收.*?</section>", html, re.S).group(0)
        self.assertIn("早晨派工 2026-12-16", review)
        self.assertIn("../_system/inbox/morning-2026-12-16.md", review)
        self.assertLess(html.index("第 2 天"), html.index("<h2>等你驗收"))
        self.assertNotIn("day-card.md", review)
        self.assertEqual(tree_hash(kb / "_system"), before, "the inbox is read, never changed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
