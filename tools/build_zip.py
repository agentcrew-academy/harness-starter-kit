#!/usr/bin/env python3
"""Pack an ac-stack plugin into a zip that installs without GitHub.

Usage:
  python3 tools/build_zip.py --out DIR [--repo REPO]

REPO defaults to the repository this file lives in. It must hold exactly one of the
known plugins (plugins/ac-stack or plugins/ac-stack-pro).

The zip (DIR/<plugin>-<version>.zip) unpacks to one folder, <plugin>/, holding:
  .claude-plugin/marketplace.json   regenerated: same marketplace name, only this plugin
  INSTALL.md                        install, update and remove commands, with the version
  LICENSE                           when the repository has one
  plugins/<plugin>/**               the plugin, byte for byte

Left out: tests/, docs/, other plugins, and inside the plugin evals/, _deps/, results/,
__pycache__, *.pyc, .git, .env*, .DS_Store, .gitkeep.
Refuses (exit 2) a plugin at version 0.0.0. The same input gives the same bytes (fixed
timestamps and order), so a hash tells which build someone has. Never writes into REPO.
This is a release tool; it is not shipped inside the plugin. Standard library only.
"""
import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path

FIXED_TIME = (2026, 1, 1, 0, 0, 0)
SKIP_PARTS = {"evals", "_deps", "results", "__pycache__", ".git", ".DS_Store", ".gitkeep"}

PROFILES = {
    "ac-stack": {
        "market": "agentcrew-harness",
        "install": "claude plugin marketplace add ./ac-stack && claude plugin install ac-stack@agentcrew-harness",
        "folders": "./ac-stack",
        "extra": (
            "## 已經用 git 加過 agentcrew-harness 的人\n\n"
            "如果你之前已經用 GitHub 加過 `agentcrew-harness` 市集，而且在用裡面其他外掛（例如 claim-guard），"
            "不要用這個 zip：zip 裡的市集只列 ac-stack，換過去之後其他外掛就收不到更新。你直接打這一行就好：\n\n"
            "```\nclaude plugin install ac-stack@agentcrew-harness\n```\n"
        ),
    },
    "ac-stack-pro": {
        "market": "agentcrew-pro",
        "install": ("claude plugin marketplace add ./ac-stack && claude plugin marketplace add ./ac-stack-pro"
                    " && claude plugin install ac-stack-pro@agentcrew-pro"),
        "folders": "./ac-stack 與 ./ac-stack-pro",
        "extra": (
            "## 兩個 zip\n\n"
            "付費版需要免費版。你會拿到兩個 zip：`ac-stack-<版本>.zip` 與這一個。兩個都解壓在同一個資料夾底下"
            "（例如「下載」），再打上面那一行：它把兩個資料夾都加成市集，裝付費版時免費版會自動跟著裝好。\n\n"
            "移除付費版不會移除免費版，也不會刪掉你的知識庫。已經裝好的排程會繼續跑，要停就照設定時給你的那一行移除指令。\n"
        ),
    },
}


def fail(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def skipped(rel_parts):
    for part in rel_parts:
        if part in SKIP_PARTS or part.startswith(".env") or part.endswith(".pyc"):
            return True
    return False


def install_note(name, profile, version):
    market = profile["market"]
    return (
        "# %s %s\n\n"
        "## 安裝（一行）\n\n"
        "把 zip 解壓縮（得到 %s 資料夾），在解壓出來的那個資料夾所在的位置（例如「下載」）打開終端機，打：\n\n"
        "```\n%s\n```\n\n"
        "**解壓出來的資料夾不要刪、不要移**：Claude Code 記住的是這個位置，之後的更新也從這裡讀。\n\n"
        "Windows 的舊版 PowerShell 不認得 `&&`：把那一行在 `&&` 處拆開，一段一段打。\n\n"
        "## 更新\n\n"
        "把新版 zip 解壓，蓋過同一個資料夾，然後打這兩行：\n\n"
        "```\nclaude plugin marketplace update %s\nclaude plugin update %s@%s\n```\n\n"
        "不要用移除市集再重加的方式更新，那會清掉外掛記住的設定。\n\n"
        "## 移除\n\n"
        "```\nclaude plugin uninstall %s@%s\n```\n\n"
        "移除外掛不會刪你的知識庫；知識庫是你的資料夾。\n\n"
        "%s"
    ) % (name, version, profile["folders"], profile["install"], market, name, market, name, market, profile["extra"])


def zinfo(arcname, mode):
    info = zipfile.ZipInfo(arcname, date_time=FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = ((0o755 if mode & 0o111 else 0o644) | 0o100000) << 16
    return info


def main():
    ap = argparse.ArgumentParser(description="Pack the ac-stack plugin into an installable zip")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args()

    repo = Path(a.repo).expanduser().resolve()
    found = [n for n in PROFILES if (repo / "plugins" / n / ".claude-plugin" / "plugin.json").is_file()]
    if len(found) != 1:
        fail("expected exactly one of %s under %s/plugins, found %s" % (", ".join(PROFILES), repo, found or "none"))
    name = found[0]
    profile = PROFILES[name]
    plugin_dir = repo / "plugins" / name

    try:
        manifest = json.loads((plugin_dir / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((repo / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        fail("cannot read the manifests: %s" % error)
    version = str(manifest.get("version", ""))
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or version == "0.0.0":
        fail("refusing to pack version %r: set a released version in plugin.json first" % version)
    if market.get("name") != profile["market"]:
        fail("marketplace name is %r, expected %r (dependencies rely on it)" % (market.get("name"), profile["market"]))
    entries = [p for p in market.get("plugins", []) if p.get("name") == name]
    if len(entries) != 1:
        fail("marketplace.json must list %s exactly once" % name)
    entry = dict(entries[0], source="./plugins/" + name)

    new_market = {k: v for k, v in market.items() if k != "plugins"}
    new_market["plugins"] = [entry]

    files = []
    for path in sorted(plugin_dir.rglob("*")):
        rel = path.relative_to(plugin_dir)
        if path.is_dir() or path.is_symlink() or skipped(rel.parts):
            continue
        files.append(("plugins/%s/%s" % (name, rel.as_posix()), path))

    out_dir = Path(a.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ("%s-%s.zip" % (name, version))
    tmp = out_dir / ("." + out.name + ".tmp")
    top = name + "/"
    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr(zinfo(top + ".claude-plugin/marketplace.json", 0o644),
                   (json.dumps(new_market, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        z.writestr(zinfo(top + "INSTALL.md", 0o644), install_note(name, profile, version).encode("utf-8"))
        if (repo / "LICENSE").is_file():
            z.writestr(zinfo(top + "LICENSE", 0o644), (repo / "LICENSE").read_bytes())
        for arc, path in files:
            z.writestr(zinfo(top + arc, os.stat(path).st_mode), path.read_bytes())
    os.replace(tmp, out)
    print("%d files, version %s" % (len(files) + 2, version))
    print(out)


if __name__ == "__main__":
    main()
