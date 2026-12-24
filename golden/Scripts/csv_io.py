# -*- coding: utf-8 -*-
"""Aligned CSV read/write: utf-8, lowercase headers, ISO time, no index."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fxjefe_paths import (
    FEATURE_HEADERS,
    FUTURE_HEADERS,
    LABELED_HEADERS,
    MT5_SIGNAL_HEADERS,
    PREDICTION_HEADERS,
    RAW_COLUMNS,
    RISK_HEADERS,
    SIGNAL_HEADERS,
    canonical_symbol,
    csv_encoding,
    csv_time_format,
)

TEXT_COLUMNS = {
    "time",
    "symbol",
    "timeframe",
    "signal",
    "gated_signal",
    "future_signal",
    "label",
}
INT_COLUMNS = {"n_models", "label"}
BOOL_COLUMNS = {"gate_passed"}


def read_csv(path: Path, cfg=None) -> pd.DataFrame:
    encoding = csv_encoding(cfg) if cfg is not None else "utf-8"
    frame = pd.read_csv(path, encoding=encoding)
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    if "time" in frame.columns:
        parsed = pd.to_datetime(frame["time"], errors="coerce")
        frame = (
            frame.assign(_fxjefe_ts=parsed)
            .sort_values("_fxjefe_ts", kind="mergesort")
            .drop(columns="_fxjefe_ts")
            .reset_index(drop=True)
        )
    return frame


def _blank_for(col: str):
    if col in TEXT_COLUMNS:
        return ""
    if col in BOOL_COLUMNS:
        return False
    if col in INT_COLUMNS:
        return 0
    return 0.0


def align_headers(frame: pd.DataFrame, headers: list[str], cfg=None) -> pd.DataFrame:
    out = frame.copy()
    out.columns = [str(c).strip().lower() for c in out.columns]
    for col in headers:
        if col not in out.columns:
            out[col] = _blank_for(col)
    aligned = out.loc[:, headers].copy()
    time_fmt = csv_time_format(cfg) if cfg is not None else "%Y-%m-%d %H:%M:%S"
    if "time" in aligned.columns:
        parsed = pd.to_datetime(aligned["time"], errors="coerce")
        aligned["time"] = parsed.dt.strftime(time_fmt).fillna("")
    if "symbol" in aligned.columns:
        aligned["symbol"] = aligned["symbol"].map(lambda value: canonical_symbol(value, cfg))
    if "timeframe" in aligned.columns:
        aligned["timeframe"] = aligned["timeframe"].astype(str).str.strip().str.upper().replace({"": "M15", "NAN": "M15"})
    for col in ("signal", "gated_signal", "future_signal"):
        if col in aligned.columns:
            aligned[col] = aligned[col].astype(str).str.strip().str.lower().replace({"nan": "hold", "": "hold"})
    if "label" in aligned.columns:
        aligned["label"] = pd.to_numeric(aligned["label"], errors="coerce").fillna(0).astype(int)
    if "n_models" in aligned.columns:
        aligned["n_models"] = pd.to_numeric(aligned["n_models"], errors="coerce").fillna(0).astype(int)
    if "gate_passed" in aligned.columns:
        aligned["gate_passed"] = aligned["gate_passed"].astype(str).str.lower().isin(["1", "true", "yes"])
    for col in headers:
        if col in TEXT_COLUMNS or col in INT_COLUMNS or col in BOOL_COLUMNS:
            continue
        aligned[col] = pd.to_numeric(aligned[col], errors="coerce").fillna(0.0)
    return aligned


def write_csv(frame: pd.DataFrame, path: Path, headers: list[str], cfg=None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    aligned = align_headers(frame, headers, cfg)
    if "time" in aligned.columns:
        aligned = aligned.sort_values("time", kind="mergesort").reset_index(drop=True)
    encoding = csv_encoding(cfg) if cfg is not None else "utf-8"
    aligned.to_csv(path, index=False, encoding=encoding, lineterminator="\n")
    return path


def write_raw(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, RAW_COLUMNS, cfg)


def write_features(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, FEATURE_HEADERS, cfg)


def write_labeled(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, LABELED_HEADERS, cfg)


def write_future(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, FUTURE_HEADERS, cfg)


def write_predictions(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, PREDICTION_HEADERS, cfg)


def write_signals(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, SIGNAL_HEADERS, cfg)


def write_risk(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, RISK_HEADERS, cfg)


def write_mt5_signal(frame: pd.DataFrame, path: Path, cfg=None) -> Path:
    return write_csv(frame, path, MT5_SIGNAL_HEADERS, cfg)


def headers_of(path: Path, cfg=None) -> list[str]:
    return list(read_csv(path, cfg).columns)
