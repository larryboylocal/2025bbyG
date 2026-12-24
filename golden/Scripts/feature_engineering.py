# -*- coding: utf-8 -*-
"""Ensure hist and live feature CSVs keep the 29-field contract."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

from csv_io import read_csv, write_features
from fxjefe_paths import FEATURES_29, csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("feature_engineering")


def _engineer(path: Path, cfg) -> int:
    if not path.is_file():
        log.error("Missing %s", path)
        return 1
    frame = read_csv(path, cfg)
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
        frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0)
    write_features(frame, path, cfg)
    log.info("Feature engineering complete -> %s cols=%s", path, len(FEATURES_29) + 7)
    return 0


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    hist_rc = _engineer(paths["hist_features"], cfg)
    live_rc = _engineer(paths["live_features"], cfg)
    if live_rc == 0:
        write_features(read_csv(paths["live_features"], cfg), paths["mt5_live_features"], cfg)
    if hist_rc == 0:
        write_features(read_csv(paths["hist_features"], cfg), paths["mt5_hist_features"], cfg)
    return 0 if hist_rc == 0 and live_rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
