# -*- coding: utf-8 -*-
"""Standardize feature CSV headers to the 29-field live contract."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import FEATURES_29, OHLCV, data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("standardize_columns")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    labeled = data / "FXJEFE_Features_with_labels.csv"
    src = labeled if labeled.is_file() else data / "FXJEFE_Features.csv"
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = pd.read_csv(src)
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    for col in OHLCV + FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
    out = data / "FXJEFE_Features_with_signals.csv"
    if out.is_file():
        backup = data / "FXJEFE_Features_with_signals_backup.csv"
        out.replace(backup)
        log.info("Backup -> %s", backup)
    frame.to_csv(out, index=False)
    log.info("Standardized columns written -> %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
