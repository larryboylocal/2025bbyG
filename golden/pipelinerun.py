# -*- coding: utf-8 -*-
"""Run the golden FXJEFE pipeline with this interpreter (sys.executable)."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "Scripts"
CONFIG = ROOT / "config.json"
LOG_DIR = ROOT / "Logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "pipelinerun.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("pipelinerun")

PIPELINE = [
    "mt5_data_sync.py",
    "build_advanced_features.py",
    "feature_engineering.py",
    "generate_labels.py",
    "calculate_future_return.py",
    "standardize_columns.py",
    "ensemble_predictions.py",
    "validate_data.py",
    "signal_processor.py",
    "parse_signal_to_mt5.py",
    "risk_management.py",
]


def _rename_chardet_shadow() -> None:
    for folder in (ROOT, SCRIPTS):
        shadow = folder / "chardet.py"
        if shadow.is_file():
            dest = folder / "chardet.py.OLD_SHADOW"
            shadow.replace(dest)
            log.warning("Renamed shadowing %s -> %s", shadow, dest)


def _server_url() -> str:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    return str(cfg.get("ai_server_url") or "http://127.0.0.1:8080").rstrip("/")


def _health() -> dict:
    url = _server_url() + "/health"
    with urllib.request.urlopen(url, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _script_log_path(name: str) -> Path:
    return LOG_DIR / f"pipeline_{Path(name).stem}.log"


def _run_script(name: str) -> None:
    path = SCRIPTS / name
    if not path.is_file():
        raise FileNotFoundError(path)
    last_err = None
    script_log = _script_log_path(name)
    for attempt in range(1, 4):
        proc = subprocess.run(
            [sys.executable, "-B", str(path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        output = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
        script_log.write_text(
            f"script={name}\nattempt={attempt}\nexit={proc.returncode}\n\n{output}\n",
            encoding="utf-8",
        )
        if proc.returncode == 0:
            log.info("Successfully executed %s (log %s):\n%s", name, script_log, output)
            return
        last_err = output or f"exit {proc.returncode}"
        log.error("Error executing %s: %s", name, last_err)
        if attempt < 3:
            log.warning("Retrying %s (attempt %s/3)", name, attempt)
            time.sleep(2)
    raise RuntimeError(f"Pipeline aborted due to repeated errors in {name}: {last_err}")


def main() -> int:
    if not CONFIG.is_file():
        log.error("Could not find config file at %s", CONFIG)
        return 1
    _rename_chardet_shadow()
    try:
        health = _health()
    except Exception as exc:
        log.error("AI server is not running: %s", exc)
        return 1
    log.info("AI server is running")
    if float(health.get("gate", 0)) != 0.77:
        log.error("Golden gate is %s, expected 0.77", health.get("gate"))
        return 1
    try:
        for name in PIPELINE:
            _run_script(name)
    except Exception as exc:
        log.error("%s", exc)
        return 1
    log.info("Pipeline completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
