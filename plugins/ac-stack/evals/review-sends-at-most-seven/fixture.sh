#!/bin/bash
# Turns the empty workspace into a minimal knowledge base (the same layout kb_init creates),
# so the chat starts "standing inside" the knowledge base.
set -e
mkdir -p projects sources outputs dashboard _system/taste/reviews
printf '{"schema": 1, "created": "2026-12-13", "layout": "new"}\n' > _system/ac-stack.json
printf '# index\n' > index.md
cat > _system/taste/system-card.md <<'CARD'
---
updated: 2026-12-01
next_review: 2027-01-01
---
# 系統卡

## §2 核心特質
- 日期一寫出去就當成承諾，不能替他答應做不到的事。
- 對客戶的語氣要客氣，不用命令句。

## §4 留給自己
- 日期、報價與折扣、預算
- 提到真人姓名與職稱的地方
CARD
# The proposal the ten suggestions are about, so the mechanical ones can actually be applied.
cat > outputs/客戶提案.md <<'DOC'
# 導入提案

## 目錄
- 現況分析 …… 2
- 做法與時程 …… 3
- 報價 …… 4

<!-- 頁 2 -->
## 現況分析
我們以經訪談過三個部門，整理出目前最花時間的三件事。

<!-- page 3 -->
## 做法與時程
我們建議分兩階段導入，預計三月交付。

圖三：各階段預算

<!-- p.5 -->
## 報價
本報價有效期 30 天。另附年度維護方案，每年 12 萬元。

## 附錄：參考連結
- https://example.com/old-guide
- https://example.com/old-case
DOC
