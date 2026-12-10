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
