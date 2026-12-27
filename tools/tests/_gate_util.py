"""Shared helper to record exit-0 gate runs for PRD §8.2 coverage checking."""

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE_RUNS = ROOT / "docs" / "verify" / "gate-runs.json"


def record_run(script_rel: str, exit_code: int, suite: str = "M0", log_rel: str = "") -> None:
    data = {"runs": {}}
    if GATE_RUNS.exists():
        try:
            loaded = json.loads(GATE_RUNS.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("runs"), dict):
                data = loaded
        except Exception:
            pass
    data["runs"][script_rel] = {
        "exit_code": int(exit_code),
        "suite": suite,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "log": log_rel,
    }
    GATE_RUNS.parent.mkdir(parents=True, exist_ok=True)
    tmp = GATE_RUNS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(GATE_RUNS)
