# -*- coding: utf-8 -*-
"""Compute 20-bar future return targets for training CSVs."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
log = logging.getLogger("calculate_future_return")
HORIZON = 20


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    raw = data / "FXJEFE_Raw.csv"
    features = data / "FXJEFE_Features.csv"
    src = raw if raw.is_file() else features
    if not src.is_file():
        log.error("Neither FXJEFE_Raw.csv nor FXJEFE_Features.csv is present")
        return 1
    if src == features:
        log.info("FXJEFE_Raw.csv missing, using FXJEFE_Features.csv as fallback")
    log.info("Processing %s", src.name)
    frame = pd.read_csv(src)
    price = pd.to_numeric(frame.get("price", frame.get("close")), errors="coerce")
    future = price.shift(-HORIZON)
    frame["future_return"] = (future - price) / price.replace(0, pd.NA)
    frame["future_signal"] = "hold"
    frame.loc[frame["future_return"] > 0.0005, "future_signal"] = "buy"
    frame.loc[frame["future_return"] < -0.0005, "future_signal"] = "sell"
    out = data / "FXJEFE_Features_future.csv"
    frame.to_csv(out, index=False)
    counts = frame["future_signal"].value_counts().to_dict()
    log.info("Future targets calculated | Horizon: %s bars", HORIZON)
    log.info(
        "Signals: Buy %s, Sell %s, Hold %s",
        counts.get("buy", 0),
        counts.get("sell", 0),
        counts.get("hold", 0),
    )
    log.info("Future targets ready for training")
    return 0


if __name__ == "__main__":
    sys.exit(main())
