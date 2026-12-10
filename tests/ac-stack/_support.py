"""Shared helpers for the ac-stack test suite.

Contract for every test in this suite:
  * it drives the plugin only through its public surface (script command
    lines, files written to the knowledge base, `claude plugin` commands),
    so rewriting internals must not break it;
  * a test that makes zero assertions fails (see SpecTestCase.run);
  * when the thing under test does not exist yet, the failure message starts
    with "NOT IMPLEMENTED" so a red run can be told apart from a broken one.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PLUGIN = REPO / "plugins" / "ac-stack"
SCRIPTS = PLUGIN / "scripts"
MARKER = "_system/ac-stack.json"
NOT_IMPLEMENTED = "NOT IMPLEMENTED"


class Result:
    def __init__(self, proc):
        self.code = proc.returncode
        self.out = proc.stdout
        self.err = proc.stderr

    def json(self):
        return json.loads(self.out)

    def __repr__(self):
        return "exit=%s\nstdout:\n%s\nstderr:\n%s" % (self.code, self.out[-2000:], self.err[-2000:])


class SpecTestCase(unittest.TestCase):
    """TestCase that counts assertions and fails a test that made none."""

    scripts_dir = SCRIPTS
    plugin_dir = PLUGIN
    needs = ()  # scripts this test class exercises; checked first so the red reason names them

    def setUp(self):
        for name in self.needs:
            self.script(name)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._assertions = 0
        for name in dir(unittest.TestCase):
            if name.startswith("assert") and callable(getattr(self, name, None)):
                setattr(self, name, self._counting(getattr(self, name)))

    def _counting(self, fn):
        def wrapper(*args, **kwargs):
            self._assertions += 1
            return fn(*args, **kwargs)
        return wrapper

    def run(self, result=None):
        name = self._testMethodName
        original = getattr(self, name)

        def guarded():
            self._assertions = 0
            original()
            if self._assertions == 0:
                raise self.failureException("zero assertions: a test must check something")

        setattr(self, name, guarded)
        try:
            return super().run(result)
        finally:
            setattr(self, name, original)

    # ---- temp dirs -------------------------------------------------------
    def tmp(self):
        d = Path(tempfile.mkdtemp(prefix="acstack-test-")).resolve()
        self.addCleanup(shutil.rmtree, str(d), True)
        return d

    # ---- running scripts -------------------------------------------------
    def script(self, name):
        path = self.scripts_dir / name
        if not path.is_file():
            self.fail("%s: %s does not exist yet" % (NOT_IMPLEMENTED, path.relative_to(REPO)))
        return path

    def run_script(self, name, *args, stdin=None, env=None, cwd=None, path=None):
        target = Path(path) if path else self.script(name)
        full_env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_PLUGIN")}
        full_env["PYTHONDONTWRITEBYTECODE"] = "1"
        if env:
            full_env.update(env)
        proc = subprocess.run([sys.executable, str(target), *[str(a) for a in args]],
                              input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", env=full_env,
                              cwd=str(cwd) if cwd else None, timeout=120)
        return Result(proc)

    def ok(self, result):
        """Assert the command succeeded and hand the result back."""
        self.assertEqual(result.code, 0, repr(result))
        return result

    # ---- knowledge base fixtures ----------------------------------------
    def new_kb(self, parent=None):
        """Create a knowledge base through the public init command."""
        kb = (parent or self.tmp()) / "my-kb"
        self.ok(self.run_script("kb_init.py", "--kb", kb, "--today", "2026-12-13"))
        return kb

    def write(self, path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


def tree_hash(root, skip=()):
    """Map of relative path -> sha256 for every file under root (dirs listed too)."""
    root = Path(root)
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in skip):
            continue
        if p.is_symlink():
            out[rel] = "link:" + os.readlink(p)
        elif p.is_dir():
            out[rel] = "dir"
        else:
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


SYSTEM_CARD = """---
updated: 2026-11-28
next_review: 2026-12-28
checked: 2026-11-28
---
# 系統卡

## §2 核心特質
- 日期一寫出去就當成承諾，不能替他答應做不到的事。

## §4 留給自己
- 日期、報價與折扣、預算
"""

MASTER_A = """---
title: 春季新品上市
status: 進行中
group: 產品線
updated: 2026-12-10
---

# 春季新品上市

## 一句話現況
海報初稿已收到，卡在價格還沒定。

## 待辦
- [ ] 確認最終定價 期限:2026-12-10 誰:我
- [ ] 把海報文案整理成三個版本 誰:AI
- [ ] 財務回覆成本表 等:財務 起:2026-11-01
- [/] 擬給通路的上架通知信 誰:AI 成果:outputs/a.md
- [x] 收齊三家通路的上架規格

## 進度日誌
- 2026-12-10：海報初稿收到。
"""

MASTER_B = """---
title: 年度旅行
status: 進行中
---

# 年度旅行

## 一句話現況
機票已訂。

## 待辦
- [ ] 訂住宿 期限:2026-12-20 誰:我

## 進度日誌
- 2026-12-01：訂好機票。
"""
