# -*- coding: utf-8 -*-
"""Build hist and live feature CSVs from the unique raw files."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from csv_io import read_csv, write_features
from fxjefe_paths import FEATURES_29, csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("build_advanced_features")


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period, min_periods=1).mean()
    loss = (-delta.clip(upper=0)).rolling(period, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50.0)


def _build(src: Path, dest: Path, cfg) -> int:
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = read_csv(src, cfg)
    close = pd.to_numeric(frame.get("close", frame.get("price")), errors="coerce")
    high = pd.to_numeric(frame.get("high", close), errors="coerce")
    low = pd.to_numeric(frame.get("low", close), errors="coerce")
    volume = pd.to_numeric(frame.get("volume", 0), errors="coerce").fillna(0)
    frame["price"] = pd.to_numeric(frame.get("price", close), errors="coerce").fillna(close)
    tr = pd.concat([(high - low), (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    frame["atr"] = tr.rolling(14, min_periods=1).mean()
    frame["ema_diff"] = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    frame["rsi"] = _rsi(close)
    macd = frame["ema_diff"]
    frame["macd_diff"] = macd - macd.ewm(span=9, adjust=False).mean()
    typical = (high + low + close) / 3.0
    frame["vwap"] = ((typical * volume).cumsum() / volume.replace(0, np.nan).cumsum()).fillna(close)
    frame["price_vwap_diff"] = frame["price"] - frame["vwap"]
    frame["momentum"] = close.diff().fillna(0)
    frame["volume_delta"] = volume.diff().fillna(0)
    frame["garch_vol"] = close.pct_change().rolling(20, min_periods=1).std().fillna(0.001)
    frame["roc"] = close.pct_change().fillna(0) * 100.0
    low_n = low.rolling(14, min_periods=1).min()
    high_n = high.rolling(14, min_periods=1).max()
    frame["stochastic"] = ((close - low_n) / (high_n - low_n).replace(0, np.nan) * 100.0).fillna(50.0)
    frame["williams"] = ((high_n - close) / (high_n - low_n).replace(0, np.nan) * -100.0).fillna(-50.0)
    tp = typical
    sma = tp.rolling(20, min_periods=1).mean()
    mad = (tp - sma).abs().rolling(20, min_periods=1).mean()
    frame["cci"] = ((tp - sma) / (0.015 * mad.replace(0, np.nan))).fillna(0.0)
    frame["bb_position"] = ((close - close.rolling(20, min_periods=1).mean()) /
                            close.rolling(20, min_periods=1).std().replace(0, np.nan)).fillna(0.0)
    frame["realized_vol"] = close.pct_change().rolling(20, min_periods=1).std().fillna(0.0)
    frame["chaikin_vol"] = (high - low).pct_change().rolling(10, min_periods=1).mean().fillna(0.0)
    frame["adx"] = frame["atr"]
    frame["rvi"] = (close - close.shift(1)).fillna(0)
    frame["obv"] = (np.sign(close.diff().fillna(0)) * volume).cumsum()
    frame["ad_line"] = (((close - low) - (high - close)) / (high - low).replace(0, np.nan) * volume).fillna(0).cumsum()
    frame["vol_osc"] = volume.rolling(5, min_periods=1).mean() - volume.rolling(10, min_periods=1).mean()
    frame["supertrend"] = close - frame["atr"]
    frame["hma"] = close.rolling(9, min_periods=1).mean()
    frame["ichimoku_tenkan"] = (high.rolling(9, min_periods=1).max() + low.rolling(9, min_periods=1).min()) / 2.0
    frame["sar"] = low.rolling(5, min_periods=1).min()
    frame["dpo"] = close - close.rolling(20, min_periods=1).mean().shift(11)
    if "spread" not in frame.columns:
        frame["spread"] = 0.0
    if "sentiment" not in frame.columns:
        frame["sentiment"] = 0.0
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
        frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0)
    write_features(frame, dest, cfg)
    log.info("Advanced features ready -> %s (%s rows)", dest, len(frame))
    return 0


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    hist_rc = _build(paths["hist_raw"], paths["hist_features"], cfg)
    live_rc = _build(paths["live_raw"], paths["live_features"], cfg)
    if hist_rc == 0:
        write_features(read_csv(paths["hist_features"], cfg), paths["mt5_hist_features"], cfg)
        log.info("Copied hist features -> %s", paths["mt5_hist_features"])
    if live_rc == 0:
        write_features(read_csv(paths["live_features"], cfg), paths["mt5_live_features"], cfg)
        log.info("Copied live features -> %s", paths["mt5_live_features"])
    return 0 if hist_rc == 0 and live_rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
