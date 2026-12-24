# -*- coding: utf-8 -*-
"""Project-relative paths for the golden pipeline. Hist and live CSVs stay unique."""

from __future__ import annotations

import hashlib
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
DEFAULT_STRIP_SUFFIXES = (".i", ".r", ".p", ".a", ".raw", ".pro", ".m")
NO_BROKER_SUFFIX = {
    "XAUUSD", "XAGUSD", "BTCUSD", "ETHUSD", "XRPUSD",
}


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
    candidates = []
    raw = str((cfg or {}).get("mt5_terminal_exe") or "").strip()
    if raw:
        candidates.append(raw)
    candidates.extend([
        r"C:\Program Files\EightCap MetaTrader 5\terminal64.exe",
        r"C:\Program Files\Eightcap MetaTrader 5\terminal64.exe",
    ])
    seen = set()
    for path in candidates:
        key = path.lower()
        if key in seen:
            continue
        seen.add(key)
        if Path(path).is_file():
            return path
    return candidates[0] if candidates else r"C:\Program Files\EightCap MetaTrader 5\terminal64.exe"


def terminal_id_for_install(install_path: str) -> str:
    cleaned = str(install_path or "").strip().rstrip("\\/")
    if not cleaned:
        return ""
    return hashlib.md5(cleaned.upper().encode("utf-16le")).hexdigest().upper()


def _read_origin(folder: Path) -> str:
    origin = folder / "origin.txt"
    if not origin.is_file():
        return ""
    raw = origin.read_bytes()
    for encoding in ("utf-16", "utf-8-sig", "utf-8", "utf-16le"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        cleaned = text.replace("\x00", "").strip()
        if cleaned:
            return cleaned.splitlines()[0].strip()
    return ""


def _terminal_roots() -> list[Path]:
    roots: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "MetaQuotes" / "Terminal")
    roots.append(Path(r"C:\Users\localonly\AppData\Roaming\MetaQuotes\Terminal"))
    out: list[Path] = []
    seen = set()
    for root in roots:
        key = str(root).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(root)
    return out


def _broker_needles(cfg) -> list[str]:
    broker = str((cfg or {}).get("broker") or "eightcap").strip().lower()
    exe = mt5_terminal_exe(cfg)
    install = str(Path(exe).parent) if exe else ""
    needles = [broker, "eightcap", "eight cap"]
    if install:
        needles.append(install.lower())
        needles.append(Path(install).name.lower())
    return [n for n in needles if n]


def resolve_mt5_terminal_dir(cfg) -> Path | None:
    """Find the live MetaQuotes data folder for the configured broker."""
    needles = _broker_needles(cfg)
    hashed = terminal_id_for_install(str(Path(mt5_terminal_exe(cfg)).parent))
    configured_id = mt5_terminal_id(cfg)
    for root in _terminal_roots():
        if not root.is_dir():
            continue
        matches: list[Path] = []
        for child in root.iterdir():
            if not child.is_dir():
                continue
            origin = _read_origin(child).lower()
            if origin and any(needle in origin for needle in needles):
                matches.append(child)
        if matches:
            return matches[0]
        for terminal_id in (hashed, configured_id):
            if not terminal_id:
                continue
            candidate = root / terminal_id
            if candidate.is_dir():
                return candidate
    return None


def mt5_files_dir(cfg, root: Path) -> Path:
    resolved = resolve_mt5_terminal_dir(cfg)
    if resolved is not None:
        return _ensure_dir(resolved / "MQL5" / "Files")
    configured = cfg.get("mt5_data_path")
    terminal_id = mt5_terminal_id(cfg) or terminal_id_for_install(str(Path(mt5_terminal_exe(cfg)).parent))
    if terminal_id:
        for term_root in _terminal_roots():
            live = term_root / terminal_id / "MQL5" / "Files"
            if live.exists() or live.parent.exists() or term_root.exists():
                try:
                    return _ensure_dir(live)
                except OSError:
                    pass
    return _usable_dir(configured, root / "MQL5" / "Files")


def _strip_suffixes(cfg) -> list[str]:
    broker_key = str((cfg or {}).get("broker") or "").strip().lower()
    brokers = (cfg or {}).get("brokers") if isinstance((cfg or {}).get("brokers"), dict) else {}
    profile = brokers.get(broker_key) if isinstance(brokers.get(broker_key), dict) else {}
    raw = profile.get("strip_suffixes") or list(DEFAULT_STRIP_SUFFIXES)
    suffixes = [str(item).strip().lower() for item in raw if str(item).strip()]
    extra = str((cfg or {}).get("symbol_suffix") or "").strip().lower()
    if extra and extra not in suffixes:
        suffixes.append(extra)
    return sorted(set(suffixes), key=len, reverse=True)


def canonical_symbol(symbol, cfg=None) -> str:
    raw = str(symbol or "").strip().upper()
    if not raw:
        return ""
    for suffix in _strip_suffixes(cfg):
        token = suffix.upper()
        if raw.endswith(token) and len(raw) > len(token):
            return raw[: -len(token)]
    return raw


def mt5_symbol(symbol, cfg=None) -> str:
    base = canonical_symbol(symbol, cfg)
    if not base:
        return ""
    suffix = str((cfg or {}).get("symbol_suffix") or "").strip()
    if not suffix:
        return base
    if base in NO_BROKER_SUFFIX or base.startswith("XAU") or base.startswith("XAG"):
        return base
    return base + suffix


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
    raw = str((cfg or {}).get("chart_symbol") or "").strip()
    if raw:
        return canonical_symbol(raw, cfg)
    symbols = (cfg or {}).get("symbols") or []
    bases = [canonical_symbol(s, cfg) for s in symbols]
    if "XAUUSD" in bases:
        return "XAUUSD"
    if bases:
        return bases[0]
    return "XAUUSD"


def gate_value(cfg) -> float:
    raw = cfg.get("min_confidence_threshold", cfg.get("confidence_threshold", GATE))
    try:
        return max(float(raw), GATE)
    except (TypeError, ValueError):
        return GATE
