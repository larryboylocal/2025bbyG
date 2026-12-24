# -*- coding: utf-8 -*-
"""Ensure every live 29-field contract column is numeric and present."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import FEATURES_29, data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("feature_engineering")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    src = data / "FXJEFE_Features.csv"
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = pd.read_csv(src)
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
        frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0)
    if "sentiment" in frame.columns:
        frame["sentiment"] = frame["sentiment"].fillna(0.0)
    frame.to_csv(src, index=False)
    log.info("Feature engineering complete -> %s cols=%s", src, len(frame.columns))
    return 0


if __name__ == "__main__":
    sys.exit(main())
