# 開始使用頁：設定交給他的最後一頁

設定的最後一步做一頁網頁，打開給他看。這頁回答三個問題，照這個順序：

1. **要你拍板**（零到五題）：真的只有他能決定的事。整併拿不準的衝突、找不到證據的偏好、預設規則裡你沒把握的那幾條。沒有就不放，頁面會直接跳過這段。
2. **你的一天**：照他平常的習慣，接下來一天會怎麼過、哪裡會不一樣。
3. **已經替你做好的事**（摺起來）：每一件做了什麼、根據什麼、不要的話怎麼說。

## 你的一天怎麼寫

從他的紀錄找他真的會做的事，不寫通用的一天。他平常早上先看信，就從「早上看信」開始；他習慣晚上收工才整理，就寫晚上。每一幕：

- `when`：他的時間或情境，例如「早上 9 點，打開電腦」「客戶來信要你回」。
- `title`：那一刻他做什麼，用他平常的做法說。
- `mode`：「自動」（他什麼都不用做）或「說一句」（他要開口說的那句話）。
- `body`：ac-stack 在那一刻做了什麼，兩三句。
- `feel`：他會感覺到的改變，一句，寫成他的感受，例如「打開看板就知道今天先做哪三件，不用翻資料夾」。
- `image`：真實的截圖或簡單的示意圖，放在知識庫裡的路徑；不用 AI 生成的圖。

五到八幕就夠。一定要有的幾幕：打開看板、他糾正 AI 時（錯題本）、要他決定的事（審閱頁）、每天收工或隔天早上（裝了背景工作的人）、還有「接下來幾天你會注意到」那一幕：第一天到第七天會出現什麼（每天一張小卡、第七天一次健檢）。

還要預告一件事：每次 AI 讀寫 Claude 自己的設定檔時，畫面會跳出英文確認框，那是 Claude 在問，不是出錯；看得懂就選允許，看不懂就跟 AI 說「剛剛那個框是什麼」。

## 截圖

看板的截圖用瀏覽器的無頭模式拍，拍到知識庫的 `_system/taste/reviews/img/`：

```bash
# Mac（Chrome）
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --hide-scrollbars \
  --window-size=1200,900 --screenshot="<kb>/_system/taste/reviews/img/dashboard.png" "file://<kb>/dashboard/index.html"
```

Windows 用 Edge：`& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless ...`，其餘參數一樣。沒有瀏覽器可用就畫一張簡單的 SVG 示意圖（方框加幾個字），存成 `.svg`。圖片超過 2 MB 會被拒，先縮小。

## 產生

寫好 `START.json`（格式見 `make_review.py` 開頭的說明），然後：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/make_review.py" --start START.json --kb <kb>
```

打開最後一行印出的頁面給他看。他在頁上拍板後按「產生回覆」貼回來，照每題的回答去做，做完再跑一次 `setup_state.py check`。
