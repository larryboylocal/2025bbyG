# -*- coding: utf-8 -*-
"""Parse live gated signals into the MT5 Files CSV the EA reads."""

from __future__ import annotations

import json
import logging
import sys

from csv_io import read_csv, write_mt5_signal
from fxjefe_paths import csv_paths, gate_value, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("parse_signal_to_mt5")


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    gate = gate_value(cfg)
    src = paths["live_signals"]
    if not src.is_file():
        log.warning("Live signals file not found: %s -- skipping", src)
        return 0
    frame = read_csv(src, cfg)
    if frame.empty:
        log.warning("Live signals file is empty: %s -- skipping", src)
        return 0
    if "gated_signal" not in frame.columns:
        frame["gated_signal"] = frame.get("signal", "hold")
    if "gate" not in frame.columns:
        frame["gate"] = gate
    write_mt5_signal(frame, paths["live_signal_mt5"], cfg)
    write_mt5_signal(frame, paths["mt5_live_signal"], cfg)
    last = frame.iloc[-1].to_dict()
    chart = {
        "symbol": last.get("symbol"),
        "timeframe": last.get("timeframe", "M15"),
        "signal": last.get("gated_signal", last.get("signal")),
        "confidence": last.get("confidence"),
        "gate": gate,
        "price": last.get("price"),
        "atr": last.get("atr"),
        "stop_loss": last.get("stop_loss"),
        "n_models": last.get("n_models"),
        "mt5_signal": str(paths["mt5_live_signal"]),
        "live_signal": str(paths["live_signal_mt5"]),
    }
    paths["mt5_live_chart"].write_text(json.dumps(chart, indent=2), encoding="utf-8")
    log.info("Parsed %s live signals -> %s", len(frame), paths["mt5_live_signal"])
    log.info("MT5 signal copy -> %s", paths["live_signal_mt5"])
    log.info("Chart snapshot -> %s", paths["mt5_live_chart"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
