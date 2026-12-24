# -*- coding: utf-8 -*-
"""Project-relative paths for the golden pipeline. Never hardcode Administrator."""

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
GATE = 0.77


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


def data_dir(cfg, root: Path) -> Path:
    configured = Path(str(cfg.get("data_output_path") or (root / "Data")))
    if configured.is_dir():
        return configured
    fallback = root / "Data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def log_dir(cfg, root: Path) -> Path:
    configured = Path(str(cfg.get("log_path") or (root / "Logs")))
    if configured.is_dir():
        return configured
    fallback = root / "Logs"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def server_url(cfg) -> str:
    return (
        os.environ.get("FXJEFE_GOLDEN_URL")
        or str(cfg.get("ai_server_url") or "http://127.0.0.1:8080")
    ).rstrip("/")


def gate_value(cfg) -> float:
    raw = cfg.get("min_confidence_threshold", cfg.get("confidence_threshold", GATE))
    try:
        return max(float(raw), GATE)
    except (TypeError, ValueError):
        return GATE
