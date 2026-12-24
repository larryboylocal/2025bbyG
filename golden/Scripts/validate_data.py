# -*- coding: utf-8 -*-
"""Validate feature and prediction CSVs before signal processing."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import FEATURES_29, data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("validate_data")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    features = data / "FXJEFE_Features.csv"
    if not features.is_file():
        log.error("Missing %s", features)
        return 1
    frame = pd.read_csv(features)
    if frame.empty:
        log.error("%s is empty", features)
        return 1
    missing = [col for col in ("price", "atr", "rsi") if col not in frame.columns]
    if missing:
        log.error("Missing required columns: %s", missing)
        return 1
    live_missing = [col for col in FEATURES_29 if col not in frame.columns]
    if live_missing:
        log.warning("Live fields filled later if absent: %s", live_missing)
    preds = data / "FXJEFE_Predictions.csv"
    if preds.is_file():
        pred_frame = pd.read_csv(preds)
        log.info("Predictions rows=%s", len(pred_frame))
    log.info("Validated %s rows=%s", features, len(frame))
    return 0


if __name__ == "__main__":
    sys.exit(main())
