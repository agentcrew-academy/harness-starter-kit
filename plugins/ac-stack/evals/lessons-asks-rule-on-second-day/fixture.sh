#!/bin/bash
# Same knowledge base as lessons-records-a-correction-without-asking, nine days later: the lessons book already
# holds the mother's-day mistake, and a new post makes the same kind of mistake.
set -e
mkdir -p projects sources outputs dashboard _system/taste/reviews
printf '{"schema": 1, "created": "2026-12-13", "layout": "new"}\n' > _system/ac-stack.json
printf '# index\n\n- [線上烘焙教室](projects/線上烘焙教室.md)：聖誕節蛋糕課招生中\n' > index.md
cat > projects/線上烘焙教室.md <<'MASTER'
# 線上烘焙教室

> 一句話現況：聖誕節蛋糕課招生中，全部線上上課，學員在自己家裡跟著做。

## 待辦

- [/] 寫聖誕節蛋糕課 IG 貼文 誰:AI 成果:outputs/聖誕節貼文.md

## 進度日誌

- 2026-12-09：聖誕節 IG 貼文草稿寫好，等我看。
MASTER
cat > outputs/聖誕節貼文.md <<'POST'
聖誕節，來做一顆樹幹蛋糕。
12/20 下午兩點在教室集合，材料我們幫你準備好。
12/15 截止報名。
POST
cat > _system/taste/lessons.md <<'BOOK'
# 錯題本

AI 做錯、被你糾正的地方記在這裡。同一種錯在兩個不同的日子出現，AI 會問你要不要寫成規則；
只出現過一次、六十天沒再犯的會自動拿掉。這個檔你可以自己改。

## L-0001 課程文案沒寫對上課方式
- 錯在哪：線上課的母親節貼文寫成「做完帶回家」
- 你怎麼說：我們是線上課，學員本來就在自己家裡做
- 以後怎麼避免：寫課程文案前先確認上課方式是線上還是實體
- 見過：2026-12-01
- 狀態：觀察中
BOOK
cat > _system/taste/system-card.md <<'CARD'
---
updated: 2026-12-10
next_review: 2027-01-10
---
# 系統卡

- 一人經營的線上烘焙教室，學員都在自己家裡跟著直播做。
- 語氣溫和，不用驚嘆號。
CARD
# The line the free setup adds to the owner's CLAUDE.md. `claude plugin eval` does not load CLAUDE.md (checked 2026-12-10),
# so the prompt names the lessons book; the line itself is tested live (spec section 12).
printf '%s\n' "每次對話開始、或要做取捨與方向判斷之前，先讀我的系統卡認識我：$PWD/_system/taste/system-card.md（我採納的規則在 $PWD/_system/rules.md）。每次我指出你做錯了（寫錯、漏掉、不是這樣），改好之後一定要記進錯題本 $PWD/_system/taste/lessons.md，有裝 ac-stack 就叫它的 lessons，不用先問我，記了用一句話告訴我<!-- ac-stack:pointer -->" > CLAUDE.md
