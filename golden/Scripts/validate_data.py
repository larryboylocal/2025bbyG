# -*- coding: utf-8 -*-
"""Validate unique hist and live CSVs before signal processing."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from csv_io import headers_of, read_csv
from fxjefe_paths import FEATURE_HEADERS, FEATURES_29, RAW_COLUMNS, csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("validate_data")


def _check(path: Path, label: str, expected: list[str] | None, cfg) -> int:
    if not path.is_file():
        log.error("Missing %s %s", label, path)
        return 1
    frame = read_csv(path, cfg)
    if frame.empty:
        log.error("%s is empty", path)
        return 1
    if expected is not None:
        got = headers_of(path, cfg)
        if got != expected:
            log.error("%s headers %s expected %s", path, got, expected)
            return 1
    missing = [col for col in ("price", "atr", "rsi") if col not in frame.columns]
    if missing and label.endswith("features"):
        log.error("%s missing required columns: %s", path, missing)
        return 1
    live_missing = [col for col in FEATURES_29 if col not in frame.columns]
    if live_missing and "features" in label:
        log.warning("%s fields filled later if absent: %s", label, live_missing)
    log.info("Validated %s %s rows=%s headers=%s", label, path, len(frame), len(frame.columns))
    return 0


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    checks = [
        _check(paths["hist_raw"], "hist_raw", RAW_COLUMNS, cfg),
        _check(paths["live_raw"], "live_raw", RAW_COLUMNS, cfg),
        _check(paths["hist_features"], "hist_features", FEATURE_HEADERS, cfg),
        _check(paths["live_features"], "live_features", FEATURE_HEADERS, cfg),
    ]
    if paths["live_predictions"].is_file():
        pred_frame = read_csv(paths["live_predictions"], cfg)
        log.info("Live predictions rows=%s", len(pred_frame))
    if paths["hist_raw"].resolve() == paths["live_raw"].resolve():
        log.error("Hist and live raw CSVs share a path")
        return 1
    if paths["hist_features"].resolve() == paths["live_features"].resolve():
        log.error("Hist and live feature CSVs share a path")
        return 1
    return 0 if all(rc == 0 for rc in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
