# -*- coding: utf-8 -*-
"""Fill the 29 live EA fields from OHLCV when a column is missing."""

from __future__ import annotations

import logging
import sys

import numpy as np
import pandas as pd

from fxjefe_paths import FEATURES_29, data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("build_advanced_features")


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period, min_periods=1).mean()
    loss = (-delta.clip(upper=0)).rolling(period, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50.0)


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    src = data / "FXJEFE_Features.csv"
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = pd.read_csv(src)
    close = pd.to_numeric(frame.get("close", frame.get("price")), errors="coerce")
    high = pd.to_numeric(frame.get("high", close), errors="coerce")
    low = pd.to_numeric(frame.get("low", close), errors="coerce")
    volume = pd.to_numeric(frame.get("volume", 0), errors="coerce").fillna(0)
    if "price" not in frame.columns:
        frame["price"] = close
    if "atr" not in frame.columns:
        tr = pd.concat([(high - low), (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
        frame["atr"] = tr.rolling(14, min_periods=1).mean()
    if "ema_diff" not in frame.columns:
        frame["ema_diff"] = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    if "rsi" not in frame.columns:
        frame["rsi"] = _rsi(close)
    if "macd_diff" not in frame.columns:
        frame["macd_diff"] = frame["ema_diff"]
    if "vwap" not in frame.columns:
        typical = (high + low + close) / 3.0
        frame["vwap"] = (typical * volume).cumsum() / volume.replace(0, np.nan).cumsum()
        frame["vwap"] = frame["vwap"].fillna(close)
    if "price_vwap_diff" not in frame.columns:
        frame["price_vwap_diff"] = frame["price"] - frame["vwap"]
    if "momentum" not in frame.columns:
        frame["momentum"] = close.diff().fillna(0)
    if "volume_delta" not in frame.columns:
        frame["volume_delta"] = volume.diff().fillna(0)
    if "garch_vol" not in frame.columns:
        frame["garch_vol"] = close.pct_change().rolling(20, min_periods=1).std().fillna(0.001)
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
        frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0)
    frame.to_csv(src, index=False)
    log.info("Advanced features ready -> %s (%s rows)", src, len(frame))
    return 0


if __name__ == "__main__":
    sys.exit(main())
