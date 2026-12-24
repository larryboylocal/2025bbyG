# -*- coding: utf-8 -*-
"""Turn live golden predictions into gated signals. Floor stays 0.77."""

from __future__ import annotations

import json
import logging
import sys

import pandas as pd

from csv_io import read_csv, write_signals
from fxjefe_paths import csv_paths, gate_value, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("signal_processor")


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    gate = gate_value(cfg)
    preds = paths["live_predictions"]
    if not preds.is_file():
        log.warning("Live predictions file not found: %s -- skipping", preds)
        return 0
    frame = read_csv(preds, cfg)
    if frame.empty:
        log.warning("Live predictions file is empty: %s -- skipping", preds)
        return 0
    conf = pd.to_numeric(frame.get("confidence"), errors="coerce").fillna(0.0)
    signal = frame.get("signal", "hold").astype(str).str.lower()
    gated = signal.where((conf >= gate) & signal.isin(["buy", "sell"]), "hold")
    frame["gated_signal"] = gated
    frame["gate"] = gate
    out = paths["live_signals"]
    write_signals(frame, out, cfg)
    last = frame.iloc[-1].to_dict()
    chart = {
        "symbol": last.get("symbol"),
        "timeframe": last.get("timeframe", "M15"),
        "signal": last.get("gated_signal", last.get("signal")),
        "confidence": last.get("confidence"),
        "gate": gate,
        "price": last.get("price"),
        "atr": last.get("atr"),
        "n_models": last.get("n_models"),
        "hist_raw": str(paths["hist_raw"]),
        "live_raw": str(paths["live_raw"]),
        "live_features": str(paths["live_features"]),
    }
    paths["mt5_live_chart"].write_text(json.dumps(chart, indent=2), encoding="utf-8")
    log.info("Signal files written: 1 -> %s (gate=%.2f)", out, gate)
    log.info("Chart snapshot -> %s", paths["mt5_live_chart"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
