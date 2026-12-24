# -*- coding: utf-8 -*-
"""Save unique hist and live raw CSVs to project Data and MT5 Files."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd

from csv_io import read_csv, write_features, write_raw
from fxjefe_paths import (
    HIST_BARS,
    LIVE_BARS,
    OHLCV,
    RAW_COLUMNS,
    canonical_symbol,
    chart_symbol,
    csv_paths,
    data_dir,
    load_config,
    log_dir,
    mt5_files_dir,
    mt5_symbol,
    mt5_terminal_exe,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("mt5_data_sync")


def _normalize_raw(frame: pd.DataFrame, symbol: str) -> pd.DataFrame:
    out = frame.copy()
    out.columns = [str(c).strip().lower() for c in out.columns]
    if "time" in out.columns:
        if pd.api.types.is_numeric_dtype(out["time"]):
            out["time"] = pd.to_datetime(out["time"], unit="s", errors="coerce")
        else:
            out["time"] = pd.to_datetime(out["time"], errors="coerce")
    if "symbol" in out.columns:
        out["symbol"] = out["symbol"].map(lambda value: canonical_symbol(value) or symbol)
    else:
        out["symbol"] = symbol
    if "price" not in out.columns and "close" in out.columns:
        out["price"] = out["close"]
    if "volume" not in out.columns and "tick_volume" in out.columns:
        out["volume"] = out["tick_volume"]
    for col in OHLCV:
        if col not in out.columns:
            out[col] = 0.0
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    keep = [c for c in RAW_COLUMNS if c in out.columns]
    out = out[keep]
    if "time" in out.columns:
        out = out.sort_values("time", kind="mergesort").reset_index(drop=True)
    return out


def _write_pair(frame: pd.DataFrame, project_path: Path, mt5_path: Path, cfg) -> None:
    write_raw(frame, project_path, cfg)
    write_raw(frame, mt5_path, cfg)
    log.info("Wrote %s rows -> %s", len(frame), project_path)
    log.info("Wrote %s rows -> %s", len(frame), mt5_path)


def _read_if_exists(path: Path, cfg) -> pd.DataFrame | None:
    if path.is_file():
        return read_csv(path, cfg)
    return None


def _migrate_legacy(cfg, root, paths) -> None:
    data = data_dir(cfg, root)
    legacy_features = data / "FXJEFE_Features.csv"
    legacy_raw = data / "FXJEFE_Raw.csv"
    symbol = chart_symbol(cfg)
    if not paths["hist_raw"].is_file():
        src = legacy_raw if legacy_raw.is_file() else legacy_features
        if src.is_file():
            frame = _normalize_raw(read_csv(src, cfg), symbol)
            _write_pair(frame, paths["hist_raw"], paths["mt5_hist_raw"], cfg)
            log.info("Migrated legacy %s -> hist raw", src)
    if not paths["live_raw"].is_file() and paths["hist_raw"].is_file():
        hist = read_csv(paths["hist_raw"], cfg)
        live = hist.tail(LIVE_BARS).copy()
        _write_pair(live, paths["live_raw"], paths["mt5_live_raw"], cfg)
        log.info("Seeded live raw from hist tail (%s rows)", len(live))


def _ingest_mt5_drop(paths, symbol: str, cfg) -> None:
    live_drop = _read_if_exists(paths["mt5_live_raw"], cfg)
    if live_drop is not None and not live_drop.empty:
        live = _normalize_raw(live_drop, symbol)
        write_raw(live, paths["live_raw"], cfg)
        log.info("Ingested MT5 live raw %s -> %s", paths["mt5_live_raw"], paths["live_raw"])
    hist_drop = _read_if_exists(paths["mt5_hist_raw"], cfg)
    if hist_drop is not None and not hist_drop.empty:
        hist = _normalize_raw(hist_drop, symbol)
        write_raw(hist, paths["hist_raw"], cfg)
        log.info("Ingested MT5 hist raw %s -> %s", paths["mt5_hist_raw"], paths["hist_raw"])
    live_feat = _read_if_exists(paths["mt5_live_features"], cfg)
    if live_feat is not None and not live_feat.empty:
        write_features(live_feat, paths["live_features"], cfg)
        log.info("Ingested MT5 live features %s -> %s", paths["mt5_live_features"], paths["live_features"])


def _copy_if_needed(src: Path, dest: Path, cfg) -> None:
    if src.is_file():
        write_raw(read_csv(src, cfg), dest, cfg)


def main() -> int:
    root, cfg = load_config()
    log_dir(cfg, root)
    paths = csv_paths(cfg, root)
    symbol = chart_symbol(cfg)
    broker_symbol = mt5_symbol(symbol, cfg)
    timeframe_name = str(cfg.get("timeframe") or "M15")
    log.info("Chart symbol=%s mt5_symbol=%s files=%s", symbol, broker_symbol, mt5_files_dir(cfg, root))

    _ingest_mt5_drop(paths, symbol, cfg)

    try:
        import MetaTrader5 as mt5
    except ImportError:
        _migrate_legacy(cfg, root, paths)
        if paths["hist_raw"].is_file() and paths["live_raw"].is_file():
            log.warning("MetaTrader5 not installed; keeping unique hist/live raw CSVs")
            _copy_if_needed(paths["hist_raw"], paths["mt5_hist_raw"], cfg)
            _copy_if_needed(paths["live_raw"], paths["mt5_live_raw"], cfg)
            return 0
        log.error("MetaTrader5 not installed and hist/live raw CSVs are missing")
        return 1

    exe = mt5_terminal_exe(cfg)
    if not exe or not Path(exe).is_file():
        _migrate_legacy(cfg, root, paths)
        if paths["hist_raw"].is_file() and paths["live_raw"].is_file():
            log.warning("Eightcap terminal missing at %s; keeping unique hist/live raw CSVs", exe)
            _copy_if_needed(paths["hist_raw"], paths["mt5_hist_raw"], cfg)
            _copy_if_needed(paths["live_raw"], paths["mt5_live_raw"], cfg)
            return 0
        log.error("Eightcap terminal missing at %s and hist/live raw CSVs are missing", exe)
        return 1
    started = mt5.initialize(path=exe)
    if not started:
        _migrate_legacy(cfg, root, paths)
        if paths["hist_raw"].is_file() and paths["live_raw"].is_file():
            log.warning("MT5 initialize failed (%s); keeping unique hist/live raw CSVs", mt5.last_error())
            _copy_if_needed(paths["hist_raw"], paths["mt5_hist_raw"], cfg)
            _copy_if_needed(paths["live_raw"], paths["mt5_live_raw"], cfg)
            return 0
        log.error("MT5 initialize failed: %s", mt5.last_error())
        return 1

    try:
        tf = getattr(mt5, f"TIMEFRAME_{timeframe_name}", mt5.TIMEFRAME_M15)
        hist_rates = None
        live_rates = None
        used_symbol = broker_symbol
        for candidate in (broker_symbol, symbol):
            if not candidate:
                continue
            mt5.symbol_select(candidate, True)
            hist_rates = mt5.copy_rates_from_pos(candidate, tf, 0, HIST_BARS)
            live_rates = mt5.copy_rates_from_pos(candidate, tf, 0, LIVE_BARS)
            if hist_rates is not None and len(hist_rates) > 0:
                used_symbol = candidate
                break
        log.info("MT5 bars requested as %s", used_symbol)
        if hist_rates is None or len(hist_rates) == 0:
            _migrate_legacy(cfg, root, paths)
            if paths["hist_raw"].is_file() and paths["live_raw"].is_file():
                log.warning("MT5 returned no hist bars for %s; keeping existing unique CSVs", symbol)
                _copy_if_needed(paths["hist_raw"], paths["mt5_hist_raw"], cfg)
                _copy_if_needed(paths["live_raw"], paths["mt5_live_raw"], cfg)
                return 0
            log.error("MT5 returned no hist bars for %s", symbol)
            return 1
        hist = _normalize_raw(pd.DataFrame(hist_rates), symbol)
        live = _normalize_raw(pd.DataFrame(live_rates if live_rates is not None else hist_rates), symbol)
        if live.empty:
            live = hist.tail(LIVE_BARS).copy()
        _write_pair(hist, paths["hist_raw"], paths["mt5_hist_raw"], cfg)
        _write_pair(live, paths["live_raw"], paths["mt5_live_raw"], cfg)
        log.info("Hist raw bars=%s live raw bars=%s", len(hist), len(live))
        return 0
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    sys.exit(main())
