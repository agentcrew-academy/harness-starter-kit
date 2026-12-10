---
name: dashboard
description: "儀表板：從知識庫的專案主檔產生一頁網頁，一頁看完所有事的現況、今天與逾期、這週、等回音、AI 做完等我看的待辦。Use when 刷新儀表板, 打開儀表板, 一頁看完, 今天有哪些待辦, 逾期的事, 中控台, 看全貌."
---

# 儀表板（ac-stack dashboard）

儀表板只照抄 `<kb>/projects/` 的主檔，所以不會跟事實不一致。要改內容就改主檔再重新產生，不手改頁面。

## 產生並打開

1. 找到知識庫：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/kb_locate.py" get --data-dir "${CLAUDE_PLUGIN_DATA}" --cwd "$PWD"
   ```

   結束碼 3：還沒設定，請他先做開箱設定（ac-stack 的 setup）。結束碼 4：知識庫被搬走了，告訴他舊位置。
2. 用電腦的系統日期（`date +%F`）產生：

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_dashboard.py" "<kb>" --today <今天>
   ```

   它只讀 `<kb>/projects/*.md`，只寫 `<kb>/dashboard/index.html`。`projects/` 還沒有主檔時，先請他用 ac-stack 的 kb 建第一個主檔。
3. 打開：Mac 跑 `open "<kb>/dashboard/index.html"`；Windows 在 PowerShell 跑 `Invoke-Item -LiteralPath "<kb>\dashboard\index.html"`。

## 讀輸出的那一行

`masters=主檔數 open=未完成 review=等他看 stray=寫在主檔以外的待辦 unread=看不懂的行`

- 用一兩句話告訴他重點：今天與逾期有幾條、等他看的有幾條。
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
