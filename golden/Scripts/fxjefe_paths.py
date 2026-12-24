# -*- coding: utf-8 -*-
"""Project-relative paths for the golden pipeline. Hist and live CSVs stay unique."""

from __future__ import annotations

import json
import os
from pathlib import Path

FEATURES_29 = [
    "price", "atr", "ema_diff", "rsi", "garch_vol", "macd_diff",
    "vwap", "price_vwap_diff", "bb_position", "roc", "stochastic",
    "cci", "williams", "momentum", "realized_vol", "chaikin_vol",
    "adx", "rvi", "obv", "volume_delta", "ad_line", "vol_osc",
    "supertrend", "hma", "ichimoku_tenkan", "sar", "dpo", "spread",
    "sentiment",
]

OHLCV = ["open", "high", "low", "close", "volume"]
RAW_COLUMNS = ["time", "symbol"] + OHLCV
FEATURE_HEADERS = RAW_COLUMNS + FEATURES_29
LABELED_HEADERS = FEATURE_HEADERS + ["signal", "label"]
FUTURE_HEADERS = RAW_COLUMNS + ["future_return", "future_signal"]
PREDICTION_HEADERS = [
    "time", "symbol", "timeframe", "price", "atr", "signal", "confidence",
    "probability", "n_models", "gate_passed", "min_conf_gate", "stop_loss",
]
SIGNAL_HEADERS = PREDICTION_HEADERS + ["gated_signal", "gate"]
RISK_HEADERS = SIGNAL_HEADERS
MT5_SIGNAL_HEADERS = [
    "time", "symbol", "timeframe", "signal", "gated_signal", "confidence",
    "probability", "price", "atr", "stop_loss", "n_models", "gate", "gate_passed",
]
GATE = 0.77
LIVE_BARS = 300
HIST_BARS = 5000
CSV_ENCODING = "utf-8"
CSV_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def project_root() -> Path:
    here = Path(__file__).resolve().parent
    if here.name.lower() == "scripts":
        return here.parent
    return here


def load_config():
    root = project_root()
    cfg_path = root / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Could not find config file at {cfg_path}")
    with cfg_path.open(encoding="utf-8") as fh:
        cfg = json.load(fh)
    return root, cfg


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _usable_dir(configured: str | None, fallback: Path) -> Path:
    if configured:
        path = Path(str(configured))
        parent_ready = path.exists() or path.parent.exists()
        if parent_ready:
            try:
                return _ensure_dir(path)
            except OSError:
                pass
    return _ensure_dir(fallback)


def data_dir(cfg, root: Path) -> Path:
    return _usable_dir(cfg.get("data_output_path"), root / "Data")


def log_dir(cfg, root: Path) -> Path:
    return _usable_dir(cfg.get("log_path"), root / "Logs")


def mt5_terminal_id(cfg) -> str:
    account = cfg.get("_account") if isinstance(cfg.get("_account"), dict) else {}
    return str(account.get("mt5_terminal_id") or "").strip()


def mt5_terminal_exe(cfg) -> str:
    raw = str((cfg or {}).get("mt5_terminal_exe") or "").strip()
    if raw:
        return raw
    return r"C:\Program Files\EightCap MetaTrader 5\terminal64.exe"


def mt5_files_dir(cfg, root: Path) -> Path:
    configured = cfg.get("mt5_data_path")
    terminal_id = mt5_terminal_id(cfg)
    if terminal_id:
        live = Path(r"C:\Users\localonly\AppData\Roaming\MetaQuotes\Terminal") / terminal_id / "MQL5" / "Files"
        if live.exists() or live.parent.exists():
            return _ensure_dir(live)
    return _usable_dir(configured, root / "MQL5" / "Files")


def hist_dir(cfg, root: Path) -> Path:
    return _ensure_dir(data_dir(cfg, root) / "hist")


def live_dir(cfg, root: Path) -> Path:
    return _ensure_dir(data_dir(cfg, root) / "live")


def csv_paths(cfg, root: Path) -> dict:
    """Unique hist vs live CSV locations in project Data and MT5 Files."""
    overrides = cfg.get("csv_paths") if isinstance(cfg.get("csv_paths"), dict) else {}
    hist = hist_dir(cfg, root)
    live = live_dir(cfg, root)
    mt5 = mt5_files_dir(cfg, root)
    defaults = {
        "hist_raw": hist / "FXJEFE_Raw.csv",
        "live_raw": live / "FXJEFE_Raw.csv",
        "hist_features": hist / "FXJEFE_Features.csv",
        "live_features": live / "FXJEFE_Features.csv",
        "hist_features_fixed": hist / "FXJEFE_Features_fixed.csv",
        "hist_features_labeled": hist / "FXJEFE_Features_with_labels.csv",
        "hist_features_future": hist / "FXJEFE_Features_future.csv",
        "hist_features_signals": hist / "FXJEFE_Features_with_signals.csv",
        "live_predictions": live / "FXJEFE_Predictions.csv",
        "live_signals": live / "signals" / "FXJEFE_Signals.csv",
        "live_signal_mt5": live / "FXJEFE_Signal.csv",
        "live_risk": live / "FXJEFE_Risk.csv",
        "mt5_hist_raw": mt5 / "FXJEFE_Raw_hist.csv",
        "mt5_live_raw": mt5 / "FXJEFE_Raw_live.csv",
        "mt5_hist_features": mt5 / "FXJEFE_Features_hist.csv",
        "mt5_live_features": mt5 / "FXJEFE_Features.csv",
        "mt5_live_signal": mt5 / "FXJEFE_Signal.csv",
        "mt5_live_chart": mt5 / "FXJEFE_Chart.json",
    }
    out = {}
    for key, fallback in defaults.items():
        raw = overrides.get(key)
        if key.startswith("mt5_"):
            raw = None
        if raw:
            path = Path(str(raw))
            parent_ready = path.parent.exists() or path.parent.parent.exists()
            if parent_ready:
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    out[key] = path
                    continue
                except OSError:
                    pass
        fallback.parent.mkdir(parents=True, exist_ok=True)
        out[key] = fallback
    return out


def csv_encoding(cfg) -> str:
    raw = str((cfg or {}).get("csv_encoding") or CSV_ENCODING).strip() or CSV_ENCODING
    return raw


def csv_time_format(cfg) -> str:
    raw = str((cfg or {}).get("csv_time_format") or CSV_TIME_FORMAT).strip() or CSV_TIME_FORMAT
    return raw


def server_url(cfg) -> str:
    return (
        os.environ.get("FXJEFE_GOLDEN_URL")
        or str(cfg.get("ai_server_url") or "http://127.0.0.1:8080")
    ).rstrip("/")


def chart_symbol(cfg) -> str:
    raw = str((cfg or {}).get("chart_symbol") or "").strip().upper()
    if raw:
        return raw
    symbols = (cfg or {}).get("symbols") or []
    if "XAUUSD" in [str(s).upper() for s in symbols]:
        return "XAUUSD"
    if symbols:
        return str(symbols[0]).upper()
    return "XAUUSD"


def gate_value(cfg) -> float:
    raw = cfg.get("min_confidence_threshold", cfg.get("confidence_threshold", GATE))
    try:
        return max(float(raw), GATE)
    except (TypeError, ValueError):
        return GATE
