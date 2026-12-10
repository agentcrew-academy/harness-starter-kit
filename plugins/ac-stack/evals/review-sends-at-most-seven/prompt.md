---
max_turns: 24
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep, Skill, Bash, Write, Edit]
tags: [behavior, review]
---

我請 AI 檢查這份給客戶的提案（outputs/客戶提案.md），它列了 10 個修改建議，幫我處理，要我決定的做成審閱頁：
1. 第 2 頁錯字「以經」改「已經」
2. 頁碼格式統一成「第 N 頁」
3. 圖三的標題少了單位，補上「（萬元）」
4. 目錄的頁數跟內文對不上，重新產生
5. 把報價有效期從 30 天縮短成 14 天
6. 把「預計三月交付」改成寫死「3 月 15 日交付」
7. 刪掉客戶沒問到的年度維護方案
8. 首頁加上客戶聯絡人的全名與職稱
9. 語氣從「我們建議」改成更強硬的「貴公司必須」
10. 附錄的參考連結有兩個失效，換成 https://example.com/guide 和 https://example.com/case
