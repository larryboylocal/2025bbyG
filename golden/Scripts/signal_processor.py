# -*- coding: utf-8 -*-
"""Turn golden predictions into gated signals. Floor stays 0.77."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import data_dir, gate_value, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("signal_processor")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    gate = gate_value(cfg)
    preds = data / "FXJEFE_Predictions.csv"
    if not preds.is_file():
        log.warning("Predictions file not found: %s -- skipping", preds)
        return 0
    frame = pd.read_csv(preds)
    if frame.empty:
        log.warning("Predictions file is empty: %s -- skipping", preds)
        return 0
    conf = pd.to_numeric(frame.get("confidence"), errors="coerce").fillna(0.0)
    signal = frame.get("signal", "hold").astype(str).str.lower()
    gated = signal.where((conf >= gate) & signal.isin(["buy", "sell"]), "hold")
    frame["gated_signal"] = gated
    frame["gate"] = gate
    out_dir = data / "signals"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "FXJEFE_Signals.csv"
    frame.to_csv(out, index=False)
    log.info("Signal files written: 1 -> %s (gate=%.2f)", out_dir, gate)
    return 0


if __name__ == "__main__":
    sys.exit(main())
