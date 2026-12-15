---
name: dashboard
description: "儀表板：從知識庫的專案主檔產生一頁網頁，一頁先看三區：等你驗收、今天要你處理、在等別人，其餘摺起來，頂端是各功能的燈號。Use when 刷新儀表板, 打開儀表板, 一頁看完, 今天有哪些待辦, 逾期的事, 中控台, 看全貌, 已經有自己的主檔只想要儀表板, 儀表板讀不到待辦."
---

# 儀表板（ac-stack dashboard）

儀表板只照抄 `<kb>/projects/` 的主檔，所以不會跟事實不一致。要改內容就改主檔再重新產生，不手改頁面。

## 產生並打開

1. 找到知識庫：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_locate.py" get --data-dir "${CLAUDE_PLUGIN_DATA}" --cwd "$PWD"
   ```

   結束碼 3：還沒設定。他說已經有自己的主檔、只想要儀表板時，走下面「已經有自己系統的人」，不必跑整套開箱設定；否則請他先做開箱設定（ac-stack 的 setup）。結束碼 4：知識庫被搬走了，告訴他舊位置。
2. 先讓知識庫裡的產生器副本跟上外掛的版本（外掛更新後，排程刷新用的是那份副本；已經一樣就什麼都不改）：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_init.py" --kb "<kb>" --adopt --today "$(date +%F)"
   ```

   再用電腦的系統日期（`date +%F`）產生：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_dashboard.py" "<kb>" --today "$(date +%F)"
   ```

   它只讀 `<kb>/projects/*.md`，只寫 `<kb>/dashboard/index.html`。`projects/` 還沒有主檔時，先請他用 ac-stack 的 kb 建第一個主檔。
3. 打開：Mac 跑 `open "<kb>/dashboard/index.html"`；Windows 在 PowerShell 跑 `Invoke-Item -LiteralPath "<kb>\dashboard\index.html"`。

## 讀輸出的那一行

`masters=主檔數 open=未完成 review=等他看 stray=寫在主檔以外的待辦 unread=看不懂的行 unreadable=讀不到 no_todo_section=找不到待辦段的主檔數`

- `unreadable=1`：這次什麼都沒讀到，**不要說「沒有待辦」**，把 `warning=` 那一行用白話告訴他。`masters=0` 是 `projects/` 裡沒有主檔：確認知識庫路徑，主檔在別處就照「已經有自己系統的人」接轉接資料夾。`masters` 不是 0 是每個主檔都找不到待辦段：打開一個主檔看他的待辦寫在哪個 `## ` 標題底下，問他後把那個名稱加進設定檔的 `todo_section`（見「調版面」）再產生一次。
- `no_todo_section` 不是 0：有些主檔找不到待辦段，頁面上列了是哪幾個；名稱不同就照上一條加進設定。
- 用一兩句話告訴他重點：今天要他處理的有幾條、等他驗收的有幾條。頁面預設只放三區（等你驗收、今天要你處理、在等別人），其餘在「展開全部」裡；逾期很多時只先列幾條最要緊的，其餘點「其餘 N 條」才展開。
- 頂端那排燈號是各功能的狀態（系統卡、決策分流、錯題本、判例簿、背景工作、還原點）；灰的是還沒啟用，他問起就照設定的檢查補上。
- `stray` 不是 0：頁面底下列出每一條在哪個檔第幾行，問他要搬進哪個主檔（用 ac-stack 的 kb 收回），同一條待辦只活在一個地方。
- `unread` 不是 0：有待辦的期限寫法讀不懂，問他確切日期後改成 `期限:YYYY-MM-DD`。

## 外掛移除後也能刷新

知識庫裡有一份產生器的副本，不靠外掛也能跑：

```bash
python3 "<kb>/_system/bin/build_dashboard.py" "<kb>"
```

他問「關掉外掛之後儀表板還能用嗎」，就告訴他這一行。

## 調版面

他想改標題、區塊順序、隱藏某些專案，寫在 `<kb>/dashboard/config.json`（例如 `{"page_title": "我的中控台"}`）。設定檔寫壞時產生器會照預設版面產生，不會中斷；告訴他哪裡寫壞了。

常用的幾項（只寫要改的，其餘照預設）：

| 設定 | 預設 | 用途 |
|---|---|---|
| `todo_section` | `"待辦"` | 待辦所在的 `## ` 段落名稱；可填好幾個，例如 `["待辦", "TODO", "待辦事項"]` |
| `now_section`、`log_section` | `"一句話現況"`、`"進度日誌"` | 現況與日誌的段落名稱，一樣可填好幾個 |
| `status_section`、`status_label` | `"狀態"`、`"狀態"` | 開頭沒有 `status` 時，從「## 狀態」段第一行，或標題底下第一段的 `狀態:進行中` 讀狀態 |
| `ai_names` | `["AI", "ai", "Claude", "Codex"]` | `誰:` 後面寫哪些名字算交給 AI；可填多個 AI 視窗名稱。填了就整份取代預設，預設裡要留的也要寫進去 |
| `focus_limit` | `5` | 「今天要你處理」一打開先顯示幾條（他自己的、今天到期的排前面），其餘摺起來 |
| `list_limit` | `10` | 其他待辦清單先顯示幾條（「沒期限」的兩欄各自算）；「每件事現在到哪」的專案表不摺 |
| `hide_projects`、`hide_status` | `[]`、`["結束"]` | 不顯示的專案（檔名或標題）、不顯示的狀態 |
| `layout` | `"minimal"` | `minimal` 只先顯示 `primary` 三區、其餘摺進「展開全部」；`full` 全部攤開。設定檔裡自己排過 `blocks` 的，沒寫 `layout` 就當 `full` |
| `primary` | `["review", "today", "waiting"]` | 精簡版面先顯示哪幾區 |
| `blocks` | `["today", "review", "projects", "week", "waiting", "anytime"]` | 區塊順序 |

## 已經有自己系統的人

他已經有一套主檔（例如幾十份專案檔），想沿用原本的系統，不必跑訪談與系統卡：

1. 接上資料夾（只在 `_system/` 底下新增東西，他的檔案不搬不改），再記住位置：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_init.py" --kb "<他的筆記資料夾>" --adopt --today "$(date +%F)"
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_locate.py" set --data-dir "${CLAUDE_PLUGIN_DATA}" --kb "<同一個資料夾>"
   ```

2. 主檔不在 `<kb>/projects/` 時，不複製一份：在 `<kb>` 裡建一個叫 `projects` 的轉接資料夾指到他原本放主檔的資料夾，資料只留一份。Mac 跑 `ln -s "<原主檔資料夾>" "<kb>/projects"`；Windows 在命令提示字元跑 `mklink /J "<kb>\projects" "<原主檔資料夾>"`。`<kb>/projects` 已經存在就先問他。
3. 段落名稱、AI 名稱照他原本的寫法填進設定檔（上表），產生一次，看 `unreadable` 是不是 0。

狀態寫在內文的主檔不用改：開頭沒有 `status` 時，會讀標題下第一段的 `狀態:…` 或「## 狀態」段的第一行。
