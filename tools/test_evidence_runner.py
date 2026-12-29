#!/usr/bin/env python3
"""Pure-Python unit tests for tools/run_prd_evidence.py (no external programs, no GUI).

Run:  python tools/test_evidence_runner.py   (exit 0 iff every check passes)

All runs use tempfile fixtures, a temp copy of the real docs/verify/gate-runs.json structure
(read-only from the repo), an injected fake runner / fake process & window hooks, and an
in-memory compatibility check against the real tools/check-prd-coverage.py (loaded via
importlib and pointed at a 50-ID fixture). Nothing here touches the real gate-runs.json,
real logs, tidebar.exe, Orca windows, tasklist/taskkill, or any subprocess.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import run_prd_evidence as R  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []

M0_GATE_REL = "tools/tests/" + "m0_" + "gate.py"
CANDIDATES = [
    "tools/verify-panel-motion.py",
    "tools/verify-startmenu.py",
    "tools/verify-panels.py",
    "tools/verify-notify.py",
    "tools/verify-wave2-panels.py",
    "tools/verify-switcher.py",
    "tools/verify-tray.py",
]
REFUSED_MSG = "有别的 Tidebar 进程在跑，为避免互斥冲突退出"
NOOP_SLEEP = lambda _s: None  # noqa: E731


def check(name: str, cond, detail="") -> bool:
    ok = bool(cond)
    RESULTS.append((name, ok, str(detail)))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""))
    return ok


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FakeRunner:
    def __init__(self, outcomes=None, default_rc=0, on_call=None):
        self.outcomes = dict(outcomes or {})
        self.default_rc = default_rc
        self.on_call = on_call
        self.calls: list[dict] = []

    def __call__(self, cmd, cwd, timeout_s):
        cwd_p = Path(cwd)
        try:
            script = Path(cmd[1]).resolve().relative_to(cwd_p.resolve()).as_posix()
        except Exception:  # noqa: BLE001
            script = Path(cmd[1]).name
        self.calls.append({"script": script, "cmd": [str(c) for c in cmd], "cwd": cwd_p, "timeout_s": timeout_s})
        if self.on_call is not None:
            self.on_call(script)
        outcome = self.outcomes.get(script, self.outcomes.get("*"))
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(cmd, timeout_s)
        if isinstance(outcome, BaseException):
            raise outcome
        rc = self.default_rc if outcome is None else outcome
        return SimpleNamespace(returncode=rc, stdout=f"STDOUT[{script}]\n", stderr=f"STDERR[{script}]\n")


class Hooks:
    def __init__(self, running=None, handles=("h1",), clear_on_kill=True):
        self.current_running = list(running or [])
        self.handles = list(handles)
        self.clear_on_kill = clear_on_kill
        self.detect_calls = 0
        self.kill_calls = 0
        self.minimize_calls = 0
        self.restore_calls = 0
        self.kill_events: list[list] = []
        self.restored: list[list] = []
        self.order: list[str] = []

    def detect(self):
        self.detect_calls += 1
        return list(self.current_running)

    def kill(self):
        self.kill_calls += 1
        self.kill_events.append(list(self.current_running))
        self.order.append("kill")
        if self.clear_on_kill:
            self.current_running = []

    def minimize(self):
        self.minimize_calls += 1
        self.order.append("minimize")
        return list(self.handles)

    def restore(self, handles):
        self.restore_calls += 1
        self.restored.append(list(handles or []))
        self.order.append("restore")


def call_run(root, *, only=None, out=None, dry_run=False, timeout_s=R.DEFAULT_TIMEOUT_S,
             kill_existing=False, runner=None, hooks=None):
    hooks = hooks or Hooks()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc, res = R.run_evidence(
            root, only=only, out=out, dry_run=dry_run, timeout_s=timeout_s,
            kill_existing=kill_existing, runner=runner,
            detect_fn=hooks.detect, kill_fn=hooks.kill,
            minimize_fn=hooks.minimize, restore_fn=hooks.restore, sleeper=NOOP_SLEEP,
        )
    return rc, res, buf.getvalue()


def call_main(argv, *, runner=None, hooks=None):
    hooks = hooks or Hooks()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(
            argv, runner=runner, detect_fn=hooks.detect, kill_fn=hooks.kill,
            minimize_fn=hooks.minimize, restore_fn=hooks.restore, sleeper=NOOP_SLEEP,
        )
    return rc, buf.getvalue()


def fixture_gate_data() -> dict:
    """Live gate-runs.json structure with the 7 candidate scripts stripped, so fixtures
    deterministically exercise fresh candidate recording both before and after backfill."""
    data = json.loads((ROOT / "docs" / "verify" / "gate-runs.json").read_text(encoding="utf-8"))
    for k in CANDIDATES:
        (data.get("runs") or {}).pop(k, None)
    return data


def make_fixture(base: Path, name: str) -> Path:
    root = base / name
    (root / "docs" / "verify" / "m0").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "verify" / "m2").mkdir(parents=True, exist_ok=True)
    (root / "tools" / "tests").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "verify" / "gate-runs.json").write_text(
        json.dumps(fixture_gate_data(), ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copyfile(ROOT / "docs" / "PRD-STATUS.md", root / "docs" / "PRD-STATUS.md")
    for rel in CANDIDATES + [M0_GATE_REL, "tools/not-allowed.py", "tools/verify-extra.py",
                             "tools/tests/run-blood-tests.py"]:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# fake script for tests\n", encoding="utf-8")
    return root


def write_out_copy(base: Path, rel: str) -> Path:
    out = base / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fixture_gate_data(), ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def list_files_under(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}


def load_check_prd_coverage():
    spec = importlib.util.spec_from_file_location("check_prd_coverage_mod", ROOT / "tools" / "check-prd-coverage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_coverage_gate(base: Path, name: str, gate_runs_path: Path, test_rel: str,
                      artifact_rel: str, artifact_src: Path | None = None) -> tuple[int, str]:
    """Run the real tools/check-prd-coverage.py main() against a 50-ID temp fixture."""
    cov_root = base / name
    (cov_root / "src").mkdir(parents=True, exist_ok=True)
    (cov_root / "docs").mkdir(parents=True, exist_ok=True)
    (cov_root / "src" / "a.blood").write_text("// fake code\n", encoding="utf-8")
    test_path = cov_root / test_rel
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text("# fake test\n", encoding="utf-8")
    art_path = cov_root / artifact_rel
    art_path.parent.mkdir(parents=True, exist_ok=True)
    if artifact_src is not None and Path(artifact_src).is_file():
        shutil.copyfile(artifact_src, art_path)
    else:
        art_path.write_text("evidence\n", encoding="utf-8")

    ids = [f"A-{i:02d}" for i in range(1, 26)] + [f"B-{i:02d}" for i in range(1, 26)]
    prd_lines = ["# PRD fixture", "", "| ID | 功能 |", "|---|---|"]
    prd_lines += [f"| {cid} | fixture |" for cid in ids]
    (cov_root / "docs" / "PRD.md").write_text("\n".join(prd_lines) + "\n", encoding="utf-8")

    status_lines = [
        "# PRD-STATUS fixture", "",
        "| ID | 状态 | 代码位置 | 测试脚本 | 截图或验证产物路径 | 备注 |",
        "|---|---|---|---|---|---|",
    ]
    status_lines += [f"| {cid} | 未开始 | - | - | - | fixture |" for cid in ids[:-1]]
    done = ids[-1]
    status_lines.append(f"| {done} | 已完成 | `src/a.blood` | `{test_rel}` | `{artifact_rel}` | fixture |")
    (cov_root / "docs" / "PRD-STATUS.md").write_text("\n".join(status_lines) + "\n", encoding="utf-8")

    cov = load_check_prd_coverage()
    saved = (cov.ROOT, cov.PRD, cov.STATUS, cov.GATE_RUNS)
    cov.ROOT = cov_root
    cov.PRD = cov_root / "docs" / "PRD.md"
    cov.STATUS = cov_root / "docs" / "PRD-STATUS.md"
    cov.GATE_RUNS = Path(gate_runs_path)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = cov.main()
    finally:
        cov.ROOT, cov.PRD, cov.STATUS, cov.GATE_RUNS = saved
    return rc, buf.getvalue()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="evidence-runner-test-"))
    real_gate = ROOT / "docs" / "verify" / "gate-runs.json"
    real_sha = sha256(real_gate)
    live_data = json.loads(real_gate.read_text(encoding="utf-8"))
    real_data = fixture_gate_data()
    old_runs = copy.deepcopy(real_data["runs"])
    try:
        # =================================================================================
        # 1. --list: deterministic on a snapshot copy (immune to live backfill progress),
        #    plus live-repo read-only consistency against an independent recomputation.
        # =================================================================================
        snap = tmp / "live_snapshot"
        (snap / "docs" / "verify").mkdir(parents=True)
        shutil.copy2(ROOT / "docs" / "PRD-STATUS.md", snap / "docs" / "PRD-STATUS.md")
        shutil.copy2(real_gate, snap / "docs" / "verify" / "gate-runs.json")
        rows, _ = R.gate_audit.parse_status_rows(snap / "docs" / "PRD-STATUS.md")
        expected_panels_ids = set()
        for row in rows:
            for p in R.gate_audit.extract_paths(row["test_cell"]):
                if p.endswith(".py"):
                    f = snap / p.replace("\\", "/")
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("# fixture stub\n", encoding="utf-8")
                    if p.replace("\\", "/") == "tools/verify-panels.py":
                        expected_panels_ids.add(row["id"])
        snap_gate = snap / "docs" / "verify" / "gate-runs.json"
        snap_data = json.loads(snap_gate.read_text(encoding="utf-8"))
        snap_data.setdefault("runs", {}).pop("tools/verify-panels.py", None)
        snap_gate.write_text(json.dumps(snap_data, ensure_ascii=False, indent=2), encoding="utf-8")
        snap_sha = sha256(snap_gate)

        info = R.collect_candidates(snap)
        cand_scripts = [c["script"] for c in info["candidates"]]
        check("snapshot list: verify-panels.py is a candidate", "tools/verify-panels.py" in cand_scripts, cand_scripts)
        check("snapshot list: all candidates are runnable existing files",
              bool(info["candidates"]) and all(c["runnable"] and c["exists"] and c["allowed"] for c in info["candidates"]))
        panels_cand = next(c for c in info["candidates"] if c["script"] == "tools/verify-panels.py")
        check("snapshot list: verify-panels.py maps to expected PRD rows and missing reason",
              set(panels_cand["ids"]) == expected_panels_ids and panels_cand["reason"] == "missing_in_gate_runs",
              panels_cand)
        list_runner = FakeRunner()
        list_hooks = Hooks()
        rc, out = call_main(["--root", str(snap), "--list"], runner=list_runner, hooks=list_hooks)
        check("snapshot --list exits 0", rc == 0, rc)
        check("snapshot --list prints exact candidate count and verify-panels.py",
              f"[list] scripts missing a passing M0 gate run: {len(cand_scripts)}" in out
              and "tools/verify-panels.py" in out, out[:200])
        check("snapshot --list calls no runner or GUI/process hooks",
              list_runner.calls == [] and list_hooks.detect_calls == 0
              and list_hooks.minimize_calls == 0 and list_hooks.kill_calls == 0)
        check("snapshot gate-runs.json unchanged after --list", sha256(snap_gate) == snap_sha)
        check("snapshot m0 log dir untouched by --list",
              not (snap / "docs/verify/m0/verify-panels.log").exists())

        # Independent recomputation of expected live candidates (works before and after backfill).
        live_rows, _ = R.gate_audit.parse_status_rows(ROOT / "docs" / "PRD-STATUS.md")
        live_runs = {}
        for script, value in (live_data.get("runs") or {}).items():
            rec = R._latest_record(value)
            if isinstance(rec, dict):
                live_runs[str(script)] = rec
        expected_live = set()
        for row in live_rows:
            for script in R.gate_audit.extract_paths(row["test_cell"]):
                if not script.endswith(".py"):
                    continue
                rec = live_runs.get(script)
                if rec is not None and R.gate_audit.gate_record_ok(rec):
                    continue
                norm = script.replace("\\", "/")
                if norm.startswith("./"):
                    norm = norm[2:]
                if R.script_scope_error(norm) is None and (ROOT / norm).is_file():
                    expected_live.add(norm)
        live_info = R.collect_candidates(ROOT)
        live_cand = {c["script"] for c in live_info["candidates"]}
        live_runner = FakeRunner()
        live_hooks = Hooks()
        live_rc, _ = call_main(["--root", str(ROOT), "--list"], runner=live_runner, hooks=live_hooks)
        check("live --list matches independent candidate recomputation",
              live_rc == 0 and live_cand == expected_live, sorted(live_cand ^ expected_live))
        check("live --list calls no runner or GUI/process hooks and leaves gate-runs unchanged",
              live_runner.calls == [] and live_hooks.detect_calls == 0
              and live_hooks.minimize_calls == 0 and live_hooks.kill_calls == 0
              and sha256(real_gate) == real_sha)

        # =================================================================================
        # 2. Fake run exit 0 -> native gate-runs record + check-prd-coverage acceptance
        # =================================================================================
        root2 = make_fixture(tmp, "run_ok")
        out2 = write_out_copy(tmp, "out_ok/gate-runs.json")
        runner2 = FakeRunner(default_rc=0)
        hooks2 = Hooks(running=[], handles=["h1"])
        rc, res2, out_txt = call_run(root2, only="verify-panels.py", out=out2, timeout_s=42,
                                     runner=runner2, hooks=hooks2)
        check("exit-0 run: return code 0 and ok", rc == 0 and res2["ok"] is True, (rc, res2.get("summary")))
        check("exit-0 run: fake runner called exactly once", len(runner2.calls) == 1, len(runner2.calls))
        call2 = runner2.calls[0]
        check("exit-0 run: command is python <repo>/tools/verify-panels.py",
              call2["cmd"] == [sys.executable, str((root2 / "tools/verify-panels.py").resolve())],
              call2["cmd"])
        check("exit-0 run: cwd is repo root and timeout passed through",
              call2["cwd"] == root2.resolve() and call2["timeout_s"] == 42.0,
              (str(call2["cwd"]), call2["timeout_s"]))
        check("exit-0 run: minimize once then restore once in order",
              hooks2.minimize_calls == 1 and hooks2.restore_calls == 1
              and hooks2.restored == [["h1"]] and hooks2.order == ["minimize", "restore"],
              hooks2.order)
        log2 = root2 / "docs/verify/m0/verify-panels.log"
        check("exit-0 run: fallback log written to docs/verify/m0/<stem>.log",
              log2.is_file() and "STDOUT[tools/verify-panels.py]" in log2.read_text(encoding="utf-8")
              and "STDERR[tools/verify-panels.py]" in log2.read_text(encoding="utf-8"))
        new2 = json.loads(out2.read_text(encoding="utf-8"))
        rec2 = new2["runs"].get("tools/verify-panels.py")
        check("exit-0 run: record exists under runs[script]", isinstance(rec2, dict), rec2)
        check("exit-0 run: record has exactly m0_gate/_gate_util keys",
              isinstance(rec2, dict) and set(rec2.keys()) == {"exit_code", "suite", "timestamp", "log"},
              list(rec2.keys()) if isinstance(rec2, dict) else rec2)
        check("exit-0 run: exit_code int 0, suite M0, log path correct",
              rec2.get("exit_code") == 0 and isinstance(rec2.get("exit_code"), int)
              and rec2.get("suite") == "M0" and rec2.get("log") == "docs/verify/m0/verify-panels.log",
              (rec2.get("exit_code"), rec2.get("suite"), rec2.get("log")))
        try:
            ts2 = datetime.fromisoformat(rec2["timestamp"])
            ts_ok = ts2.tzinfo is not None
        except Exception:  # noqa: BLE001
            ts_ok = False
        check("exit-0 run: timestamp is timezone-aware ISO-8601", ts_ok, rec2.get("timestamp"))
        check("exit-0 run: all existing old records preserved verbatim",
              all(new2["runs"].get(k) == v for k, v in old_runs.items())
              and len(new2["runs"]) == len(old_runs) + 1,
              f"old={len(old_runs)} new={len(new2['runs'])}")
        check("exit-0 run: no .tmp residue in output dir",
              not any(p.name.endswith(".tmp") for p in out2.parent.iterdir()), list(out2.parent.iterdir()))
        check("exit-0 run: temp root default gate-runs.json untouched (--out used)",
              json.loads((root2 / "docs/verify/gate-runs.json").read_text(encoding="utf-8")) == real_data)
        check("exit-0 run: result summary 1 planned / 1 ran / 1 passed",
              res2["summary"] == {"planned": 1, "ran": 1, "passed": 1, "failed": 0}, res2["summary"])

        cov_rc, cov_out = run_coverage_gate(
            tmp, "cov_pass", out2, "tools/verify-panels.py",
            "docs/verify/m0/verify-panels.log", artifact_src=log2,
        )
        check("check-prd-coverage.py PASSES with the newly written M0 record",
              cov_rc == 0 and "PRD-COVERAGE] PASS" in cov_out, (cov_rc, cov_out.strip()[:200]))
        cov2_rc, cov2_out = run_coverage_gate(
            tmp, "cov_pass2", out2, "tools/verify-panels.py",
            "docs/verify/m0/verify-panels.log", artifact_src=log2,
        )
        check("check-prd-coverage.py stays PASS on repeat load",
              cov2_rc == 0 and "PRD-COVERAGE] PASS" in cov2_out)

        # =================================================================================
        # 3. Registered PRD-STATUS log paths + serial multi-script order
        # =================================================================================
        root3 = make_fixture(tmp, "run_logpath")
        out3 = write_out_copy(tmp, "out_logpath/gate-runs.json")
        runner3 = FakeRunner(default_rc=0)
        hooks3 = Hooks(running=[])
        rc, res3, _ = call_run(root3, only="verify-notify.py,verify-tray.py", out=out3,
                               runner=runner3, hooks=hooks3)
        new3 = json.loads(out3.read_text(encoding="utf-8"))
        rec3n = new3["runs"].get("tools/verify-notify.py", {})
        rec3t = new3["runs"].get("tools/verify-tray.py", {})
        check("multi run: both scripts ran serially in whitelist order",
              rc == 0 and [c["script"] for c in runner3.calls] == ["tools/verify-notify.py", "tools/verify-tray.py"],
              [c["script"] for c in runner3.calls])
        check("registered log: verify-notify uses PRD-STATUS docs/verify/m2/verify-notify.log",
              rec3n.get("log") == "docs/verify/m2/verify-notify.log"
              and (root3 / "docs/verify/m2/verify-notify.log").is_file(), rec3n.get("log"))
        check("registered log: verify-tray uses PRD-STATUS docs/verify/m2/verify-tray.log",
              rec3t.get("log") == "docs/verify/m2/verify-tray.log"
              and (root3 / "docs/verify/m2/verify-tray.log").is_file(), rec3t.get("log"))
        check("multi run: both records exit 0 / M0, old records preserved",
              rec3n.get("exit_code") == 0 and rec3n.get("suite") == "M0"
              and rec3t.get("exit_code") == 0 and rec3t.get("suite") == "M0"
              and all(new3["runs"].get(k) == v for k, v in old_runs.items())
              and len(new3["runs"]) == len(old_runs) + 2)
        check("multi run: one minimize + one restore for the whole batch",
              hooks3.minimize_calls == 1 and hooks3.restore_calls == 1, hooks3.order)
        cov3_rc, cov3_out = run_coverage_gate(
            tmp, "cov_notify", out3, "tools/verify-notify.py",
            "docs/verify/m2/verify-notify.log", artifact_src=root3 / "docs/verify/m2/verify-notify.log",
        )
        check("check-prd-coverage.py PASSES for registered-m2-log record", cov3_rc == 0, cov3_out[:160])

        # =================================================================================
        # 4. Fake runner non-zero exit: recorded truthfully, never judged passed
        # =================================================================================
        root4 = make_fixture(tmp, "run_fail")
        out4 = write_out_copy(tmp, "out_fail/gate-runs.json")
        runner4 = FakeRunner(outcomes={"tools/verify-panels.py": 3})
        rc, res4, _ = call_run(root4, only="tools/verify-panels.py", out=out4,
                               runner=runner4, hooks=Hooks(running=[]))
        new4 = json.loads(out4.read_text(encoding="utf-8"))
        rec4 = new4["runs"].get("tools/verify-panels.py", {})
        check("exit-3 run: tool returns 1 and reports failed", rc == 1 and res4["ok"] is False, (rc, res4["summary"]))
        check("exit-3 run: record exit_code == 3, suite M0, log written",
              rec4.get("exit_code") == 3 and rec4.get("suite") == "M0"
              and (root4 / rec4.get("log", "")).is_file(), rec4)
        check("exit-3 run: old records still preserved",
              all(new4["runs"].get(k) == v for k, v in old_runs.items())
              and len(new4["runs"]) == len(old_runs) + 1)
        check("exit-3 run: result status FAIL", res4["executed"][0]["status"] == "FAIL", res4["executed"])
        cov4_rc, cov4_out = run_coverage_gate(
            tmp, "cov_fail", out4, "tools/verify-panels.py",
            "docs/verify/m0/verify-panels.log", artifact_src=root4 / "docs/verify/m0/verify-panels.log",
        )
        check("check-prd-coverage.py REJECTS non-zero M0 record",
              cov4_rc == 1 and "did not exit 0" in cov4_out, (cov4_rc, cov4_out.strip()[:220]))

        # =================================================================================
        # 5. Fake runner TimeoutExpired: safe non-zero record, no crash
        # =================================================================================
        root5 = make_fixture(tmp, "run_timeout")
        out5 = write_out_copy(tmp, "out_timeout/gate-runs.json")
        runner5 = FakeRunner(outcomes={"tools/verify-panels.py": "timeout"})
        rc, res5, out5_txt = call_run(root5, only="tools/verify-panels.py", out=out5, timeout_s=7.5,
                                      runner=runner5, hooks=Hooks(running=[]))
        new5 = json.loads(out5.read_text(encoding="utf-8"))
        rec5 = new5["runs"].get("tools/verify-panels.py", {})
        log5_txt = (root5 / rec5.get("log", "missing")).read_text(encoding="utf-8") \
            if (root5 / rec5.get("log", "missing")).is_file() else ""
        check("timeout: tool does not crash, returns 1", rc == 1 and res5["ok"] is False, (rc, res5["summary"]))
        check("timeout: timeout_s passed to runner", runner5.calls and runner5.calls[0]["timeout_s"] == 7.5)
        check("timeout: record exit_code is non-zero int and suite M0",
              isinstance(rec5.get("exit_code"), int) and rec5.get("exit_code") != 0
              and rec5.get("suite") == "M0", rec5)
        check("timeout: log contains TIMEOUT and timeout value",
              "TIMEOUT" in log5_txt and "7.5" in log5_txt, log5_txt[:160])
        check("timeout: old records preserved and JSON valid",
              all(new5["runs"].get(k) == v for k, v in old_runs.items()))
        cov5_rc, cov5_out = run_coverage_gate(
            tmp, "cov_timeout", out5, "tools/verify-panels.py",
            "docs/verify/m0/verify-panels.log", artifact_src=root5 / rec5.get("log", ""),
        )
        check("check-prd-coverage.py REJECTS timed-out record", cov5_rc == 1, cov5_out[:160])

        # =================================================================================
        # 6. Generic runner exception: recorded as failure, no crash
        # =================================================================================
        root6 = make_fixture(tmp, "run_exc")
        out6 = write_out_copy(tmp, "out_exc/gate-runs.json")
        runner6 = FakeRunner(outcomes={"tools/verify-panels.py": RuntimeError("boom-runner")})
        rc, res6, _ = call_run(root6, only="tools/verify-panels.py", out=out6,
                               runner=runner6, hooks=Hooks(running=[]))
        new6 = json.loads(out6.read_text(encoding="utf-8"))
        rec6 = new6["runs"].get("tools/verify-panels.py", {})
        log6_txt = (root6 / rec6.get("log", "")).read_text(encoding="utf-8") \
            if (root6 / rec6.get("log", "")).is_file() else ""
        check("runner exception: returns 1, exit_code 1, log records exception",
              rc == 1 and rec6.get("exit_code") == 1 and "boom-runner" in log6_txt, (rc, rec6, log6_txt[:100]))

        # =================================================================================
        # 7. Multi-script partial failure: serial order + both records written
        # =================================================================================
        root7 = make_fixture(tmp, "run_partial")
        out7 = write_out_copy(tmp, "out_partial/gate-runs.json")
        runner7 = FakeRunner(outcomes={"tools/verify-panels.py": 0, "tools/verify-notify.py": 2})
        rc, res7, _ = call_run(root7, only="verify-panels.py,verify-notify.py", out=out7,
                               runner=runner7, hooks=Hooks(running=[]))
        new7 = json.loads(out7.read_text(encoding="utf-8"))
        check("partial failure: serial order panels -> notify",
              [c["script"] for c in runner7.calls] == ["tools/verify-panels.py", "tools/verify-notify.py"])
        check("partial failure: rc 1, first PASS second FAIL, both recorded",
              rc == 1 and new7["runs"]["tools/verify-panels.py"]["exit_code"] == 0
              and new7["runs"]["tools/verify-notify.py"]["exit_code"] == 2
              and res7["summary"] == {"planned": 2, "ran": 2, "passed": 1, "failed": 1},
              res7["summary"])
        check("partial failure: both logs exist, old records preserved, no tmp",
              (root7 / "docs/verify/m0/verify-panels.log").is_file()
              and (root7 / "docs/verify/m2/verify-notify.log").is_file()
              and all(new7["runs"].get(k) == v for k, v in old_runs.items())
              and not any(p.name.endswith(".tmp") for p in out7.parent.iterdir()))

        # =================================================================================
        # 8. Refusals: m0_gate.py recursion guard + invalid whitelist
        # =================================================================================
        root8 = make_fixture(tmp, "run_reject")
        out8 = write_out_copy(tmp, "out_reject/gate-runs.json")
        out8_before = sha256(out8)
        for token in (M0_GATE_REL, "m0_gate.py", M0_GATE_REL + ",tools/verify-panels.py"):
            runner8 = FakeRunner()
            hooks8 = Hooks()
            rc, out = call_main(["--root", str(root8), "--out", str(out8), "--only", token],
                                runner=runner8, hooks=hooks8)
            check(f"recursion guard: --only {token!r} refused (rc 2, no runner/hooks/write)",
                  rc == 2 and runner8.calls == [] and hooks8.detect_calls == 0
                  and hooks8.minimize_calls == 0 and sha256(out8) == out8_before
                  and "m0_gate" in out.lower(), (rc, out.strip()[:140]))
        for bad in ("../verify-panels.py", "tools/not-allowed.py",
                    "tools/verify-does-not-exist.py", "C:/outside.py", ""):
            runner8b = FakeRunner()
            hooks8b = Hooks()
            rc, out = call_main(["--root", str(root8), "--out", str(out8), "--only", bad],
                                runner=runner8b, hooks=hooks8b)
            check(f"whitelist guard: --only {bad!r} refused (rc 2, no execution)",
                  rc == 2 and runner8b.calls == [] and hooks8b.detect_calls == 0
                  and sha256(out8) == out8_before, (rc, out.strip()[:140]))
        check("whitelist guard: gate-runs.json untouched by all refused invocations",
              sha256(out8) == out8_before)

        # =================================================================================
        # 9. Default safety: no --only -> real runner never called
        # =================================================================================
        root9 = make_fixture(tmp, "run_no_only")
        out9 = write_out_copy(tmp, "out_no_only/gate-runs.json")
        out9_before = sha256(out9)
        runner9 = FakeRunner()
        hooks9 = Hooks()
        buf9 = io.StringIO()
        with contextlib.redirect_stdout(buf9):
            rc9, res9 = R.run_evidence(
                root9, only=None, out=out9, runner=runner9,
                detect_fn=hooks9.detect, kill_fn=hooks9.kill,
                minimize_fn=hooks9.minimize, restore_fn=hooks9.restore, sleeper=NOOP_SLEEP,
            )
        check("no --only: run_evidence refuses with rc 2 and runner calls == 0",
              rc9 == 2 and runner9.calls == [] and res9.get("error") == "only_required",
              (rc9, res9.get("error")))
        check("no --only: no hooks called and gate-runs unchanged",
              hooks9.detect_calls == 0 and hooks9.kill_calls == 0 and hooks9.minimize_calls == 0
              and hooks9.restore_calls == 0 and sha256(out9) == out9_before)
        runner9b = FakeRunner()
        hooks9b = Hooks()
        rc9b, out9b = call_main(["--root", str(root9), "--out", str(out9)],
                                runner=runner9b, hooks=hooks9b)
        check("no --only via CLI: rc 2, injected runner called 0 times",
              rc9b == 2 and runner9b.calls == [] and sha256(out9) == out9_before
              and "--only" in out9b, (rc9b, out9b.strip()[:160]))

        # =================================================================================
        # 10. tidebar.exe already running: refuse by default; --kill-existing explicit
        # =================================================================================
        root10 = make_fixture(tmp, "run_existing")
        out10 = write_out_copy(tmp, "out_existing/gate-runs.json")
        out10_before = sha256(out10)
        runner10 = FakeRunner()
        hooks10 = Hooks(running=["4321"])
        rc10, out10_txt = call_main(
            ["--root", str(root10), "--out", str(out10), "--only", "verify-panels.py"],
            runner=runner10, hooks=hooks10,
        )
        check("existing tidebar: refuses with rc 3 and exact warning",
              rc10 == 3 and REFUSED_MSG in out10_txt, (rc10, out10_txt.strip()[:160]))
        check("existing tidebar: runner/kill/minimize/restore never called, no write",
              runner10.calls == [] and hooks10.kill_calls == 0 and hooks10.minimize_calls == 0
              and hooks10.restore_calls == 0 and sha256(out10) == out10_before
              and not (root10 / "docs/verify/m0/verify-panels.log").exists())
        hooks10b = Hooks(running=["4321"], clear_on_kill=True)
        runner10b = FakeRunner()
        rc10b, out10b_txt = call_main(
            ["--root", str(root10), "--out", str(out10), "--only", "verify-panels.py", "--kill-existing"],
            runner=runner10b, hooks=hooks10b,
        )
        check("--kill-existing: kills once before minimize/run, then succeeds",
              rc10b == 0 and hooks10b.kill_calls == 1 and len(runner10b.calls) == 1
              and hooks10b.minimize_calls == 1 and hooks10b.restore_calls == 1
              and hooks10b.order.index("kill") < hooks10b.order.index("minimize")
              and hooks10b.order.index("minimize") < hooks10b.order.index("restore"),
              (rc10b, hooks10b.order))
        new10b = json.loads(out10.read_text(encoding="utf-8"))
        check("--kill-existing: record written exit 0",
              new10b["runs"]["tools/verify-panels.py"]["exit_code"] == 0
              and new10b["runs"]["tools/verify-panels.py"]["suite"] == "M0")
        hooks10c = Hooks(running=["4321"], clear_on_kill=False)
        runner10c = FakeRunner()
        out10c = write_out_copy(tmp, "out_existing_c/gate-runs.json")
        out10c_before = sha256(out10c)
        rc10c, out10c_txt = call_main(
            ["--root", str(root10), "--out", str(out10c), "--only", "verify-panels.py", "--kill-existing"],
            runner=runner10c, hooks=hooks10c,
        )
        check("--kill-existing: if tidebar still running afterwards, refuse rc 3",
              rc10c == 3 and runner10c.calls == [] and hooks10c.kill_calls == 1
              and sha256(out10c) == out10c_before and REFUSED_MSG in out10c_txt,
              (rc10c, out10c_txt.strip()[:140]))

        # =================================================================================
        # 11. Pre/post cleanup of test-launched tidebar.exe; finally restore on error
        # =================================================================================
        root11 = make_fixture(tmp, "run_cleanup")
        out11 = write_out_copy(tmp, "out_cleanup/gate-runs.json")
        hooks11 = Hooks(running=[])
        runner11 = FakeRunner(default_rc=0, on_call=lambda _s: setattr(hooks11, "current_running", ["777"]))
        rc11, res11, _ = call_run(root11, only="verify-panels.py,verify-notify.py", out=out11,
                                  runner=runner11, hooks=hooks11)
        check("cleanup: leftover tidebar.exe killed after each script (2 kills)",
              rc11 == 0 and hooks11.kill_calls == 2 and hooks11.kill_events == [["777"], ["777"]],
              (hooks11.kill_calls, hooks11.kill_events))
        check("cleanup: both records written + restore called once",
              len(hooks11.restored) == 1 and res11["summary"]["passed"] == 2, hooks11.order)

        root11b = make_fixture(tmp, "run_finally")
        out11b = write_out_copy(tmp, "out_finally/gate-runs.json")
        out11b_before = sha256(out11b)
        hooks11b = Hooks(running=[], handles=["win-9"])
        orig_update = R.update_gate_runs

        def _broken_update(*_a, **_k):
            raise RuntimeError("simulated-gate-runs-write-failure")

        R.update_gate_runs = _broken_update
        try:
            rc11b, res11b, out11b_txt = call_run(root11b, only="verify-panels.py", out=out11b,
                                                  runner=FakeRunner(default_rc=0), hooks=hooks11b)
        finally:
            R.update_gate_runs = orig_update
        check("finally: window restore still runs when gate-runs write fails",
              rc11b == 1 and hooks11b.minimize_calls == 1 and hooks11b.restore_calls == 1
              and hooks11b.restored == [["win-9"]] and sha256(out11b) == out11b_before
              and "simulated-gate-runs-write-failure" in out11b_txt,
              (rc11b, hooks11b.order))

        # =================================================================================
        # 12. Corrupt/invalid existing gate-runs.json is never silently overwritten
        # =================================================================================
        root12 = make_fixture(tmp, "run_corrupt")
        corrupt_out = tmp / "corrupt_out" / "gate-runs.json"
        corrupt_out.parent.mkdir(parents=True, exist_ok=True)
        corrupt_text = "{ this is not valid json"
        corrupt_out.write_text(corrupt_text, encoding="utf-8")
        runner12 = FakeRunner()
        hooks12 = Hooks()
        rc12, out12_txt = call_main(
            ["--root", str(root12), "--out", str(corrupt_out), "--only", "verify-panels.py"],
            runner=runner12, hooks=hooks12,
        )
        check("corrupt gate-runs: refused (rc 1), nothing executed, file bytes preserved",
              rc12 == 1 and runner12.calls == [] and hooks12.minimize_calls == 0
              and corrupt_out.read_text(encoding="utf-8") == corrupt_text,
              (rc12, out12_txt.strip()[:140]))
        bad_struct = tmp / "bad_struct" / "gate-runs.json"
        bad_struct.parent.mkdir(parents=True, exist_ok=True)
        bad_struct.write_text('{"runs": []}', encoding="utf-8")
        runner12b = FakeRunner()
        rc12b, _ = call_main(
            ["--root", str(root12), "--out", str(bad_struct), "--only", "verify-panels.py"],
            runner=runner12b, hooks=Hooks(),
        )
        check("invalid runs type: refused (rc 1), nothing executed, bytes preserved",
              rc12b == 1 and runner12b.calls == [] and bad_struct.read_text(encoding="utf-8") == '{"runs": []}')

        # =================================================================================
        # 13. Atomic writer: no .tmp residue, cleans .tmp on os.replace failure
        # =================================================================================
        atomic_path = tmp / "atomic" / "gate-runs.json"
        atomic_data = {"runs": {"tools/x.py": R.make_record(0, "docs/verify/m0/x.log")}}
        R.write_gate_runs_atomic(atomic_path, atomic_data)
        check("atomic write: valid JSON + trailing newline + no .tmp residue",
              json.loads(atomic_path.read_text(encoding="utf-8")) == atomic_data
              and atomic_path.read_text(encoding="utf-8").endswith("\n")
              and not any(p.name.endswith(".tmp") for p in atomic_path.parent.iterdir()))
        before_fail = atomic_path.read_text(encoding="utf-8")
        orig_replace = R.os.replace

        def _boom_replace(*_a, **_k):
            raise OSError("simulated os.replace failure")

        R.os.replace = _boom_replace
        raised = False
        try:
            R.write_gate_runs_atomic(atomic_path, {"runs": {}})
        except OSError:
            raised = True
        finally:
            R.os.replace = orig_replace
        check("atomic write: failure raises and cleans up .tmp, original intact",
              raised and not any(p.name.endswith(".tmp") for p in atomic_path.parent.iterdir())
              and atomic_path.read_text(encoding="utf-8") == before_fail)

        # =================================================================================
        # 14. --dry-run: fake simulation, prints planned records, writes/calls nothing
        # =================================================================================
        root14 = make_fixture(tmp, "run_dry")
        out14 = write_out_copy(tmp, "out_dry/gate-runs.json")
        out14_before = sha256(out14)
        files14_before = list_files_under(root14 / "docs" / "verify")
        runner14 = FakeRunner()
        hooks14 = Hooks()
        rc14, out14_txt = call_main(
            ["--root", str(root14), "--out", str(out14), "--dry-run",
             "--only", "verify-panels.py,verify-notify.py"],
            runner=runner14, hooks=hooks14,
        )
        check("dry-run --only: rc 0, fake runner/hooks unused, nothing written",
              rc14 == 0 and runner14.calls == [] and hooks14.detect_calls == 0
              and hooks14.minimize_calls == 0 and hooks14.restore_calls == 0
              and sha256(out14) == out14_before
              and list_files_under(root14 / "docs" / "verify") == files14_before,
              (rc14, out14_txt.strip()[:180]))
        check("dry-run --only: prints both planned records with M0 schema",
              "[dry-run]" in out14_txt and "verify-panels.py" in out14_txt
              and "verify-notify.py" in out14_txt and '"suite": "M0"' in out14_txt
              and '"exit_code": 0' in out14_txt and "NOT written" in out14_txt)
        root14b = make_fixture(tmp, "run_dry_all")
        out14b = write_out_copy(tmp, "out_dry_all/gate-runs.json")
        out14b_before = sha256(out14b)
        runner14b = FakeRunner()
        hooks14b = Hooks()
        rc14b, out14b_txt = call_main(
            ["--root", str(root14b), "--out", str(out14b), "--dry-run"],
            runner=runner14b, hooks=hooks14b,
        )
        check("dry-run without --only: plans all 7 candidates, no runner/hooks/write",
              rc14b == 0 and runner14b.calls == [] and hooks14b.detect_calls == 0
              and hooks14b.minimize_calls == 0 and sha256(out14b) == out14b_before
              and "planned 7 record(s)" in out14b_txt, (rc14b, out14b_txt.strip()[-200:]))
        rc14c, out14c_txt = call_main(
            ["--root", str(root14b), "--out", str(out14b), "--dry-run", "--only", "m0_gate.py"],
            runner=FakeRunner(), hooks=Hooks(),
        )
        check("dry-run still enforces the m0_gate recursion guard",
              rc14c == 2 and "m0_gate" in out14c_txt.lower() and sha256(out14b) == out14b_before)

        # =================================================================================
        # 15. CLI validation: bad timeout, --out absolute works, real repo untouched
        # =================================================================================
        root15 = make_fixture(tmp, "run_cli")
        out15 = write_out_copy(tmp, "out_cli/custom.json")
        runner15 = FakeRunner()
        rc15, _ = call_main(
            ["--root", str(root15), "--out", str(out15), "--only", "verify-panels.py", "--timeout-s", "0"],
            runner=runner15, hooks=Hooks(),
        )
        check("--timeout-s 0 refused (rc 2) with no runner calls", rc15 == 2 and runner15.calls == [])
        rc15b, res15b, _ = call_run(root15, only="tools/verify-extra.py", out=out15,
                                    runner=FakeRunner(default_rc=0), hooks=Hooks(running=[]))
        new15 = json.loads(out15.read_text(encoding="utf-8"))
        check("custom --out absolute path: record written there and old records preserved",
              rc15b == 0 and new15["runs"]["tools/verify-extra.py"]["exit_code"] == 0
              and all(new15["runs"].get(k) == v for k, v in old_runs.items()),
              new15["runs"].get("tools/verify-extra.py"))
        cov_script_ref = run_coverage_gate(
            tmp, "cov_extra", out15, "tools/verify-extra.py", "docs/verify/m0/verify-extra.log",
        ) if (root15 / "docs/verify/m0/verify-extra.log").is_file() else (1, "log missing")
        check("check-prd-coverage-style fixture works for unregistered fallback log",
              cov_script_ref[0] == 0, cov_script_ref[1][:120])

        # =================================================================================
        # 16. Real repository files untouched by the whole test run
        # =================================================================================
        check("real docs/verify/gate-runs.json unchanged after all tests", sha256(real_gate) == real_sha)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _n, ok, _d in RESULTS if ok)
    failed = len(RESULTS) - passed
    print("-" * 72)
    print(f"SUMMARY {passed}/{len(RESULTS)} checks passed" + (f", {failed} FAILED" if failed else ""))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
