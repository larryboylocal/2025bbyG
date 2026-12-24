# -*- coding: utf-8 -*-
"""Standardize hist labeled columns. Live features stay on the live path."""

from __future__ import annotations

import logging
import sys

from csv_io import read_csv, write_features, write_labeled
from fxjefe_paths import FEATURES_29, OHLCV, csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("standardize_columns")


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    src = paths["hist_features_labeled"] if paths["hist_features_labeled"].is_file() else paths["hist_features"]
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = read_csv(src, cfg)
    for col in OHLCV + FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
    out = paths["hist_features_signals"]
    if out.is_file():
        backup = out.with_name("FXJEFE_Features_with_signals_backup.csv")
        out.replace(backup)
        log.info("Backup -> %s", backup)
    if "label" in frame.columns or "signal" in frame.columns:
        write_labeled(frame, out, cfg)
    else:
        write_features(frame, out, cfg)
    log.info("Standardized hist columns written -> %s", out)
    if paths["live_features"].is_file():
        live = read_csv(paths["live_features"], cfg)
        for col in OHLCV + FEATURES_29:
            if col not in live.columns:
                live[col] = 0.0
        write_features(live, paths["live_features"], cfg)
        write_features(live, paths["mt5_live_features"], cfg)
        log.info("Standardized live columns written -> %s", paths["live_features"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
