#!/usr/bin/env python3
"""Pure-Python unit tests for tools/check_prd_gates.py (no external programs, no GUI).

Run:  python tools/test_prd_gates.py   (exit 0 iff every check passes)

Uses tempfile.mkdtemp() fixtures (fake PRD-STATUS.md rows, fake code/test/artifact files, fake
gate-runs.json) for the six classification branches, plus a read-only parse of the real
repository's docs/PRD-STATUS.md (asserts exactly 50 unique IDs). The --run-missing path is
tested with an injected fake runner and fake Orca minimize/restore hooks, so no subprocess is
ever spawned.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_prd_gates as G  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, cond, detail="") -> bool:
    ok = bool(cond)
    RESULTS.append((name, ok, str(detail)))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""))
    return ok


def make_repo(root: Path, rows: list[dict], runs: dict | None = None, files: dict | None = None) -> Path:
    root = Path(root)
    (root / "docs" / "verify").mkdir(parents=True, exist_ok=True)
    lines = [
        "# Tidebar PRD 功能状态登记表（test fixture）",
        "",
        "| ID | 状态 | 代码位置 | 测试脚本 | 截图或验证产物路径 | 备注 |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        cells = [r["id"], r.get("status", "已完成"), r.get("code", "-"), r.get("test", "-"),
                 r.get("art", "-"), r.get("note", "fixture")]
        lines.append("| " + " | ".join(cells) + " |")
    (root / "docs" / "PRD-STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "docs" / "verify" / "gate-runs.json").write_text(
        json.dumps({"runs": runs or {}}, ensure_ascii=False, indent=2), encoding="utf-8")
    for rel, content in (files or {}).items():
        p = root / rel
        if content is None:
            p.mkdir(parents=True, exist_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                p.write_bytes(content)
            else:
                p.write_text(content, encoding="utf-8")
    return root


def ok_run() -> dict:
    return {"exit_code": 0, "suite": "M0", "timestamp": "2026-12-29T01:00:00+00:00", "log": "docs/verify/m0/t.log"}


def base_files(extra: dict | None = None) -> dict:
    f = {
        "src/a.blood": "// code\n",
        "tools/t_ok.py": "print('ok')\n",
        "docs/verify/ok.png": b"\x89PNG-fake-positive-bytes",
    }
    if extra:
        f.update(extra)
    return f


COMPLIANT_ROW = {
    "id": "A-01", "status": "已完成",
    "code": "`src/a.blood`", "test": "`tools/t_ok.py`", "art": "`docs/verify/ok.png`",
}
COMPLIANT_RUNS = {"tools/t_ok.py": ok_run()}


def row_of(report: dict, cid: str) -> dict:
    for r in report["rows"]:
        if r["id"] == cid:
            return r
    raise KeyError(cid)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="prd-gates-test-"))
    try:
        # ================================================================
        # 1. Completed row fully compliant
        # ================================================================
        root = make_repo(tmp / "ok", [COMPLIANT_ROW], COMPLIANT_RUNS, base_files())
        rep = G.audit(root)
        r = row_of(rep, "A-01")
        check("completed compliant: no missing code/test/artifact",
              r["code_missing"] == [] and r["test_py_missing"] == [] and r["artifact_missing"] == [],
              (r["code_missing"], r["test_py_missing"], r["artifact_missing"]))
        check("completed compliant: formal_files_ready + in_gate_runs_passed + m0_compliant",
              r["formal_files_ready"] is True and r["in_gate_runs_passed"] is True
              and r["m0_compliant"] is True and r["issues"] == [], r["issues"])
        check("completed compliant: summary counts 1/1 compliant, strict_ok true, 50-id flag false (fixture)",
              rep["summary"]["completed"]["count"] == 1
              and rep["summary"]["completed"]["m0_compliant_count"] == 1
              and rep["summary"]["completed"]["all_m0_compliant"] is True
              and rep["summary"]["strict_ok"] is True
              and rep["summary"]["formal_files_ready"]["total"] == 1
              and rep["summary"]["formal_files_ready"]["completed"] == 1
              and rep["summary"]["formal_files_ready"]["in_progress"] == 0
              and rep["ids"]["exactly_50_unique"] is False,
              rep["summary"])
        strict_out = tmp / "strict_ok.json"
        rc = G.main(["--root", str(root), "--strict", "--out", str(strict_out)])
        check("main --strict exits 0 and writes JSON for compliant fixture",
              rc == 0 and strict_out.is_file() and len(json.loads(strict_out.read_text(encoding="utf-8"))["rows"]) == 1,
              rc)

        # ================================================================
        # 2. Missing screenshot (artifact path does not exist)
        # ================================================================
        files = base_files()
        del files["docs/verify/ok.png"]
        root = make_repo(tmp / "missing_art", [COMPLIANT_ROW], COMPLIANT_RUNS, files)
        rep = G.audit(root)
        r = row_of(rep, "A-01")
        check("missing screenshot: artifact_missing lists the path",
              r["artifact_missing"] == ["docs/verify/ok.png"]
              and r["artifact_issues"].get("docs/verify/ok.png") == "missing"
              and r["artifact_ok"] is False, r["artifact_missing"])
        check("missing screenshot: formal_files_ready=false and m0_compliant=false",
              r["formal_files_ready"] is False and r["m0_compliant"] is False
              and any("artifact_missing" in i for i in r["issues"]), r["issues"])
        out = tmp / "missing_art.json"
        rc = G.main(["--root", str(root), "--out", str(out)])
        rc_strict = G.main(["--root", str(root), "--strict", "--out", str(tmp / "missing_art_strict.json")])
        check("default audit exits 0 even when non-compliant; --strict exits 2",
              rc == 0 and rc_strict == 2 and out.is_file(), (rc, rc_strict))

        # ================================================================
        # 3. Zero-byte screenshot
        # ================================================================
        root = make_repo(tmp / "zero_art", [COMPLIANT_ROW], COMPLIANT_RUNS,
                         base_files({"docs/verify/ok.png": b""}))
        r = row_of(G.audit(root), "A-01")
        check("zero-byte screenshot: artifact_missing + reason zero_bytes",
              r["artifact_missing"] == ["docs/verify/ok.png"]
              and r["artifact_issues"].get("docs/verify/ok.png") == "zero_bytes"
              and r["formal_files_ready"] is False and r["m0_compliant"] is False, r["artifact_issues"])

        # ================================================================
        # 4. Artifact directory rules (empty = missing, non-empty = present)
        # ================================================================
        row_dir = {"id": "A-02", "status": "已完成", "code": "`src/a.blood`",
                   "test": "`tools/t_ok.py`", "art": "`docs/verify/artdir`"}
        root = make_repo(tmp / "empty_dir", [row_dir], COMPLIANT_RUNS, base_files())
        (root / "docs" / "verify" / "artdir").mkdir(parents=True, exist_ok=True)
        r = row_of(G.audit(root), "A-02")
        check("empty artifact directory counts as missing",
              r["artifact_missing"] == ["docs/verify/artdir"]
              and r["artifact_issues"].get("docs/verify/artdir") == "empty_dir", r["artifact_issues"])
        root = make_repo(tmp / "nonempty_dir", [row_dir], COMPLIANT_RUNS,
                         base_files({"docs/verify/artdir/shot.png": b"PNGDATA"}))
        r = row_of(G.audit(root), "A-02")
        check("non-empty artifact directory counts as present",
              r["artifact_missing"] == [] and r["artifact_ok"] is True
              and r["formal_files_ready"] is True and r["m0_compliant"] is True, r["issues"])

        # ================================================================
        # 5. Missing test script (listed but not on disk)
        # ================================================================
        files = base_files()
        del files["tools/t_ok.py"]
        root = make_repo(tmp / "missing_test", [COMPLIANT_ROW], COMPLIANT_RUNS, files)
        r = row_of(G.audit(root), "A-01")
        check("missing test script: test_py_missing + formal false",
              r["test_py_missing"] == ["tools/t_ok.py"] and r["test_ok"] is False
              and r["formal_files_ready"] is False, r["test_py_missing"])
        check("missing test script: gate record still looked up, m0_compliant false",
              r["in_gate_runs_passed"] is True and r["m0_compliant"] is False
              and any("test_py_missing" in i for i in r["issues"]), r["issues"])

        # ================================================================
        # 6. Only `blood test` in the test column (no .py script)
        # ================================================================
        row_bt_done = {"id": "A-03", "status": "已完成", "code": "`src/a.blood`",
                       "test": "`blood test`", "art": "`docs/verify/ok.png`"}
        row_bt_prog = {"id": "A-04", "status": "进行中", "code": "`src/a.blood`",
                       "test": "`blood test`", "art": "`docs/verify/ok.png`"}
        root = make_repo(tmp / "blood_only", [row_bt_done, row_bt_prog],
                         {G.BLOOD_TEST_RUNNER: ok_run()}, base_files())
        rep = G.audit(root)
        rd = row_of(rep, "A-03")
        rp = row_of(rep, "A-04")
        check("blood test only: test_script_note recorded and no test_py_missing",
              rd["test_py_paths"] == [] and rd["test_py_missing"] == []
              and "blood test" in (rd["test_script_note"] or ""), rd["test_script_note"])
        check("blood test only: gate run maps to run-blood-tests.py and passes",
              rd["gate_scripts"] == [G.BLOOD_TEST_RUNNER] and rd["in_gate_runs_passed"] is True,
              rd["gate_runs"])
        check("blood test only (已完成): formal ready true but m0_compliant false (needs .py)",
              rd["formal_files_ready"] is True and rd["m0_compliant"] is False
              and "completed_without_py_test_script" in rd["issues"], rd["issues"])
        check("blood test only (进行中): formal ready true, m0_compliant null, counted in progress",
              rp["formal_files_ready"] is True and rp["m0_compliant"] is None
              and "A-04" in rep["summary"]["formal_files_ready"]["ids_in_progress"]
              and "A-04" in rep["summary"]["blood_test_only_ids"]
              and "A-03" in rep["summary"]["blood_test_only_ids"],
              rep["summary"]["formal_files_ready"])
        check("blood test only summary: completed non-compliant + completed/in-progress formal-ready counts",
              rep["summary"]["completed"]["count"] == 1
              and rep["summary"]["completed"]["m0_compliant_count"] == 0
              and rep["summary"]["formal_files_ready"]["completed"] == 1
              and rep["summary"]["formal_files_ready"]["in_progress"] == 1,
              rep["summary"])

        # ================================================================
        # 7. gate-runs exit_code non-zero / missing / wrong suite
        # ================================================================
        bad_run = {"tools/t_ok.py": {"exit_code": 1, "suite": "M0",
                                      "timestamp": "2026-12-29T01:00:00+00:00", "log": "docs/verify/m0/t.log"}}
        root = make_repo(tmp / "gate_nonzero", [COMPLIANT_ROW], bad_run, base_files())
        r = row_of(G.audit(root), "A-01")
        check("gate-runs exit_code != 0: in_gate_runs_passed=false, m0_compliant=false",
              r["in_gate_runs_passed"] is False and r["m0_compliant"] is False
              and r["formal_files_ready"] is True
              and any("gate_runs_not_passed" in i and "exit:1" in i for i in r["issues"]), r["issues"])
        root = make_repo(tmp / "gate_missing", [COMPLIANT_ROW], {}, base_files())
        r = row_of(G.audit(root), "A-01")
        check("gate-runs record missing: not passed, details show recorded=false",
              r["in_gate_runs_passed"] is False and r["m0_compliant"] is False
              and r["gate_runs"]["tools/t_ok.py"]["recorded"] is False
              and any("not_recorded" in i for i in r["issues"]), r["issues"])
        wrong_suite = {"tools/t_ok.py": {"exit_code": 0, "suite": "M1", "timestamp": "t", "log": ""}}
        root = make_repo(tmp / "gate_suite", [COMPLIANT_ROW], wrong_suite, base_files())
        r = row_of(G.audit(root), "A-01")
        check("gate-runs suite != M0: not passed",
              r["in_gate_runs_passed"] is False and r["m0_compliant"] is False
              and any("suite:M1" in i for i in r["issues"]), r["issues"])
        # List-valued records: the latest timestamp wins.
        runs_list = {"tools/t_ok.py": [
            {"exit_code": 1, "suite": "M0", "timestamp": "2026-12-29T01:00:00+00:00", "log": ""},
            {"exit_code": 0, "suite": "M0", "timestamp": "2026-12-29T02:00:00+00:00", "log": ""},
        ]}
        root = make_repo(tmp / "gate_list_ok", [COMPLIANT_ROW], runs_list, base_files())
        r = row_of(G.audit(root), "A-01")
        check("list-valued gate records pick the latest passing record",
              r["in_gate_runs_passed"] is True and r["m0_compliant"] is True, r["gate_runs"])
        runs_list2 = {"tools/t_ok.py": [
            {"exit_code": 0, "suite": "M0", "timestamp": "2026-12-29T01:00:00+00:00", "log": ""},
            {"exit_code": 2, "suite": "M0", "timestamp": "2026-12-29T02:00:00+00:00", "log": ""},
        ]}
        root = make_repo(tmp / "gate_list_bad", [COMPLIANT_ROW], runs_list2, base_files())
        r = row_of(G.audit(root), "A-01")
        check("list-valued gate records pick the latest failing record (not an old pass)",
              r["in_gate_runs_passed"] is False and r["m0_compliant"] is False, r["gate_runs"])

        # ================================================================
        # 8. Not-started / 未建 rows and missing code files
        # ================================================================
        row_new = {"id": "B-04", "status": "未开始", "code": "未建", "test": "-", "art": "-"}
        root = make_repo(tmp / "new_row", [row_new], {}, {})
        r = row_of(G.audit(root), "B-04")
        check("未建 row: code_missing=['未建'], formal false, m0_compliant null",
              r["code_missing"] == ["未建"] and r["formal_files_ready"] is False
              and r["m0_compliant"] is None and r["test_script_note"] is not None
              and r["in_gate_runs_passed"] is False, r)
        row_code_missing = {"id": "C-01", "status": "进行中", "code": "`src/missing.blood`",
                            "test": "`tools/t_ok.py`", "art": "`docs/verify/ok.png`"}
        root = make_repo(tmp / "code_missing", [row_code_missing], COMPLIANT_RUNS, base_files())
        r = row_of(G.audit(root), "C-01")
        check("missing code file: code_missing lists it, code_ok=false, formal false",
              r["code_missing"] == ["src/missing.blood"] and r["code_ok"] is False
              and r["formal_files_ready"] is False and any("code_missing" in i for i in r["issues"]),
              r["issues"])

        # ================================================================
        # 9. Robustness: missing PRD-STATUS / malformed gate-runs / short rows
        # ================================================================
        root = tmp / "no_status"
        root.mkdir()
        try:
            G.audit(root)
            raised = False
        except FileNotFoundError:
            raised = True
        check("audit raises FileNotFoundError when PRD-STATUS.md is missing", raised)
        check("main returns 1 on missing PRD-STATUS.md",
              G.main(["--root", str(root), "--out", str(tmp / "x.json")]) == 1)
        root = make_repo(tmp / "bad_gate_json", [COMPLIANT_ROW], {}, base_files())
        (root / "docs" / "verify" / "gate-runs.json").write_text("{not json", encoding="utf-8")
        rep = G.audit(root)
        r = row_of(rep, "A-01")
        check("malformed gate-runs.json: recorded error, row audited as not passed",
              bool(rep["gate_runs_errors"]) and r["in_gate_runs_passed"] is False
              and r["m0_compliant"] is False, rep["gate_runs_errors"])
        (root / "docs" / "verify" / "gate-runs.json").unlink()
        rep = G.audit(root)
        check("missing gate-runs.json: recorded error, no crash",
              any("missing" in e for e in rep["gate_runs_errors"])
              and row_of(rep, "A-01")["in_gate_runs_passed"] is False, rep["gate_runs_errors"])

        # ================================================================
        # 10. Real repository read-only parse: exactly 50 unique IDs
        # ================================================================
        real = G.audit(G.ROOT)
        ids = [r["id"] for r in real["rows"]]
        check("real docs/PRD-STATUS.md parses exactly 50 unique IDs",
              len(ids) == 50 and len(set(ids)) == 50 and real["ids"]["exactly_50_unique"] is True,
              f"rows={len(ids)} unique={len(set(ids))}")
        check("real rows match docs/PRD.md defined IDs 1:1",
              real["ids"]["missing_vs_prd"] == [] and real["ids"]["extra_vs_prd"] == []
              and real["ids"]["prd_defined_count"] == 50,
              (real["ids"]["missing_vs_prd"], real["ids"]["extra_vs_prd"]))
        check("real status counts sum to 50 and all row records carry audit fields",
              sum(real["summary"]["status_counts"].values()) == 50
              and all(k in real["rows"][0] for k in ("formal_files_ready", "m0_compliant", "in_gate_runs_passed")),
              real["summary"]["status_counts"])
        check("real completed rows: summary lists compliant/non-compliant consistently",
              real["summary"]["completed"]["count"]
              == real["summary"]["completed"]["m0_compliant_count"] + len(real["summary"]["completed"]["non_compliant"]),
              real["summary"]["completed"])

        # ================================================================
        # 11. parse_id_list / plan_missing_runs
        # ================================================================
        ids, errs = G.parse_id_list("A-01, X-11  A-01")
        check("parse_id_list dedupes and splits on comma/space", ids == ["A-01", "X-11"] and errs == [], (ids, errs))
        ids, errs = G.parse_id_list("BOGUS,A-01")
        check("parse_id_list rejects malformed IDs", ids == ["A-01"] and len(errs) == 1, errs)
        ids, errs = G.parse_id_list("")
        check("parse_id_list rejects empty input", ids == [] and len(errs) == 1, errs)

        plan_rows = [
            {"id": "A-01", "status": "已完成", "code": "`src/a.blood`", "test": "`tools/passed.py`", "art": "`docs/verify/ok.png`"},
            {"id": "A-02", "status": "进行中", "code": "`src/a.blood`", "test": "`tools/unrun.py`", "art": "`docs/verify/ok.png`"},
            {"id": "A-03", "status": "进行中", "code": "`src/a.blood`", "test": "`tools/passed.py` `tools/failed.py`", "art": "`docs/verify/ok.png`"},
            {"id": "A-04", "status": "进行中", "code": "`src/a.blood`", "test": "`tools/nofile.py`", "art": "`docs/verify/ok.png`"},
            {"id": "A-05", "status": "进行中", "code": "`src/a.blood`", "test": "`blood test`", "art": "`docs/verify/ok.png`"},
        ]
        plan_runs = {
            "tools/passed.py": ok_run(),
            "tools/failed.py": {"exit_code": 1, "suite": "M0", "timestamp": "t", "log": ""},
        }
        plan_files = base_files({"tools/passed.py": "p", "tools/unrun.py": "u", "tools/failed.py": "f"})
        broot = make_repo(tmp / "plan", plan_rows, plan_runs, plan_files)
        _rep, runs_plan, skips, code = G.plan_missing_runs(broot, "A-01,A-02,A-03,A-04,A-05")
        planned = [e["script"] for e in runs_plan]
        skip_reasons = {(s["id"], s["script"]): s["reason"] for s in skips}
        check("plan_missing_runs: only missing / non-passing existing .py scripts are planned",
              code == 0 and planned == ["tools/unrun.py", "tools/failed.py"], planned)
        check("plan_missing_runs: reasons distinguish missing record vs non-passing",
              runs_plan[0]["reason"] == "missing_in_gate_runs" and runs_plan[1]["reason"] == "gate_run_not_passed",
              [e["reason"] for e in runs_plan])
        check("plan_missing_runs: already-passed / file-missing / blood-test-only IDs are skipped with reasons",
              skip_reasons.get(("A-01", "tools/passed.py")) == "already_passed_in_gate_runs"
              and skip_reasons.get(("A-04", "tools/nofile.py")) == "file_missing_on_disk"
              and ("A-05", "") in skip_reasons,
              skip_reasons)
        _rep, runs_plan, skips, code = G.plan_missing_runs(broot, "Z-99")
        check("plan_missing_runs: unknown ID returns code 2 without runs",
              code == 2 and runs_plan == [] and skips == [], code)

        # ================================================================
        # 12. run_missing with fake runner / fake Orca hooks (no external programs)
        # ================================================================
        order: list = []
        calls: list = []

        def fake_min():
            order.append("minimize")
            return ["ORCA_HWND"]

        def fake_restore(handles):
            order.append(("restore", tuple(handles)))

        codes = {"unrun.py": 0, "failed.py": 1}

        def fake_runner(cmd, cwd, timeout):
            calls.append((list(cmd), str(cwd), timeout))
            script = Path(cmd[1]).name
            rc = codes.get(script, 0)
            return SimpleNamespace(returncode=rc, stdout=f"ran {script}\n", stderr="")

        status_before = (broot / "docs" / "PRD-STATUS.md").read_bytes()
        gate_before = (broot / "docs" / "verify" / "gate-runs.json").read_bytes()
        miss_out = tmp / "missing_runs.json"
        rc, result = G.run_missing(broot, "A-02,A-03", miss_out, 7.5,
                                   runner=fake_runner, minimize_fn=fake_min, restore_fn=fake_restore)
        check("run_missing: executes planned scripts serially via injected runner",
              rc == 1 and len(calls) == 2
              and Path(calls[0][0][1]).name == "unrun.py" and Path(calls[1][0][1]).name == "failed.py"
              and all(c[2] == 7.5 and c[1] == str(broot.resolve()) for c in calls),
              calls)
        check("run_missing: Orca minimized before running and restored after (even with a FAIL)",
              order[0] == "minimize" and order[-1] == ("restore", ("ORCA_HWND",)) and len(order) == 2, order)
        saved = json.loads(miss_out.read_text(encoding="utf-8"))
        check("run_missing: result JSON records PASS/FAIL, summary and no source edits",
              saved["mode"] == "run_missing"
              and [e["status"] for e in saved["executed"]] == ["PASS", "FAIL"]
              and [e["exit_code"] for e in saved["executed"]] == [0, 1]
              and saved["summary"] == {"planned": 2, "ran": 2, "passed": 1, "failed": 1}
              and saved["prd_status_modified"] is False and saved["gate_runs_modified"] is False,
              saved["summary"])
        check("run_missing: PRD-STATUS.md and gate-runs.json are byte-identical afterwards",
              (broot / "docs" / "PRD-STATUS.md").read_bytes() == status_before
              and (broot / "docs" / "verify" / "gate-runs.json").read_bytes() == gate_before)

        # All-passing run returns 0; runner exception still restores Orca and reports FAIL.
        order.clear()
        out2 = tmp / "missing_runs_pass.json"
        rc2, res2 = G.run_missing(broot, "A-02", out2, 5.0,
                                  runner=lambda cmd, cwd, t: SimpleNamespace(returncode=0, stdout="ok", stderr=""),
                                  minimize_fn=lambda: (order.append("minimize"), ["H"])[1], restore_fn=fake_restore)
        check("run_missing: all-pass returns 0", rc2 == 0 and res2["summary"]["passed"] == 1, res2["summary"])
        check("run_missing: no-op plan (already passed) returns 0 and writes empty results",
              G.run_missing(broot, "A-01", tmp / "noop.json", 5.0,
                            runner=fake_runner, minimize_fn=lambda: ["H"], restore_fn=lambda h: None)[0] == 0)

        order.clear()

        def raising_runner(cmd, cwd, timeout):
            raise RuntimeError("simulated crash")

        rc3, res3 = G.run_missing(broot, "A-02", tmp / "missing_runs_exc.json", 5.0,
                                  runner=raising_runner, minimize_fn=fake_min, restore_fn=fake_restore)
        check("run_missing: runner exception recorded as FAIL and Orca still restored",
              rc3 == 1 and res3["executed"][0]["status"] == "FAIL"
              and "simulated crash" in res3["executed"][0].get("error", "")
              and order[0] == "minimize" and order[-1] == ("restore", ("ORCA_HWND",)), order)

        # CLI validation for --run-missing (must not execute anything / write output).
        bad_out = tmp / "should_not_exist.json"
        rc_a = G.main(["--root", str(broot), "--run-missing", "BOGUS", "--missing-out", str(bad_out)])
        rc_b = G.main(["--root", str(broot), "--run-missing", "", "--missing-out", str(bad_out)])
        rc_c = G.main(["--root", str(broot), "--run-missing", "A-99", "--missing-out", str(bad_out)])
        check("--run-missing rejects malformed / empty / unknown IDs with exit 2 and no output file",
              rc_a == 2 and rc_b == 2 and rc_c == 2 and not bad_out.exists(), (rc_a, rc_b, rc_c))
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("unexpected_test_exception", False, "see traceback")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [r for r in RESULTS if not r[1]]
    print(f"SUMMARY {len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    return 0 if RESULTS and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
