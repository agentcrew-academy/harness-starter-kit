#!/usr/bin/env python3
"""SPEC E1 (every command triggers its skill; setup and review instructions earn their keep): runs the plugin's eval cases with `claude plugin eval`, then re-runs the setup and review behaviour cases with one section of instructions removed to prove that section changes behaviour.

Usage:
  python3 tests/ac-stack/evals/run_evals.py                 # everything, 3 runs per case
  python3 tests/ac-stack/evals/run_evals.py --runs 1        # cheap smoke run
  python3 tests/ac-stack/evals/run_evals.py --only trigger  # trigger | behavior | ablation

Exit 0 only when: at least one case ran, every case scored at or above the
threshold, and every ablation showed a drop (or its section was already
removed as unnecessary). Model calls use your normal Claude Code sign-in.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = Path(os.environ.get("ACSTACK_PLUGIN_DIR") or HERE.parent.parent.parent / "plugins" / HERE.parent.name)
THRESHOLD = 0.67
EXPECTED_SKILLS = json.loads((HERE / "expected_skills.json").read_text(encoding="utf-8"))


def case_names(plugin, tag=None):
    names = []
    for prompt in sorted((plugin / "evals").glob("*/prompt.md")):
        head = prompt.read_text(encoding="utf-8").split("---")[1]
        tags = re.search(r"tags:\s*\[(.*?)\]", head)
        tags = [t.strip() for t in tags.group(1).split(",")] if tags else []
        if tag is None or tag in tags:
            names.append(prompt.parent.name)
    return names


def run_eval(plugin, runs, model, case=None, tag=None):
    """Return {case name: score}. Raises RuntimeError when the run itself could not happen."""
    out = Path(tempfile.mkdtemp(prefix="acstack-eval-")) / "result.json"
    cmd = ["claude", "plugin", "eval", str(plugin), "--ablation", "none", "--runs", str(runs),
           "--threshold", str(THRESHOLD), "--trust-plugin", "--no-publish", "--scaffold",
           "--allow-tools", "Bash", "Write", "Edit", "--json", str(out)]
    if model:
        cmd += ["--model", model]
    if case:
        cmd += ["--case", case]
    if tag:
        cmd += ["--tag", tag]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    sys.stderr.write(proc.stderr[-3000:])
    if not out.exists():
        raise RuntimeError("claude plugin eval produced no result (exit %s): %s" % (proc.returncode, (proc.stdout + proc.stderr)[-800:]))
    data = json.loads(out.read_text(encoding="utf-8"))
    scores = {}
    for c in data.get("cases", []):
        runs_done = (c.get("arms") or {}).get("with") or []
        # a run that ended on an error counts as 0, so a broken run can never look like a pass
        marks = [0.0 if r.get("error") else float(r.get("score") or 0.0) for r in runs_done]
        scores[c["name"]] = sum(marks) / len(marks) if marks else 0.0
    return scores


def strip_section(text, heading):
    """Remove a markdown section: the heading line up to the next heading of the same or higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    lines, out, skipping, found = text.split("\n"), [], False, False
    for line in lines:
        m = re.match(r"(#+)\s", line)
        if line.strip() == heading.strip():
            skipping, found = True, True
            continue
        if skipping and m and len(m.group(1)) <= level:
            skipping = False
        if not skipping:
            out.append(line)
    return "\n".join(out), found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=int(os.environ.get("ACSTACK_EVAL_RUNS", "3")))
    ap.add_argument("--model", default=os.environ.get("ACSTACK_EVAL_MODEL", "haiku"))  # cheap model by default; override with --model or ACSTACK_EVAL_MODEL
    ap.add_argument("--only", choices=["trigger", "behavior", "ablation"])
    a = ap.parse_args()

    failures, checks = [], 0
    missing = [s for s in EXPECTED_SKILLS if not (PLUGIN / "skills" / s / "SKILL.md").is_file()]
    if missing:
        # Nothing can trigger a skill that is not there; say so plainly instead of spending model calls.
        print("NOT IMPLEMENTED: skills not written yet: %s" % ", ".join(missing))
        print("EVAL RESULT: FAIL (0 cases run)")
        return 1

    full = {}
    for tag in ("trigger", "behavior"):
        if a.only in (None, tag) or (a.only == "ablation" and tag == "behavior"):
            expected = case_names(PLUGIN, tag)
            scores = run_eval(PLUGIN, a.runs, a.model, tag=tag)
            full.update(scores)
            for name in expected:
                checks += 1
                score = scores.get(name)
                status = "ok" if score is not None and score >= THRESHOLD else "FAIL"
                print("%-5s %-48s %s" % (status, name, "not run" if score is None else "%.2f" % score))
                if status == "FAIL":
                    failures.append(name)

    if a.only in (None, "ablation"):
        spec = json.loads((HERE / "ablations.json").read_text(encoding="utf-8"))
        for ab in spec["ablations"]:
            checks += 1
            label = "ablation: %s without '%s'" % (ab["case"], ab["heading"])
            source = PLUGIN / ab["file"]
            stripped, found = strip_section(source.read_text(encoding="utf-8"), ab["heading"])
            base = full.get(ab["case"], 0.0)
            if not found:
                # The section was deleted. That is fine only if the behaviour holds without it.
                ok = base >= THRESHOLD
                print("%-5s %s -> section absent, case scores %.2f without it" % ("ok" if ok else "FAIL", label, base))
                if not ok:
                    failures.append(label)
                continue
            copy = Path(tempfile.mkdtemp(prefix="acstack-ablate-")) / PLUGIN.name
            shutil.copytree(PLUGIN, copy, ignore=shutil.ignore_patterns("results"))
            (copy / ab["file"]).write_text(stripped, encoding="utf-8")
            ablated = run_eval(copy, a.runs, a.model, case=ab["case"]).get(ab["case"], 0.0)
            ok = base >= THRESHOLD and base - ablated >= spec["min_drop"]
            print("%-5s %s -> with %.2f, without %.2f" % ("ok" if ok else "FAIL", label, base, ablated))
            if not ok:
                failures.append(label + (" (the section changes nothing: delete it or make it matter)" if base >= THRESHOLD else ""))
            shutil.rmtree(copy.parent, ignore_errors=True)

    if checks == 0:
        failures.append("zero checks ran")
    print("EVAL RESULT: %s (%d checks, %d failed)" % ("FAIL" if failures else "PASS", checks, len(failures)))
    for f in failures:
        print("  - " + f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
