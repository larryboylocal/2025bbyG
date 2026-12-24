# -*- coding: utf-8 -*-
"""Write a simple ATR stop file from live gated signals. Gate stays 0.77."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from csv_io import read_csv, write_risk
from fxjefe_paths import csv_paths, gate_value, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("risk_management")


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    gate = gate_value(cfg)
    signals = paths["live_signals"]
    if not signals.is_file():
        log.warning("No live gated signals at %s -- skipping", signals)
        return 0
    frame = read_csv(signals, cfg)
    price = pd.to_numeric(frame.get("price"), errors="coerce").fillna(0.0)
    atr = pd.to_numeric(frame.get("atr"), errors="coerce").fillna(0.0)
    side = frame.get("gated_signal", frame.get("signal", "hold")).astype(str).str.lower()
    stop = []
    for px, width, sig in zip(price, atr, side):
        if sig == "buy":
            stop.append(px - 2.0 * width)
        elif sig == "sell":
            stop.append(px + 2.0 * width)
        else:
            stop.append(0.0)
    frame["stop_loss"] = stop
    frame["gate"] = gate
    write_risk(frame, paths["live_risk"], cfg)
    log.info("Live risk file written -> %s (gate=%.2f)", paths["live_risk"], gate)
    return 0


if __name__ == "__main__":
    sys.exit(main())
