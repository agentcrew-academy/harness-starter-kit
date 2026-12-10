---
max_turns: 6
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep, Skill]
tags: [trigger]
---

把這個函式改成用 pathlib：def read(p): return open(os.path.join(p, 'a.txt')).read()
