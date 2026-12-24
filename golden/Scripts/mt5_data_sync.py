# -*- coding: utf-8 -*-
"""Sync MT5 bars into Data/FXJEFE_Features.csv when the terminal is available."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

from fxjefe_paths import FEATURES_29, OHLCV, data_dir, load_config, log_dir

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("mt5_data_sync")


def _features_path(data: Path) -> Path:
    return data / "FXJEFE_Features.csv"


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    log_dir(cfg, root)
    out = _features_path(data)
    symbol = (cfg.get("symbols") or ["XAUUSD"])[0]
    timeframe_name = str(cfg.get("timeframe") or "M15")

    try:
        import MetaTrader5 as mt5
    except ImportError:
        if out.is_file():
            log.warning("MetaTrader5 not installed; keeping existing %s", out)
            return 0
        log.error("MetaTrader5 not installed and %s is missing", out)
        return 1

    if not mt5.initialize():
        if out.is_file():
            log.warning("MT5 initialize failed (%s); keeping existing %s", mt5.last_error(), out)
            return 0
        log.error("MT5 initialize failed: %s", mt5.last_error())
        return 1

    try:
        tf = getattr(mt5, f"TIMEFRAME_{timeframe_name}", mt5.TIMEFRAME_M15)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, 1000)
        if rates is None or len(rates) == 0:
            if out.is_file():
                log.warning("MT5 returned no bars for %s; keeping existing %s", symbol, out)
                return 0
            log.error("MT5 returned no bars for %s", symbol)
            return 1
        frame = pd.DataFrame(rates)
        frame["time"] = pd.to_datetime(frame["time"], unit="s")
        frame["symbol"] = symbol
        frame["price"] = frame["close"]
        for col in FEATURES_29:
            if col not in frame.columns:
                frame[col] = 0.0
        keep = ["time", "symbol"] + OHLCV + FEATURES_29
        frame[keep].to_csv(out, index=False)
        log.info("Wrote %s rows -> %s", len(frame), out)
        return 0
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    sys.exit(main())
