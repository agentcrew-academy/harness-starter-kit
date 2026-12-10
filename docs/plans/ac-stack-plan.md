# ac-stack 實作計畫（免費版）

> 給週日接手實作的模型。規格在同資料夾的 `ac-stack-spec.md`；付費版的步驟在另一個 repo 的 `docs/plans/ac-stack-pro-plan.md`。
> **規矩只有一條：不改測試。** 覺得某條測試寫錯或互相矛盾，停下來把它列進回報，不要改它、不要跳過它、不要為了讓它過而寫只對測試成立的程式。

## 目標

兩個外掛的測試全部變綠。不依時間做取捨，沒有「可以先不做」的清單。下面的步驟順序只反映依賴關係（後面的步驟要用到前面的產物），不是優先序。

兩個 repo 的先後：先做完這份的第 1 到 9 步，再做付費版；付費版計畫的第 1 步（一行依賴宣告）不依賴任何功能，可以最先做。第 10、11 步（情境測試、端到端）與付費版的同名步驟可以排在最後一起跑。

## 週日開工第一步

在這個 repo 的根目錄：

```bash
git status                                   # 應該在 feature/ac-stack，工作樹乾淨
tests/ac-stack/run_all.sh                    # 第 1、2 層，幾秒；現在應該是 109 + 11 條全部失敗
python3 tests/ac-stack/tools/red_check.py    # 最後一行要是 RED FOR THE RIGHT REASON
```

三個指令的結果都和上面寫的一樣，就開始第 1 步：先讀 `tests/ac-stack/_support.py`（看 `new_kb()` 怎麼叫 `kb_init.py`），再讀 `tests/ac-stack/unit/test_kb_init.py`，然後寫 `plugins/ac-stack/scripts/kb_init.py`。**從它開始是因為幾乎所有其他測試都靠它建測試用的知識庫**，它不存在，後面每一份測試都卡在第一行。

結果和上面寫的不一樣（例如有測試是 error 而不是 failure），先不要寫功能，把差異回報出來。

## 步驟

每一步的做法：先讀那一步的測試檔，寫到那幾條變綠，跑一次 `tests/ac-stack/run_all.sh` 確認前面的沒有壞，然後 commit（一步一個 commit，訊息用 Conventional Commits）。

可以直接參考的舊程式（唯讀，不要改原處）：
- 11/28 工作坊的 skill：`~/claude-course/courses/taste-system-kit/taste-system/`（`make_review.py`、`my_messages.py`、審閱頁模板）
- 12/26 工作坊的 skill：`~/claude-course/events/dashboard-kb-workshop-2026-12-26/skill/kb-dashboard/`（`build_dashboard.py`、`source_check.py`、主檔格式說明）

| 步 | 做什麼 | 讓哪些測試變綠 | 完成的定義 |
|---|---|---|---|
| 1 | `kb_init.py`；把 `build_dashboard.py` 搬進來並讓 `kb_init` 複製一份到知識庫 `_system/bin/` | `unit/test_kb_init.py`（11）、`unit/test_build_dashboard.py`（10） | 兩份測試全綠；知識庫裡的產生器副本用 `python3 -I` 單獨跑得起來 |
| 2 | `kb_locate.py` | `unit/test_kb_locate.py`（8） | 全綠；資料區裡只有一個檔、一行字 |
| 3 | `scan_env.py`、`migrate_legacy.py` | `unit/test_scan_env.py`（9）、`unit/test_migrate_legacy.py`（8） | 全綠；兩支都不寫來源端任何檔案 |
| 4 | `claude_md_pointer.py` | `unit/test_claude_md_pointer.py`（11） | 全綠；`add` 再 `remove` 之後檔案和原本逐位元組相同 |
| 5 | 搬 `my_messages.py`、`source_check.py`；寫 `card_status.py` | `unit/test_my_messages.py`（10）、`unit/test_source_check.py`（4）、`unit/test_card_status.py`（4） | 全綠 |
| 6 | `make_review.py` 與 `assets/review-template.html`（含 `--from-rules` 的規則頁） | `unit/test_make_review.py`（12） | 全綠；產出的頁面斷網可開 |
| 7 | `rules/default-rules.json`（已裁決清單裡層級是免費的 16 條）；`apply_rules.py` | `unit/test_default_rules.py`（4）、`unit/test_apply_rules.py`（9） | 全綠 |
| 8 | 五個 `SKILL.md`；`plugin.json` 補 `author`、版本改成 `0.1.0`、描述改成正式的 | `test_plugin_validate.py`（6） | 全綠；`red_check.py` 此後不再適用 |
| 9 | `tools/build_zip.py`（打包 zip，見規格第 9 節） | `unit/test_build_zip.py`（9）、`test_plugin_zip.py`（5） | 第 1 層 109 條、第 2 層 11 條全綠 |
| 10 | 跑情境測試，照結果調整 skill 的描述與內文 | `evals/run_evals.py`：10 個案例＋4 個對照組 | 先 `--runs 1 --only trigger` 全過，再不帶參數跑一次，最後一行 `EVAL RESULT: PASS` |
| 11 | 跑端到端，修到四條路都過 | `e2e/run.sh`：4 條 | 最後一行 `E2E RESULT: PASS (4 scenarios, 0 failed)` |
| 12 | （2026-12-10 追加，體驗測試後 Dustin 決定）`kb_access.py`：經同意把知識庫加進使用者設定的 `additionalDirectories`；setup 第 8 步多問一次 | `unit/test_kb_access.py`（8）；端到端的開箱流程與「已有自己的設定」那條路都驗這一項 | 第 1 層全綠；端到端四條路全過 |
| 13 | （2026-12-10 追加，Dustin 要錯題本，放免費版由我決定）`lessons.py` 與 `lessons` skill；情境測試加觸發案例、行為案例與「## 他糾正你的時候」對照組 | `unit/test_lessons.py`（11）、`test_plugin_validate.py` 的 skill 清單加一個 | 第 1、2 層全綠；haiku 跑情境測試 `EVAL RESULT: PASS` |

### 各步要注意的事

- **第 1 步**：工作坊版的 `build_dashboard.py` 不能原樣搬：它沒有 `--today` 參數（測試每次都帶），結尾印的那行欄位也不同（測試要 `masters= open= review= stray= unread=`，`stray` 是原本 `misplaced` 與 `outside` 的總和）。`--adopt` 模式只能新增 `_system/` 底下的東西，所以產生器副本放 `_system/bin/`，索引在 `index.md` 已經存在時寫到 `_system/index.md`。標記檔是 `_system/ac-stack.json`，內容至少有 `schema`（數字）與 `layout`。
- **第 4 步**：那一行除了路徑，還要用白話寫「什麼時候讀」（測試要求扣掉路徑後至少十個中文字）。一行裡順帶提 `_system/rules.md` 可以，但仍然只能是一行。
- **第 6 步**：審閱頁的回覆文字格式不能變（第一行 `審閱回覆｜標題｜review_id`），第 7 步的 `apply_rules.py` 與付費版都讀它。規則頁（`--from-rules`）不受「最多七題」與「要逐字引用系統卡」兩個限制，那兩條只管一般送審。
- **第 6、7 步的接面**：`apply_rules.py` 只收 `--kb` 與 `--reply`，它得靠回覆第一行的 review_id 找回「那一頁列了哪些規則、各自的建議是什麼」。而 `make_review.py` 只准寫 `_system/taste/reviews/` 底下。所以規則清單要嵌在那一頁裡（或放同資料夾的同名附檔），`apply_rules.py` 從那裡讀；回覆裡的 `01`、`02` 是那一頁的順序。
- **第 7 步**：規則已經裁決完（2026-12-10），定案清單在付費版 repo 的 `docs/plans/default-rules-candidates.json`。取 `tier` 是 `free` 的 16 條，`rec` 照抄（那是學員預設看到的選項），`group` 欄位不用帶。
- **第 8 步**：skill 裡呼叫腳本一律寫 `${CLAUDE_PLUGIN_ROOT}/scripts/…`；四個對照組要找的段落標題是固定字串（見規格第 10 節），標題要一字不差。setup 結束時要告訴使用者三件事：知識庫在哪、CLAUDE.md 加了哪一行、怎麼拿掉。
- **第 9 步**：`build_zip.py` 放在 repo 根目錄的 `tools/`，不在外掛裡（它是發版工具，不該送到學員電腦）。zip 裡的 `marketplace.json` 是重新產生的，只列 `ac-stack` 一筆，市集名稱不變。時間戳要固定，同樣的內容打出來的 zip 要逐位元組相同。版本是 `0.0.0` 時拒絕打包。
- **第 10 步**：這步會用模型額度。對照組失敗有兩種意思：分數沒掉，表示那段說明沒用（刪掉它或改到有用）；原本的案例就沒過，先修案例本身。
- **第 11 步**：需要 Docker。這台機器用 colima，先 `colima start`，跑完 `colima stop`。`--live` 這次不用跑。

### 這台機器上的兩個坑

- 有一個保護機制會擋下「用 shell 指令寫入名叫 `run.sh` 的檔案」（它把檔名誤認成另一個正在執行的腳本）。要改 `run.sh` 時用編輯工具，不要用 heredoc 或 `sed -i`。不過測試本來就不該改，正常不會遇到。
- shell 是 zsh，路徑有萬用字元又沒有符合的檔案時整行會中斷。清理暫存資料夾時寫字面路徑。

## 做完後回報什麼

1. 每一層的指令與最後幾行輸出。
2. 還沒變綠的測試（如果有）：哪一條、卡在哪裡。
3. 懷疑寫錯的測試（哪一條、為什麼、你認為規格的本意是什麼）。哪些測試在動工前驗過、哪些沒有，見下一節。
4. 規格沒寫到、你自己做了決定的地方。

## 動工前驗過什麼

寫完測試後，用一套拋棄式的簡陋腳本（沒有交付、不在 repo 裡）跑過一輪，目的只是確認測試彼此不矛盾、寫得出能過的程式。

| 範圍 | 結果 |
|---|---|
| 第 1 層 109 條 | 全部跑得過。過程中抓到一條寫錯的測試（儀表板「逾期」的檢查和沿用的版面標題衝突），已修正 |
| 第 2 層的 zip 安裝 5 條 | 全部跑得過（真的 `claude plugin` 指令、拋棄式設定資料夾） |
| 第 4 層四條路 | 用簡陋腳本加空殼 skill，在容器裡全部跑得過 |
| 第 3 層的機制 | 用空殼 skill 確認案例檔、評分檔、執行檔都能運作；**案例的行為判定與四個對照組沒有被真的 skill 驗過** |
| 第 2 層的外掛驗證 6 條 | 沒驗（需要真的 skill 內容） |
| `--live` 端到端 | 從沒跑過 |

所以最可能需要回報「測試寫錯」的地方是第 3 層的四個行為案例與對照組。
