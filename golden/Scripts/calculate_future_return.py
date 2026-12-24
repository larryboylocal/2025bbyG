# -*- coding: utf-8 -*-
"""Compute 20-bar future return targets from hist raw CSV."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from csv_io import read_csv, write_future
from fxjefe_paths import csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
log = logging.getLogger("calculate_future_return")
HORIZON = 20


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    src = paths["hist_raw"] if paths["hist_raw"].is_file() else paths["hist_features"]
    if not src.is_file():
        log.error("Hist raw CSV missing: %s", paths["hist_raw"])
        return 1
    log.info("Processing hist %s", src)
    frame = read_csv(src, cfg)
    price = pd.to_numeric(frame.get("price", frame.get("close")), errors="coerce")
    future = price.shift(-HORIZON)
    frame["future_return"] = (future - price) / price.replace(0, pd.NA)
    frame["future_signal"] = "hold"
    frame.loc[frame["future_return"] > 0.0005, "future_signal"] = "buy"
    frame.loc[frame["future_return"] < -0.0005, "future_signal"] = "sell"
    write_future(frame, paths["hist_features_future"], cfg)
    counts = frame["future_signal"].value_counts().to_dict()
    log.info("Future targets calculated | Horizon: %s bars", HORIZON)
    log.info(
        "Signals: Buy %s, Sell %s, Hold %s",
        counts.get("buy", 0),
        counts.get("sell", 0),
        counts.get("hold", 0),
    )
    log.info("Future targets ready for training -> %s", paths["hist_features_future"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
