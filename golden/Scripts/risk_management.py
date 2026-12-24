# -*- coding: utf-8 -*-
"""Write a simple ATR stop file from gated signals. Gate stays 0.77."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import data_dir, gate_value, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("risk_management")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    gate = gate_value(cfg)
    signals = data / "signals" / "FXJEFE_Signals.csv"
    if not signals.is_file():
        log.warning("No gated signals at %s -- skipping", signals)
        return 0
    frame = pd.read_csv(signals)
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
    out = data / "FXJEFE_Risk.csv"
    frame.to_csv(out, index=False)
    log.info("Risk file written -> %s (gate=%.2f)", out, gate)
    return 0


if __name__ == "__main__":
    sys.exit(main())
