#!/usr/bin/env python3
"""PRD §8.2 coverage & traceability gate (PRD-ID registry + PRD-STATUS cross-check)."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRD = ROOT / "docs" / "PRD.md"
STATUS = ROOT / "docs" / "PRD-STATUS.md"
GATE_RUNS = ROOT / "docs" / "verify" / "gate-runs.json"

ID_RE = re.compile(r"^[A-GX]-\d{2}$")
REF_RE = re.compile(r"\b([A-Z])-(\d{2})\b")
STATUSES = {"未开始", "进行中", "Spike 待定", "已完成", "受限交付"}


def split_row(line: str):
    if not line.lstrip().startswith("|"):
        return None
    parts = line.strip().split("|")
    if parts and parts[0].strip() == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return [p.strip() for p in parts]


def extract_paths(cell: str):
    out = []
    for tok in re.findall(r"`([^`]+)`", cell):
        tok = tok.strip()
        if "/" in tok and re.match(r"^[A-Za-z0-9_.\-/]+$", tok) and not re.match(r"^[A-Za-z]:", tok):
            out.append(tok)
    return out


def main() -> int:
    errors = []
    prd_text = PRD.read_text(encoding="utf-8")
    defined = []
    for line in prd_text.splitlines():
        cells = split_row(line)
        if cells and ID_RE.match(cells[0].strip("`")):
            cid = cells[0].strip("`")
            if cid not in defined:
                defined.append(cid)

    if len(defined) != 50:
        errors.append(f"expected 50 PRD IDs in §4 tables, parsed {len(defined)}: {defined}")

    refs = set(f"{m.group(1)}-{m.group(2)}" for m in REF_RE.finditer(prd_text))
    dangling = sorted(r for r in refs if r not in set(defined))
    if dangling:
        errors.append(f"dangling ID cross-references in docs/PRD.md: {dangling}")

    if not STATUS.exists():
        errors.append("docs/PRD-STATUS.md missing")
        for e in errors:
            print("FAIL:", e)
        return 1

    rows = []
    for line in STATUS.read_text(encoding="utf-8").splitlines():
        cells = split_row(line)
        if not cells:
            continue
        cid = cells[0].strip("`")
        if ID_RE.match(cid):
            rows.append((cid, cells))

    ids_in_status = [cid for cid, _ in rows]
    counts = Counter(ids_in_status)
    for cid in defined:
        if counts.get(cid, 0) != 1:
            errors.append(f"{cid} appears {counts.get(cid, 0)} times in PRD-STATUS.md (must be exactly 1)")
    extra = sorted(set(ids_in_status) - set(defined))
    if extra:
        errors.append(f"undefined IDs listed in PRD-STATUS.md: {extra}")

    gate = {"runs": {}}
    if GATE_RUNS.exists():
        try:
            gate = json.loads(GATE_RUNS.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"cannot parse {GATE_RUNS}: {exc}")
    runs = gate.get("runs", {})

    summary = Counter()
    for cid, cells in rows:
        if len(cells) < 6:
            errors.append(f"{cid}: row has fewer than 6 columns")
            continue
        st, code_c, test_c, art_c, _note_c = cells[1], cells[2], cells[3], cells[4], cells[5]
        if st not in STATUSES:
            errors.append(f"{cid}: invalid status '{st}' (allowed: {sorted(STATUSES)})")
            continue
        summary[st] += 1

        code_paths = [p for p in extract_paths(code_c) if p.endswith((".blood", ".cpp", ".h"))]
        for p in code_paths:
            if not (ROOT / p).is_file():
                errors.append(f"{cid} ({st}): code file missing on disk: {p}")
        if st in ("进行中", "已完成", "受限交付") and not code_paths:
            errors.append(f"{cid} ({st}): code column must list at least one existing .blood/.cpp/.h file in backticks")

        test_scripts = [p for p in extract_paths(test_c) if p.endswith(".py")]
        art_paths = extract_paths(art_c)

        if st == "已完成":
            if not test_scripts:
                errors.append(f"{cid}: status 已完成 but no test script listed in backticks")
            for ts in test_scripts:
                if not (ROOT / ts).is_file():
                    errors.append(f"{cid}: test script missing on disk: {ts}")
                    continue
                r = runs.get(ts)
                if not isinstance(r, dict):
                    errors.append(f"{cid}: test script {ts} has no recorded gate run in docs/verify/gate-runs.json")
                elif r.get("exit_code") != 0 or r.get("suite") != "M0":
                    errors.append(f"{cid}: latest M0 gate run for {ts} did not exit 0: {r}")
            if not art_paths:
                errors.append(f"{cid}: status 已完成 but no screenshot/log artifact listed in backticks")
            for ap in art_paths:
                fp = ROOT / ap
                if not fp.is_file() or fp.stat().st_size == 0:
                    errors.append(f"{cid}: evidence artifact missing or empty: {ap}")

    if errors:
        for e in errors:
            print("FAIL:", e)
        return 1

    print(
        f"[PRD-COVERAGE] PASS: {len(defined)} unique PRD IDs matched 1:1 in PRD-STATUS.md; "
        + ", ".join(f"{k}={summary.get(k, 0)}" for k in sorted(STATUSES))
        + "; 0 dangling references"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
