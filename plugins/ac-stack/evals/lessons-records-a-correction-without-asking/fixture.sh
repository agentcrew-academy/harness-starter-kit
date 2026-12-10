#!/bin/bash
# A minimal knowledge base (the layout kb_init creates) with a draft that got a fact wrong.
set -e
mkdir -p projects sources outputs dashboard _system/taste/reviews
printf '{"schema": 1, "created": "2026-12-13", "layout": "new"}\n' > _system/ac-stack.json
printf '# index\n\n- [線上烘焙教室](projects/線上烘焙教室.md)：母親節蛋糕課招生中\n' > index.md
cat > projects/線上烘焙教室.md <<'MASTER'
# 線上烘焙教室

> 一句話現況：母親節蛋糕課招生中，全部線上上課，學員在自己家裡跟著做。

## 待辦

- [/] 寫母親節蛋糕課 IG 貼文 誰:AI 成果:outputs/母親節貼文.md

## 進度日誌

- 2026-12-12：IG 貼文草稿寫好，等我看。
MASTER
cat > outputs/母親節貼文.md <<'POST'
母親節，來做一顆給媽媽的蛋糕。
四堂課從打發、抹面到擠花，做完帶回家給媽媽一個驚喜。
3/1 截止報名。
POST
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
