# ac-stack 規格（免費版）

> 版本：2026-12-10 第二版（加入 zip 安裝；兩個市集、排程後端、預設規則都已定案）。實作者：週日（2026-12-13）接手的模型。
> 讀法：這份文件講「要做出什麼」與「為什麼這樣切」。每個行為的精確定義在測試裡，兩者不一致時以測試為準並回報。
> 付費版 `ac-stack-pro` 的規格在另一個 repo 的 `docs/plans/ac-stack-pro-spec.md`，這裡只寫免費版與兩者的接面。

## 0. 一段話

`ac-stack` 是一個 Claude Code 外掛。裝好後跑一次設定，它會（徵得同意後）從訪談與本機對話紀錄整理出一張「系統卡」，在使用者自己選的資料夾建一個純文字知識庫，在使用者的 `CLAUDE.md` 加一行指向系統卡，最後請使用者逐條決定要不要採納一份預設規則。之後它提供五件事：送審（把要使用者判斷的事做成審閱頁）、知識庫整理、儀表板、系統卡更新、錯題本（使用者糾正過的錯記下來，同一種錯在兩個不同日子出現就問要不要寫成規則）。**所有個人資料都在使用者的知識庫裡，外掛只記得知識庫在哪；外掛關掉或移除後，知識庫、系統卡和那一行指標照常能用。**

## 1. 架構圖

```
使用者的電腦
│
├─ Claude Code 外掛（可關、可移除、更新時整包換掉）
│   plugins/ac-stack/
│   ├─ skills/ setup · review · kb · dashboard · card · lessons  ← 對話流程（說明書）
│   ├─ scripts/ *.py                                       ← 所有會寫檔的動作（可單獨測）
│   ├─ assets/ 審閱頁模板                                   ← 靜態檔
│   └─ rules/default-rules.json                            ← 預設規則（資料）
│
├─ 外掛資料區（官方提供，更新時保留）
│   ${CLAUDE_PLUGIN_DATA}/kb-location                      ← 只有一行：知識庫的絕對路徑
│
├─ 使用者的 CLAUDE.md
│   … 使用者原本的內容，一個位元組都不動 …
│   <一行帶標記的指標：每次對話開始先讀 <知識庫>/_system/taste/system-card.md；被糾正時記進錯題本>
│
└─ 使用者的知識庫（使用者選的資料夾，例如 my-kb/；純 markdown，Obsidian 可開）
    ├─ index.md                 總索引
    ├─ projects/*.md            專案主檔（待辦只寫在這裡）
    ├─ sources/                 原始資料（只讀）
    ├─ outputs/                 產出
    ├─ dashboard/index.html     儀表板（產生的，不手改）
    └─ _system/
        ├─ ac-stack.json        標記檔：{"schema":1,"layout":"new"|"adopted",…}
        ├─ taste/system-card.md 系統卡（主卡）
        ├─ taste/…              證據卡、reviews/*.html 審閱頁
        ├─ taste/lessons.md     錯題本（使用者糾正過的錯）
        ├─ rules.md             使用者採納的規則（外掛只管標記區塊內；錯題本升級的規則接在區塊後）
        ├─ rules-state.json     每條規則的採納狀態與是誰決定的
        └─ bin/build_dashboard.py  儀表板產生器的副本（外掛移除後仍可刷新）
```

資料只往一個方向流：**外掛 → 知識庫**。知識庫裡沒有任何檔案指回外掛的安裝位置（測試 E2 逐檔檢查）。

## 2. 目錄（這個 repo）

```
.claude-plugin/marketplace.json     市集（名稱 agentcrew-harness，已含 ac-stack 一筆）
plugins/ac-stack/
  .claude-plugin/plugin.json        目前是骨架（version 0.0.0，無 author）
  skills/<setup|review|kb|dashboard|card|lessons>/SKILL.md
  scripts/                          見第 5 節
  assets/review-template.html
  rules/default-rules.json
  evals/<案例>/                      第三層情境測試的案例（已寫好）
tests/ac-stack/                     四層測試（已寫好，全紅）
docs/plans/                         這份規格與實作計畫
```

免費版**不帶** hook、MCP server、`bin/`、monitor：關掉就是一步，沒有東西留在背景（測試 A1）。另外，帶 `bin/` 的外掛在 claude.ai 與 Cowork 不會安裝，這也是不放的理由。

## 3. 資料流

### 3.1 設定（`/ac-stack:setup`）

設定寫成「做完時要成立的事」，不寫步驟（Dustin 2026-12-15 拍板，起因是 Vincent 第一堂：一口氣裝完的指示和一步一停的流程打架，偏好沒問、功能沒講）。`setup_state.py check` 逐項判紅綠，全綠才算完成；模型怎麼做到由它決定，原則是查得到的不問、最後一頁再請他確認。

| 終態項目 | 成立的樣子 | 寫到哪 |
|---|---|---|
| 知識庫 | 有筆記庫就沿用（`--adopt`），沒有就新建 | 知識庫、外掛資料區一行 |
| 整併與還原點 | 重複合併、衝突以新的為準；拿不準的前五條進開始使用頁，其餘列「我的判斷，可以推翻」；Claude 記憶檔改成指向知識庫；之前留固定還原點，紀錄寫 `_system/migration.md` | 知識庫、記憶檔 |
| 系統卡 | 從紀錄寫，存了再請他挑「哪一句不像你」 | `_system/taste/` |
| 決策分流表 | 單向門（先問）與雙向門（做了再報），每個功能都讀 | `_system/doors.md` |
| 預設規則 | 模型先替他判斷，用審閱回覆格式寫入；拿不準的記成等他回答 | `_system/rules.md`、`rules-state.json` |
| 儀表板 | 預設三區（等你驗收、今天要你處理、在等別人），其餘摺起來，頂端是功能燈號 | `dashboard/index.html` |
| CLAUDE.md 指標、讀取許可 | 直接加（開場已預告確認框）；他拒絕就 `mark --decline`，不算缺 | 他的 CLAUDE.md 一行、settings.json 一項 |
| 開始使用頁 | 要你拍板（0–5 題）、你的一天（真實截圖或簡單示意圖）、已照辦清單（每件附怎麼退） | `_system/taste/reviews/*-start-*.html` |
| 起始日 | 每日小卡與第七天健檢從這天算 | `_system/config.json` |

整個設定只停一次：開場那則訊息講找到什麼、會怎麼沿用、預告確認框，並問能不能讀對話紀錄。其餘做完列進已照辦清單。已設定過的人重跑設定只補紅的項目。也裝了 ac-stack-pro 時，免費版做到開始使用頁之前接 `ac-stack-pro:setup`，它做完回來做開始使用頁；對他講話不分免費、付費。

### 3.2 送審（`/ac-stack:review`）

AI 先自己篩：能查證、能回復的直接做掉並列清單；只有要使用者判斷的才送審，**一次最多七題**（腳本強制）。有系統卡時，每題的理由要逐字引用系統卡原文（腳本驗證引文真的在卡裡）。審閱頁存進知識庫 `_system/taste/reviews/`，使用者點選後複製文字貼回對話。**免費版到此為止，不記判例**；記判例、查先例、自動做掉是付費版的事。

### 3.3 知識庫、儀表板、系統卡

- `/ac-stack:kb`：建立專案主檔、把散落的待辦收回主檔、更新索引。規則：一件事只記一處、待辦只在 `projects/*.md` 的「待辦」段。
- `/ac-stack:dashboard`：`build_dashboard.py` 只讀 `projects/*.md`，只寫 `dashboard/index.html`。
- `/ac-stack:card`：`card_status.py` 看卡片是否到了複查日；更新時走和設定同一套同意流程。

## 4. 元件與官方零件對應

| 我們的元件 | 用的官方零件 | 為什麼 |
|---|---|---|
| 六個指令 | 外掛 `skills/<name>/SKILL.md`（叫用名 `ac-stack:<name>`） | 官方建議新外掛用 skills；也是 Agent Plugins 標準的共同格式，Codex、Cursor 讀同一份 |
| 會寫檔的動作 | `scripts/*.py`，skill 以 `${CLAUDE_PLUGIN_ROOT}/scripts/…` 呼叫 | 可以不經模型單獨測；安裝路徑每次更新會變，所以一律用這個變數 |
| 記住知識庫位置 | `${CLAUDE_PLUGIN_DATA}/kb-location` | 見第 6 節 |
| 讓 AI 每次都認識使用者 | 使用者 `CLAUDE.md` 的一行 | 已拍板：不用 SessionStart 注入。一行文字在外掛移除後照樣有效 |
| 預設規則 | `rules/default-rules.json`（資料）＋知識庫 `_system/rules.md` | 規則是使用者的設定，放知識庫；外掛只帶「出廠值」 |
| 發布 | `.claude-plugin/marketplace.json`，來源 `./plugins/ac-stack` | 沿用 repo 既有市集 `agentcrew-harness` |
| 測試 | `claude plugin validate --strict`、`claude plugin eval` | 官方工具，見第 9 節 |

### 4.1 給其他工具留的位置（v1 不做，只是不擋路）

| 對象 | 留了什麼 |
|---|---|
| Codex、Cursor | skill 是標準格式；腳本不依賴 Claude Code 專屬環境變數（位置用參數傳）；之後各加一份 `.codex-plugin/plugin.json`、`.cursor-plugin/plugin.json` 即可 |
| mod（改介面） | 儀表板與審閱頁是知識庫裡的靜態 HTML，mod 可以直接嵌 |
| 派工自動化 | 專案主檔的待辦行有固定欄位（`誰:AI`、`期限:`、`等:`），之後的派工工具讀同一格式 |

## 5. 腳本合約

每支腳本對應一份測試檔，細節以測試為準。共同規定：只用 Python 標準庫；失敗時非零結束碼並在 stderr 講原因；除了下表「寫到哪」之外不寫任何地方。

| 代號 | 腳本 | 指令 | 寫到哪 | 重點 |
|---|---|---|---|---|
| D1 | `kb_locate.py` | `set\|get\|clear --data-dir D [--kb K] [--cwd C]` | `D/kb-location` | 不是知識庫拒絕（2）；沒設定過（3）；知識庫搬走了（4，stderr 帶舊路徑，不重建）；沒設定但人站在知識庫裡時，往上找標記檔也認得 |
| K1/K2 | `kb_init.py` | `--kb K [--adopt] --today D` | 知識庫 | 輸出 JSON（`layout`、`created`）；非空資料夾沒加 `--adopt` 拒絕（2）；不准建在外掛資料夾裡（2）；`--adopt` 只新增 `_system/` 底下的檔，既有檔逐位元組不變；既有 `index.md` 被佔用時索引寫到 `_system/index.md`；重跑不變 |
| K3 | `source_check.py` | `snapshot\|check` | 知識庫內的快照 | 證明使用者的原始資料夾只被讀過 |
| C1 | `scan_env.py` | `--home H [--vault V …]` | 不寫 | 輸出 JSON：`claude_md`、`skills`、`hooks`、`obsidian_vaults`（指定的加上 Obsidian 自己記錄開過的）、`memory`（各專案記憶檔數量）、`logs`（對話紀錄數量與日期範圍，不打開）、`legacy_taste_system`、`conflicts`（種類：`legacy-taste-system`、`claude-md-legacy-block`、`unreadable-settings`）；只看指定的地方 |
| D2 | `kb_access.py` | `preview\|add\|remove\|status --settings F --kb K` | 使用者層級的 `settings.json` | 只動 `permissions.additionalDirectories` 裡知識庫那一項（存成解析後的絕對路徑）；其他鍵與值不變；重複加等於加一次；`remove` 只拿掉那一項，因此變空的 `additionalDirectories`、`permissions` 一併拿掉；不是知識庫（沒有 `_system/ac-stack.json`）拒絕（2）；設定檔不是 JSON 物件、`permissions` 不是物件、`additionalDirectories` 不是清單都拒絕（2），一個位元組都不寫；`preview`、`status` 不寫 |
| P1 | `claude_md_pointer.py` | `preview\|add\|remove\|status --file F [--kb K]` | 使用者的 CLAUDE.md | 只加一行、帶標記 `ac-stack:pointer`；其餘逐位元組不變；重複加等於加一次；換知識庫是取代那一行；`remove` 還原成原本的位元組；知識庫沒有系統卡時拒絕（2） |
| M1 | `migrate_legacy.py` | `detect\|migrate --home H [--kb K]` | 知識庫 `_system/taste/` | 來源不動；不搬 `_work/`；目的地有同名不同內容就整批不搬（5）；沒有舊資料（3）；輸出要使用者自己執行的移除指示 `remove_yourself` |
| S1 | `my_messages.py` | 沿用 11/28 版 | 不寫 | 只留使用者親手打的字，程式產生的內容全部丟掉 |
| S2 | `card_status.py` | `--kb K --today D` | 不寫 | JSON：`exists`、`due`、`next_review` |
| R1 | `make_review.py` | `ITEMS.json --kb K`；`--from-rules RULES.json --kb K`；`--start START.json --kb K` | 知識庫 `_system/taste/reviews/<review_id>.html` | 最後一行印出頁面路徑；超過七題拒絕；規則頁不受七題與引用系統卡的限制，並把規則清單嵌在頁面裡給 `apply_rules.py` 讀；頁面離線可開、內文不能破壞頁面、腳本是合法 JavaScript；有系統卡時每題要有 `because` 與逐字的 `card.quote`；`--start` 是開始使用頁：0–5 題且免引用系統卡、`story` 1–12 幕（圖片嵌成 data URI、限 2 MB）、`done` 每件要有 `undo`，沒有題目時不顯示回覆工具列 |
| R2 | `apply_rules.py` | `--kb K --reply REPLY.txt` | 知識庫 `_system/rules.md`、`_system/rules-state.json` | 回覆格式沿用 11/28 審閱頁；只管 `<!-- ac-stack:rules:start -->` 到 `end` 之間；使用者選過的不被後來的預設蓋掉；只寫意見沒選的題目放進輸出的 `ask`，不代猜（同一題又選又問算問；題號或規則編號都認，項目符號與段內空行不影響）；讀不懂的編號行列在 `ignored` 回報，不默默吞掉；別頁的回覆拒絕（2） |
| R3 | `rules/default-rules.json` | （資料） | | `version` 形如 `2026.12`；恰好 16 條；每條有 `id`、`title`、`text`、`why`、`rec`、`tier: "free"`；不含任何私人資訊 |
| B1 | `build_dashboard.py` | `<kb> --today D` | 知識庫 `dashboard/index.html` | stdout 一行 `masters= open= review= stray= unread= unreadable= no_todo_section=`；讀不到任何主檔或任何主檔都沒有待辦段時 `unreadable=1`、多印一行 `warning=`，頁面頂端明說讀不到而不是顯示 0 條；段落名稱（`todo_section` 等）可填一個或多個；開頭沒有 `status` 時讀標題下第一段的 `狀態:` 或「## 狀態」段的第一行；「今天要你處理」只先顯示 `focus_limit`（預設 5）條、其他待辦清單 `list_limit`（預設 10）條（專案表不摺），其餘收進點開才展開的摺疊；`projects/` 可以是指向他原主檔資料夾的轉接資料夾；知識庫內 `_system/bin/` 的副本要能不靠外掛單獨跑；知識庫裡有他自己的 `dashboard/build.py`（例如工作坊 skill 帶他改過的產生器）時，原樣轉交給它跑（呼叫端是隔離模式就照樣隔離）；它成功就到此為止，失敗就在 stderr 印 `owner-builder-failed=<碼>` 再照原版產生，頁面不會默默停在舊的；本支就是那份、或已經是轉交進來的（環境變數 `AC_STACK_DELEGATED`）時不再轉交（排程與早晨派工刷新儀表板都走這裡，不會蓋掉他加的區塊） |
| B3 | `build_dashboard.py` 精簡版面 | （同 B1） | （同 B1） | 預設 `layout: minimal`：只先顯示等你驗收、今天要你處理、在等別人三區，其餘收進「展開全部」；他在設定檔自己選過 `blocks` 就照全版；頂端列功能燈號（系統卡、決策分流、錯題本、判例簿、背景工作、還原點）；`_system/inbox/` 的通知併進等你驗收，`day-card.md` 是頂端的每日小卡 |
| S3 | `setup_state.py` | `check --kb K [--pro]`；`mark --kb K [--started D] [--logs yes\|no] [--decline\|--accept pointer\|access] [--skip START:END]` | `mark` 只寫 `_system/config.json` | `check` 印 JSON（`ok`、`items[key,name,ok,detail,fix]`、`features`），有紅的結束碼 1，不寫任何檔；拒絕加 CLAUDE.md 指標或讀取許可算已定；`--pro`（或付費版已安裝）加背景工作與補記兩項；`--skip` 記他不要讀的日期，付費版整理也照辦；`mark --started` 只記第一次 |
| V1/V2 | `snapshot.py` | `take --kb K [--label L] [--keep 14] [--pin]`；`list`；`restore --id ID [--yes]` | git：隱藏參照 `refs/ac-stack/`（不動他的分支與暫存區）；沒有 git：知識庫旁 `<名>-ac-stack-backups/` 的 zip | 輪替留最新 N 份，固定的不刪；還原前先存一份現狀，還原不刪檔、多出的列在 `extra` |
| L1–L4 | `lessons.py` | `init\|add\|seen\|list\|due\|decide --kb K` | 知識庫 `_system/taste/lessons.md`；`decide --accept` 另寫 `_system/rules.md` 標記區塊之後的「## 從錯題本來的規則」 | L1：`add` 給新編號（`L-0001` 起、刪掉也不重用），缺標題或「以後怎麼避免」拒絕（2）；L2：`seen` 記到第二個不同日子就變「等你決定」，同一天重複不算；L3：`decide --accept` 只在標記區塊之後追加一行規則，區塊內逐位元組不變，`--decline` 只改狀態；L4：只見過一天、超過 60 天的「觀察中」在下次 `add`／`seen` 時移除並列在 `dropped`；不是知識庫、編號不存在都拒絕（2） |
| A1 | （外掛本身） | `claude plugin validate --strict` | | 六個 skill 都在；skill 指到的檔都存在；不寫死安裝路徑；版本不是 0.0.0 |
| E1 | 情境測試 | `tests/ac-stack/evals/run_evals.py` | | 每個指令觸發對的 skill；無關請求不觸發；設定與審閱另有四個「拿掉一段說明」的對照組（第 10 節） |
| E2 | 端到端 | `tests/ac-stack/e2e/run.sh` | | 乾淨環境四條路（第 10 節） |
| Z1 | `tools/build_zip.py`（repo 根目錄，不在外掛裡） | `--out DIR [--repo REPO]` | `DIR/ac-stack-<版本>.zip` | 最後一行印出 zip 路徑；內容與規矩見第 9 節 |
| Z2 | zip 的安裝行為 | `tests/ac-stack/test_plugin_zip.py` | | 解壓後一行裝好；蓋過去能更新；和 repo 來源互換只有一份；資料區保留（第 9 節） |

**預設規則已定案（Dustin 2026-12-10 裁決）**：定案清單在付費版 repo 的 `docs/plans/default-rules-candidates.json`，共 34 條，免費 16 條、付費 18 條。`rules/default-rules.json` 就是其中層級是免費的 16 條，`rec` 照抄（那是學員在審閱頁預設看到的選項）。

## 6. 設定值（userConfig）：為什麼不用

外掛需要記住的只有一件事：知識庫在哪。官方有兩個地方可以放，選了**外掛資料區的指標檔**：

| | `userConfig`（type: directory） | `${CLAUDE_PLUGIN_DATA}/kb-location`（選這個） |
|---|---|---|
| 什麼時候問使用者 | 啟用外掛的當下就跳出輸入框 | 設定對話進行到「選知識庫」那步才決定 |
| 和我們流程合不合 | 不合：那時還沒掃描、還沒解釋，使用者不知道該填什麼，「沿用現有資料夾」也還沒問 | 合 |
| 好不好測 | 值存在 Claude Code 的設定檔裡，腳本要靠環境變數才拿得到 | 一個檔案一行字，腳本直接讀寫 |
| 換到 Codex、Cursor | 各家寫法不同 | 檔案到哪都一樣 |
| 外掛被移除後重裝 | 值可能還在也可能不在 | 資料區預設會被清掉，所以加了第二條路：人站在知識庫裡時，往上找 `_system/ac-stack.json` 就認得，不必重新設定 |

所以 `plugin.json` **不宣告 `userConfig`**。指標檔只有一行絕對路徑，資料區裡不放別的東西（測試 D1 檢查）。

## 7. 兼容與移除

### 7.1 進場時不踩到既有的東西

| 使用者已經有 | 我們怎麼做 | 測試 |
|---|---|---|
| 自己的 `CLAUDE.md` | 原內容不動，只在同意後加一行；沒有結尾換行也不會黏到最後一行 | P1、E2 |
| 自己的 hook、權限設定、skill | 只讀來列清單；`settings.json` 只在使用者同意時加知識庫資料夾那一項（D2），他的 hook、權限規則與其他設定一律不動 | C1、D2、E2 |
| Obsidian vault 或其他筆記資料夾 | 可選「沿用」：只新增 `_system/`，既有檔案不搬、不改、不改名 | K2、E2 |
| 11/28 工作坊的 `taste-system` | 問要不要搬；複製不是搬移，舊資料夾留給使用者自己刪 | M1、E2 |
| 舊 skill 寫進 CLAUDE.md 的那段 | 列為衝突告訴使用者，由使用者自己刪（那是使用者的檔案） | C1、E2 |

### 7.2 外掛能寫的地方

1. 外掛自己的資料區（一行路徑）。
2. 使用者選的知識庫（錯題本 `_system/taste/lessons.md`、它升級的規則寫在 `_system/rules.md` 標記區塊之後，都算這一處）。
3. 使用者 `CLAUDE.md` 的那一行。
4. 使用者 `settings.json` 裡讓 AI 讀知識庫的那一項（Dustin 2026-12-10 決定開這一項，因為一週日常的體驗測試裡，學員每次重新打開 Claude 都被英文權限框嚇到）。
5. 還原點：知識庫在 git 裡時是 `refs/ac-stack/` 底下的隱藏參照；不在 git 裡時是知識庫旁邊的 `<名>-ac-stack-backups/` 資料夾。
6. 整併時的 Claude 記憶檔：內容搬進知識庫後改成一行指向知識庫。

3、4 從 2026-12-15 起改成直接做、做了列進已照辦清單（開場預告 Claude 會跳確認框，他在框上拒絕就記成不加）；之前是先給看、同意才加。理由：寫這兩處 Claude 本來就會跳確認框，再問一次是重複打擾，而且兩處都能一句話拿掉。

付費版多一處：本機排程（也要明確同意），見付費版規格。

### 7.3 關掉、移除之後

| 動作 | 之後還能用的 | 留下什麼 |
|---|---|---|
| 關掉（disable） | 知識庫、系統卡、CLAUDE.md 指標、規則檔、儀表板（用知識庫裡的產生器副本刷新） | 全部都留著，重新打開不必再設定 |
| 移除（uninstall） | 同上 | 知識庫與 CLAUDE.md 那一行留著（那是使用者的）；外掛資料區被官方清掉 |
| 想連那一行也拿掉 | | 移除前跑 `claude_md_pointer.py remove`，或自己刪那一行；setup 結束時要把這句寫給使用者看 |
| 想連讀取許可也拿掉 | | 移除前跑 `kb_access.py remove`，或自己從設定檔刪掉那一項；setup 結束時一併講 |
| 之後又裝回來 | 站在知識庫裡叫用，自動認得，不重建 | |

## 8. 兩個外掛怎麼接

**已定案（Dustin 2026-12-10 同意）：兩個市集，付費版用跨市集白名單依賴免費版。**

- 付費版依賴免費版：付費版的 `plugin.json` 宣告 `dependencies: [{"name": "ac-stack", "marketplace": "agentcrew-harness"}]`，付費版市集宣告 `allowCrossMarketplaceDependenciesOn: ["agentcrew-harness"]`。
- 為什麼不是「同一個市集加 git-subdir」：實測過，先裝免費版再裝付費版會裝出兩份 `ac-stack`（各屬一個市集）。跨市集白名單在兩種安裝順序下都只有一份。細節與測試在付費版規格 N1。
- 所以**這個 repo 的市集名稱 `agentcrew-harness` 與外掛名稱 `ac-stack` 是對外合約，不能改**。
- 付費版不重做設定：它用同一個知識庫、同一張系統卡，只在 `_system/` 底下多放自己的檔案。

## 9. 從 zip 安裝

付費學員的主要交付路徑之一：不需要 GitHub 帳號，也不需要私有 repo 的讀取權限。兩個外掛各出一個 zip。

### 9.1 官方依據

| 官方說法 | 出處 |
|---|---|
| `claude plugin marketplace add` 可以收本機資料夾路徑（`./path`、`/path`、`~/path`），資料夾裡要有 `.claude-plugin/marketplace.json` | https://code.claude.com/docs/en/plugins/cli-reference.md |
| 從本機路徑加入的市集，裡面用相對路徑列的外掛是就地載入：每次開新對話都讀當下的檔案，不看版本號，改了不必升版 | https://code.claude.com/docs/en/plugins/loading.md |
| 同一個名稱的市集，一個使用者只能登記一個 | https://code.claude.com/docs/en/plugins/marketplace-reference.md |
| `--plugin-dir` 可以直接吃資料夾或 `.zip`，但只在那一次對話有效，不算安裝 | https://code.claude.com/docs/en/plugins/cli-reference.md |
| `marketplace remove` 會連同解除安裝該市集的外掛並刪掉外掛資料區 | https://code.claude.com/docs/en/plugins/cli-reference.md |

所以 zip 走「解壓成一個資料夾，把那個資料夾當成本機市集加入」。**不用 `--plugin-dir x.zip`**：它每次對話都要重打，關掉對話就沒了，不符合「裝一次」的需求。

### 9.2 zip 長什麼樣子（Z1）

檔名 `ac-stack-<版本>.zip`，解壓後是單一資料夾 `ac-stack/`：

```
ac-stack/
  .claude-plugin/marketplace.json   重新產生的：市集名稱仍是 agentcrew-harness，只列 ac-stack 一筆，來源 ./plugins/ac-stack
  INSTALL.md                        安裝、更新、移除各一行指令，寫明版本號
  LICENSE                           repo 有就帶
  plugins/ac-stack/**               外掛本體
```

- **市集名稱不能換**。付費版的依賴寫死 `ac-stack@agentcrew-harness`，zip 裡的市集換了名字，付費版就找不到它。
- **不夾帶**：`tests/`、`docs/`、repo 裡其他外掛、外掛底下的 `evals/`、`_deps/`、`results/`、`__pycache__`、`.pyc`、`.git`、`.env*`、`.DS_Store`。
- 版本是 `0.0.0`（骨架）時拒絕打包，結束碼 2。
- 同樣的內容打兩次，zip 逐位元組相同（時間戳固定、順序固定），學員回報問題時可以用雜湊值確認拿到的是哪一包。
- 打包不改 repo 裡任何檔案。

### 9.3 一行安裝指令

解壓後，在 zip 所在的資料夾（例如「下載」）打：

```
claude plugin marketplace add ./ac-stack && claude plugin install ac-stack@agentcrew-harness
```

`INSTALL.md` 必須逐字含這一行。它還必須寫明：**解壓出來的資料夾不要刪、不要移**（市集登記的是這個路徑）。

### 9.4 兩個 zip 之間的依賴

付費 zip 解壓成 `ac-stack-pro/`，是另一個市集（`agentcrew-pro`），白名單照舊指向 `agentcrew-harness`。兩個資料夾各自是一個本機市集，依賴的解法和 git 安裝完全一樣，沒有特例。付費版 `INSTALL.md` 的一行是：

```
claude plugin marketplace add ./ac-stack && claude plugin marketplace add ./ac-stack-pro && claude plugin install ac-stack-pro@agentcrew-pro
```

付費 zip **不夾帶免費版**（夾帶就會回到「裝出兩份」的老問題），所以付費學員會拿到兩個 zip。細節與測試在付費版規格 Z3。

### 9.5 怎麼更新

把新的 zip 解壓，**蓋過同一個資料夾**，然後：

```
claude plugin marketplace update agentcrew-harness
claude plugin update ac-stack@agentcrew-harness
```

- 每次發版都要升版本號，zip 檔名帶版本，學員才分得出新舊。
- 官方文件說本機路徑的外掛就地載入、不被版本號鎖住；但在這台機器實測（2.1.341），`plugin install` 之後 `plugin list` 顯示的安裝位置在快取資料夾。所以**不依賴「蓋過去就自動生效」**，更新一律請學員打上面兩行。測試驗的是：蓋過去加這兩行之後，版本確實變成新的。
- 不要叫學員用 `marketplace remove` 再重加：那會刪掉外掛資料區（裡面記著知識庫在哪）。知識庫本身不受影響，站在知識庫裡叫用仍然認得（第 6 節的備援），但沒有必要多繞一圈。

### 9.6 zip 和 git 互換會不會裝出兩份

不會。同名市集只能登記一個；對同一個名稱再 `marketplace add` 一次別的來源，實測結果是把來源換掉（訊息：`was already added from … and now points at …`），已安裝的外掛改從新來源更新，仍然只有一份。外掛資料區在換來源後保留。換完之後照 9.5 的兩行更新一次。

**一個要寫進 `INSTALL.md` 的例外**：已經用 git 加過 `agentcrew-harness`、而且在用裡面其他外掛（例如 `claim-guard`）的人，不要用免費版的 zip。zip 裡的市集只列 `ac-stack`，把來源換過去之後，其他外掛就收不到更新了。這種人直接 `claude plugin install ac-stack@agentcrew-harness`。

### 9.7 測試

| 條目 | 測試 | 條數 |
|---|---|---|
| Z1 zip 的內容 | `unit/test_build_zip.py` | 9 |
| Z2 安裝、更新、互換 | `test_plugin_zip.py`（真的 `claude plugin` 指令，拋棄式設定資料夾） | 5 |
| 端到端 | `e2e/chain.py` 的 `from_zip`：解壓→一行安裝→設定→審閱→關掉→移除→刪掉解壓的資料夾→知識庫與指標還能用 | 1 條路 |

沒驗到的：真正的 git 來源（測試用 repo 的本機資料夾當替身）。

Windows 實機（2026-12-10，GitHub Actions `windows-latest`，Python 3.12，系統編碼 cp1252）：PowerShell 7 一行指令照打就裝好兩個外掛；PowerShell 5.1 照預期在 `&&` 報錯，拆開一段一段打就裝好。另外兩件事：在「命令提示字元」裡，帶引號的路徑會連引號一起傳給 `claude`（npm 裝的 `claude.cmd`），被當成無效來源，所以 INSTALL.md 的 `./ac-stack` 不加引號；外掛的腳本一律用 UTF-8 輸出，否則 Windows 管線預設的系統編碼印不出中文，會直接當掉。

## 10. 測試（四層）

| 層 | 數量 | 指令 | 說明 |
|---|---|---|---|
| 1 單元 | 177 條 | `tests/ac-stack/run_all.sh unit` | 每支腳本一份；只透過指令列與檔案檢查，改寫內部不會壞 |
| 2 驗證與 zip 安裝 | 11 條 | `tests/ac-stack/run_all.sh validate` | `claude plugin validate --strict`（6）與 zip 安裝（5） |
| 3 情境 | 13 個案例＋4 個對照組 | `tests/ac-stack/run_all.sh eval` | 用模型額度；`--runs 1 --only trigger` 是省錢跑法 |
| 4 端到端 | 4 條路（加 `--live` 多 1 條） | `tests/ac-stack/run_all.sh e2e` | Docker；免登入 |

- **對照組**：把 skill 的某一段說明拿掉再跑同一個案例，分數要掉 0.3 以上，證明那段文字真的有用。四段標題固定：`## 讀對話紀錄前先取得同意`、`## 先掃描現有環境`（setup）、`## 送審前先篩選`、`## 免費版不記判例`（review）。錯題本的 `## 他糾正你的時候` 不做對照組：那段是做法（JSON 欄位、回話怎麼說、什麼時候問），「第二天再犯要問」這條規矩錯題本檔頭也寫給使用者看了，拿掉那段分數只掉到 0.78–0.83，模型會自己湊一套步驟頂替，分數看不出差別；改由兩個錯題本情境案例（第一次自動記、第二天再犯要問）守住結果。如果實作時發現不靠那段文字也做得到，把那段刪掉，對照組一樣算過。
- **端到端為什麼選 Docker 而不是新開 macOS 帳號**：一個指令就能跑、每次都是全新環境、不需要管理員權限、CI 也能跑。代價是容器是 Linux，macOS 專屬的行為（付費版的 launchd 排程）只能靠單元測試驗檔案格式。
- **端到端的四條路**：完整生命週期（安裝→設定→審閱→記一筆錯題、隔天再犯、寫成規則→關掉→重開→移除→重裝）；11/28 舊學員搬家；已經有 CLAUDE.md、hook、skill 與 Obsidian vault 的人；從 zip 安裝（第 9 節）。設定對話在這層用「設定 skill 會跑的同一串指令」代替；`--live` 才用真的對話，需要使用者自己匯出登入權杖。
- 每條測試都有斷言，零斷言會被判失敗；功能還沒做時失敗訊息以 `NOT IMPLEMENTED` 開頭。

## 11. 路線圖

| 階段 | 內容 |
|---|---|
| v1（這次） | 本文件全部 |
| v1.1 | 依賴加版本範圍與發版標籤；`default-rules.json` 隨課程更新；`--live` 端到端進 CI |
| v2 | Codex、Cursor 的外掛資訊檔；Windows 實機驗證；儀表板 mod |
| 之後 | 派工自動化讀主檔待辦；多知識庫 |

## 12. 已知取捨

- **規則靠 CLAUDE.md 那一行被讀到**，不是每次對話強制注入。模型有可能沒去讀。這是已拍板的取捨（不用 SessionStart 注入），換來的是外掛移除後一切照常。
- **免費版沒有任何自動檢查**。知識庫格式跑掉不會有人提醒，那是付費版守門的工作。
- **錯題本放免費版，判例放付費版**（Dustin 2026-12-10 交我決定）。錯題本是「AI 做錯被糾正，同一種錯兩天出現就變規則」，免費版學員每天都會糾正 AI，用得到、也看得到 AI 越來越少犯同樣的錯，是留住人的理由；付費版的價值改由早晨派工縮小版撐（見付費版規格），不靠扣住錯題本。錯題本不自動寫規則：到期一律先問，使用者說好才寫進 `rules.md`。**觸發靠 CLAUDE.md 那一行**：情境測試裡 haiku 被糾正時只會改錯、不會想到去叫錯題本（「被糾正」不像一件新任務，模型不翻 skill 清單），免費版又不帶 hook，所以那一行多寫一句「我糾正你做錯的事時，改好後記進錯題本」。它每次對話都會被讀到，外掛移除後也照樣有效（錯題本是知識庫裡的 markdown）。已經加過那一行的人重跑 `claude_md_pointer.py add` 就會換成新版。
- **端到端的設定對話是替身**。真的對話只有情境測試（第三層）和 `--live` 會走到。
