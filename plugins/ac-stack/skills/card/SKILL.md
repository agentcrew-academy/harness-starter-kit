---
name: card
description: "更新系統卡：系統卡到了複查日、或想用最近的對話紀錄更新 AI 對我的認識時用。只讀上次之後的新紀錄，找出新習慣與變化，我同意才改卡。Use when 更新系統卡, 系統卡過期, 系統卡多久沒更新, 用最近的對話更新我的系統卡, 重新認識我, 改系統卡."
---

# 更新系統卡（ac-stack card）

系統卡會過期：工作重心會變，偏好也會變。更新時只看上次之後的新證據，他同意的才改。還沒有系統卡（第一次）時，改走開箱設定（ac-stack 的 setup）。

## 1. 看卡片狀態

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_locate.py" get --data-dir "${CLAUDE_PLUGIN_DATA}" --cwd "$PWD"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/card_status.py" --kb "<kb>" --today <今天>
```

`exists` 是 false：還沒有卡，請他走開箱設定。`due` 是 true：到了複查日（`next_review`）。告訴他卡片上次更新是哪天。

## 2. 讀新紀錄之前先問他

說明三件事再問：會讀他上次更新之後打給 AI 的字（只取他自己打的）；讀的時候內容會送進 AI 模型處理；可以跳過某段時間，或不讀紀錄、改成問他幾題。他明確同意才跑下一步。

## 3. 抽出新紀錄

讀卡片開頭的 `read_until`，對讀過的來源加 `--since <那天>`：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/my_messages.py" --claude-code --since <read_until 那天> --out "${TMPDIR:-/tmp}/ac-stack-my-messages.md"
```

他說要跳過的時間每段加一次 `--skip 開始日:結束日`。印出「HIT SIZE LIMIT」代表還有較早的沒讀到，分段重跑。

## 4. 找差異、讓他決定

照 `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ref.py" setup/system-card` 的「每月更新」做（用這一行印出來看，不要用讀檔工具直接讀外掛資料夾，那樣會跳出英文的權限詢問）：

- 新證據分兩類：新出現的習慣、跟舊習慣矛盾的做法。最近沒出現的舊習慣保留不動。
- 完全沒有新證據：不改卡，只把 `checked` 改成今天、`next_review` 改成今天加 30 天，告訴他這個月卡片維持原樣。
- 差異不超過三條直接在對話列給他；超過三條用 ac-stack 的 review 做成審閱頁，每條是一題「把 X 改成 Y」，附原話當理由。
- 只改他明確同意的。改完把 `updated`、`checked` 改成今天、`next_review` 改成今天加 30 天、`read_until` 改成這次確實讀到的日期。

卡片在 `<kb>/_system/taste/system-card.md`，證據卡在同資料夾的 `system-card-evidence.md`。兩張卡都不寫別人的姓名、聯絡方式與客戶機密。
