#!/usr/bin/env python3
"""Run Blood unit tests, type-check and linter; record M0 gate result."""

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gate_util import ROOT, record_run  # noqa: E402

OUT_DIR = ROOT / "docs" / "verify" / "m0"
LOG_REL = "docs/verify/m0/blood-test.log"
SCRIPT_REL = "tools/tests/run-blood-tests.py"


def run_cmd(args, timeout=900):
    print(f"[run-blood-tests] running {' '.join(args)} ...", flush=True)
    try:
        p = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) + (
            e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        )
        return 124, out + f"\n[TIMEOUT] {' '.join(args)} exceeded {timeout}s\n"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    chunks = []
    ok = True

    rc, out = run_cmd(["blood", "test"])
    chunks.append("=== blood test (exit %d) ===\n%s" % (rc, out))
    if rc != 0:
        ok = False
    else:
        passed_m = re.search(r"passed[=:\s]+(\d+)", out)
        if not passed_m or int(passed_m.group(1)) < 18:
            got = passed_m.group(1) if passed_m else "none-reported"
            chunks.append(f"FAIL: expected at least 18 unit tests passing, got {got}\n")
            ok = False
        fail_m = re.search(r"failed[=:\s]+(\d+)", out)
        if fail_m and int(fail_m.group(1)) != 0:
            chunks.append("FAIL: test failures reported: " + fail_m.group(0) + "\n")
            ok = False

    for label, cmd in [("blood check", ["blood", "check"]), ("blood lint", ["blood", "lint"])]:
        rc, out = run_cmd(cmd)
        chunks.append(f"=== {label} (exit {rc}) ===\n{out}")
        if rc != 0:
            ok = False

    log_text = "\n".join(chunks) + ("\nRESULT: PASS\n" if ok else "\nRESULT: FAIL\n")
    log_path = OUT_DIR / "blood-test.log"
    log_path.write_text(log_text, encoding="utf-8")
    rc = 0 if ok else 1
    record_run(SCRIPT_REL, rc, "M0", LOG_REL)
    print(log_text[-3500:])
    return rc


if __name__ == "__main__":
    sys.exit(main())
