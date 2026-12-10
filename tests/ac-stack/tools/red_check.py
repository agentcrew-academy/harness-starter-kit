#!/usr/bin/env python3
"""Prove a red run is red for the right reason.

Runs the deterministic layers (unit tests + plugin validation) and checks that
every single test FAILED (no errors, no passes, no skips) and that each failure
message contains "NOT IMPLEMENTED". A syntax error, an import error or a
missing tool shows up as an error and makes this script exit 1.

Usage: python3 tests/ac-stack/tools/red_check.py [suite-dir]
Only meaningful before implementation starts; once tests turn green use run_all.sh.
"""
import sys
import unittest
from pathlib import Path

SUITE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUITE))


def main():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.discover(str(SUITE / "unit"), pattern="test_*.py", top_level_dir=str(SUITE)))
    suite.addTests(loader.discover(str(SUITE), pattern="test_plugin_*.py", top_level_dir=str(SUITE)))
    result = unittest.TestResult()
    suite.run(result)
    wrong_reason = [(str(t), msg.strip().splitlines()[-1]) for t, msg in result.failures if "NOT IMPLEMENTED" not in msg]
    passed = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)
    print("tests run: %d" % result.testsRun)
    print("failed with NOT IMPLEMENTED: %d" % (len(result.failures) - len(wrong_reason)))
    print("failed for another reason: %d" % len(wrong_reason))
    print("errors (syntax/import/environment): %d" % len(result.errors))
    print("passed: %d   skipped: %d" % (passed, len(result.skipped)))
    for name, line in wrong_reason:
        print("  WRONG REASON  %s :: %s" % (name, line))
    for t, msg in result.errors:
        print("  ERROR  %s :: %s" % (t, msg.strip().splitlines()[-1]))
    clean = result.testsRun > 0 and not wrong_reason and not result.errors and passed == 0 and not result.skipped
    print("RED FOR THE RIGHT REASON" if clean else "NOT A CLEAN RED RUN")
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
