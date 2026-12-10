# ac-stack 實作計畫（免費版）

> 給週日接手實作的模型。規格在同資料夾的 `ac-stack-spec.md`；付費版的步驟在另一個 repo 的 `docs/plans/ac-stack-pro-plan.md`。
> **規矩只有一條：不改測試。** 覺得某條測試寫錯或互相矛盾，停下來把它列進回報，不要改它、不要跳過它、不要為了讓它過而寫只對測試成立的程式。

## 先看這段：一天做不完，先砍什麼

估計的總量是免費版約 11 小時、付費版約 11 小時（模型連續工作的時間，誤差大，見文末估算表）。一天內做不完兩個。順序與砍法如下，**砍的意思是讓那幾條測試繼續紅著並在回報裡列出，不是改測試**。

**一定要做完（照這個順序）**

1. 免費版第 1 到 8 步：全部腳本、五個 skill、驗證通過。這是公開版能不能發的底線。
2. 免費版第 10 步：端到端三條路。
3. 付費版的依賴宣告（一行設定，付費版計畫第 1 步）。這條不做，付費版根本裝不起來。

**時間不夠時，由上往下砍**

| 順位 | 砍什麼 | 為什麼可以先砍 | 留紅的測試 |
|---|---|---|---|
| 1 | 付費版「累積夠多就自動做掉、可撤回」 | 要先累積二十次判例才會啟動，第一堂課用不到 | 付費版 `test_precedents.py` 裡 route、auto-record、auto-list、revoke 相關的幾條 |
| 2 | 付費版規則更新（`rules_sync.py`） | 第一版沒有「上一版」可以比 | 付費版 `test_rules_sync.py` |
| 3 | 付費版排程的 Windows 與桌面 App 兩種後端 | macOS 與 Linux 先能用 | 付費版 `test_schedule.py` 的 `OtherBackends` |
| 4 | 免費版情境測試的四個對照組（第 9 步後半） | 觸發測試先過即可，對照組最吃額度 | `run_evals.py --only ablation` |
| 5 | 付費版整個排程 | 使用者可以手動叫儀表板刷新 | 付費版 `test_schedule.py`、`test_ac_jobs.py` |

**不能砍**：免費版任何一條單元測試；CLAUDE.md 只加一行（P1）；沿用既有資料夾不動原檔（K2）；付費版守門「預設只提醒不擋」（G1）；兩種安裝順序都只有一份免費版（N1）。

## 週日開工第一步

在這個 repo 的根目錄：

```bash
git status                                   # 應該在 feature/ac-stack，工作樹乾淨
tests/ac-stack/run_all.sh                    # 第 1、2 層，幾秒；現在應該是 100 + 6 條全部失敗
python3 tests/ac-stack/tools/red_check.py    # 最後一行要是 RED FOR THE RIGHT REASON
```

三個指令的結果都和上面寫的一樣，就開始第 1 步：先讀 `tests/ac-stack/_support.py`（看 `new_kb()` 怎麼叫 `kb_init.py`），再讀 `tests/ac-stack/unit/test_kb_init.py`，然後寫 `plugins/ac-stack/scripts/kb_init.py`。**從它開始是因為幾乎所有其他測試都靠它建測試用的知識庫**，它不存在，後面每一份測試都卡在第一行。

結果和上面寫的不一樣（例如有測試是 error 而不是 failure），先不要寫功能，把差異回報出來。

## 步驟

每一步的做法：先讀那一步的測試檔，寫到那幾條變綠，跑一次 `tests/ac-stack/run_all.sh` 確認前面的沒有壞，然後 commit（一步一個 commit，訊息用 Conventional Commits）。

可以直接搬的舊程式（唯讀參考，不要改原處）：
- 11/28 工作坊的 skill：`~/claude-course/courses/taste-system-kit/taste-system/`（`make_review.py`、`my_messages.py`、審閱頁模板）
- 12/26 工作坊的 skill：`~/claude-course/events/dashboard-kb-workshop-2026-12-26/skill/kb-dashboard/`（`build_dashboard.py`、`source_check.py`、主檔格式說明）

| 步 | 做什麼 | 讓哪些測試變綠 | 完成的定義 | 估時 |
|---|---|---|---|---|
| 1 | `kb_init.py`；把 `build_dashboard.py` 搬進來並讓 `kb_init` 複製一份到知識庫 `_system/bin/` | `unit/test_kb_init.py`（11）、`unit/test_build_dashboard.py`（10） | 兩份測試全綠；知識庫裡的產生器副本用 `python3 -I` 單獨跑得起來 | 1.5 時 |
| 2 | `kb_locate.py` | `unit/test_kb_locate.py`（8） | 全綠；資料區裡只有一個檔、一行字 | 0.5 時 |
| 3 | `scan_env.py`、`migrate_legacy.py` | `unit/test_scan_env.py`（9）、`unit/test_migrate_legacy.py`（8） | 全綠；兩支都不寫來源端任何檔案 | 1 時 |
| 4 | `claude_md_pointer.py` | `unit/test_claude_md_pointer.py`（11） | 全綠；`add` 再 `remove` 之後檔案和原本逐位元組相同 | 0.5 時 |
| 5 | 搬 `my_messages.py`、`source_check.py`；寫 `card_status.py` | `unit/test_my_messages.py`（10）、`unit/test_source_check.py`（4）、`unit/test_card_status.py`（4） | 全綠 | 0.75 時 |
| 6 | `make_review.py` 與 `assets/review-template.html`（含 `--from-rules` 的規則頁） | `unit/test_make_review.py`（12） | 全綠；產出的頁面斷網可開 | 1.5 時 |
| 7 | `rules/default-rules.json`（從已裁決的候選清單取「採納且免費」的條目）；`apply_rules.py` | `unit/test_default_rules.py`（4）、`unit/test_apply_rules.py`（9） | 全綠；到這裡第 1 層 100 條全綠 | 1 時 |
| 8 | 五個 `SKILL.md`；`plugin.json` 補 `author`、版本改成 `0.1.0`、描述改成正式的 | `test_plugin_validate.py`（6） | 第 1、2 層共 106 條全綠；`red_check.py` 此後不再適用 | 1.5 時 |
| 9 | 跑情境測試，照結果調整 skill 的描述與內文 | `evals/run_evals.py`：10 個案例＋4 個對照組 | 先 `--runs 1 --only trigger` 全過，再不帶參數跑一次，最後一行 `EVAL RESULT: PASS` | 1.5 時 |
| 10 | 跑端到端，修到三條路都過 | `e2e/run.sh`：3 條 | 最後一行 `E2E RESULT: PASS (3 scenarios, 0 failed)` | 0.75 時 |

合計約 10.5 時，加上讀規格與回報約 11 時。

### 各步要注意的事

- **第 1 步**：工作坊版的 `build_dashboard.py` 不能原樣搬：它沒有 `--today` 參數（測試每次都帶），結尾印的那行欄位也不同（測試要 `masters= open= review= stray= unread=`，`stray` 是原本 `misplaced` 與 `outside` 的總和）。`--adopt` 模式只能新增 `_system/` 底下的東西，所以產生器副本放 `_system/bin/`，索引在 `index.md` 已經存在時寫到 `_system/index.md`。標記檔是 `_system/ac-stack.json`，內容至少有 `schema`（數字）與 `layout`。
- **第 4 步**：那一行除了路徑，還要用白話寫「什麼時候讀」（測試要求扣掉路徑後至少十個中文字）。一行裡順帶提 `_system/rules.md` 可以，但仍然只能是一行。
- **第 6 步**：審閱頁的回覆文字格式不能變（第一行 `審閱回覆｜標題｜review_id`），第 7 步的 `apply_rules.py` 與付費版都讀它。規則頁（`--from-rules`）不受「最多七題」與「要逐字引用系統卡」兩個限制，那兩條只管一般送審。
- **第 6、7 步的接面**：`apply_rules.py` 只收 `--kb` 與 `--reply`，它得靠回覆第一行的 review_id 找回「那一頁列了哪些規則、各自的建議是什麼」。而 `make_review.py` 只准寫 `_system/taste/reviews/` 底下。所以規則清單要嵌在那一頁裡（或放同資料夾的同名附檔），`apply_rules.py` 從那裡讀；回覆裡的 `01`、`02` 是那一頁的順序。
- **第 7 步**：候選清單在付費版 repo 的 `docs/plans/default-rules-candidates.json`。使用者的裁決如果週日還沒回來，先用候選清單裡 `tier` 是 `free` 且 `rec` 是「採納」的條目，並在回報裡說明這是暫用版本。
- **第 8 步**：skill 裡呼叫腳本一律寫 `${CLAUDE_PLUGIN_ROOT}/scripts/…`；四個對照組要找的段落標題是固定字串（見規格第 9 節），標題要一字不差。setup 結束時要告訴使用者三件事：知識庫在哪、CLAUDE.md 加了哪一行、怎麼拿掉。
- **第 9 步**：這步會用模型額度。對照組失敗有兩種意思：分數沒掉，表示那段說明沒用（刪掉它或改到有用）；原本的案例就沒過，先修案例本身。
- **第 10 步**：需要 Docker。這台機器用 colima，先 `colima start`，跑完 `colima stop`。`--live` 這次不用跑。

### 這台機器上的兩個坑

- 有一個保護機制會擋下「用 shell 指令寫入名叫 `run.sh` 的檔案」（它把檔名誤認成另一個正在執行的腳本）。要改 `run.sh` 時用編輯工具，不要用 heredoc 或 `sed -i`。不過測試本來就不該改，正常不會遇到。
- shell 是 zsh，路徑有萬用字元又沒有符合的檔案時整行會中斷。清理暫存資料夾時寫字面路徑。

## 做完後回報什麼

1. 每一層的指令與最後幾行輸出。
2. 砍掉沒做的項目，以及各自留紅的測試名稱。
3. 懷疑寫錯的測試（哪一條、為什麼、你認為規格的本意是什麼）。哪些測試在動工前驗過、哪些沒有，見下一節。
4. 規格沒寫到、你自己做了決定的地方。

## 動工前驗過什麼

寫完測試後，用一套拋棄式的簡陋腳本（沒有交付、不在 repo 裡）跑過一輪，目的只是確認測試彼此不矛盾、寫得出能過的程式。

| 範圍 | 結果 |
|---|---|
| 第 1 層 100 條 | 全部跑得過。過程中抓到一條寫錯的測試（儀表板「逾期」的檢查和沿用的版面標題衝突），已修正 |
| 第 4 層三條路 | 用簡陋腳本加空殼 skill，在容器裡全部跑得過 |
| 第 3 層的機制 | 用空殼 skill 確認案例檔、評分檔、執行檔都能運作；**案例的行為判定與四個對照組沒有被真的 skill 驗過** |
| 第 2 層 | 沒驗（需要真的 skill 內容） |
| `--live` 端到端 | 從沒跑過 |

所以最可能需要回報「測試寫錯」的地方是第 3 層的四個行為案例與對照組。

## 估算表

| 範圍 | 估時 | 說明 |
|---|---|---|
| 免費版第 1 到 8 步 | 8.25 時 | 有三支腳本可以直接搬，其餘是新的 |
| 免費版第 9、10 步 | 2.25 時 | 時間主要花在等模型與等容器 |
| 付費版全部 | 約 11 時 | 見付費版計畫 |
| 兩個都做完 | 約 22 時 | 所以一天做不完，照開頭的順序砍 |

估時是「模型連續工作的時間」，沒有實測過，誤差可能到一倍。判斷進度請看變綠的測試數，不要看花了多久。
