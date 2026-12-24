# -*- coding: utf-8 -*-
"""POST each feature row to the golden server. Do not load local pkl files.

Local 29-field CSVs cannot feed 45-feat pickles. The golden server fills
placeholders and applies voting weights, so it is the single prediction source.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import urllib.error
import urllib.request

import pandas as pd

from fxjefe_paths import FEATURES_29, data_dir, load_config, server_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("ensemble_predictions")


def _get_json(url: str, timeout: float = 5.0):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_json(url: str, payload: dict, timeout: float = 15.0):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _row_payload(row: pd.Series) -> dict:
    payload = {
        "symbol": str(row.get("symbol", "XAUUSD")),
        "timeframe": str(row.get("timeframe", "M15")),
    }
    for name in FEATURES_29:
        try:
            payload[name] = float(row.get(name, 0.0) or 0.0)
        except (TypeError, ValueError):
            payload[name] = 0.0
    return payload


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    base = server_url(cfg)
    try:
        health = _get_json(base + "/health")
    except Exception as exc:
        log.error("Golden server health failed at %s: %s", base, exc)
        return 1
    log.info("Golden server OK: %s models", health.get("loaded_models"))

    labeled = data / "FXJEFE_Features_with_labels.csv"
    features = data / "FXJEFE_Features.csv"
    src = labeled if labeled.is_file() else features
    if not src.is_file():
        log.error("Missing %s and %s", labeled, features)
        return 1
    frame = pd.read_csv(src)
    limit_raw = os.environ.get("FXJEFE_PREDICT_LIMIT", "").strip()
    if limit_raw:
        frame = frame.head(int(limit_raw))
    log.info("Predicting %s of %s rows", len(frame), len(pd.read_csv(src)))

    rows = []
    for _, row in frame.iterrows():
        try:
            pred = _post_json(base + "/predict", _row_payload(row))
        except urllib.error.URLError as exc:
            log.error("Predict failed: %s", exc)
            return 1
        rows.append({
            "time": row.get("time", ""),
            "symbol": pred.get("symbol", row.get("symbol", "")),
            "timeframe": pred.get("timeframe", "M15"),
            "price": row.get("price", 0.0),
            "atr": row.get("atr", 0.0),
            "signal": pred.get("signal", "hold"),
            "confidence": pred.get("confidence", 0.0),
            "probability": pred.get("probability", 0.5),
            "n_models": pred.get("n_models", 0),
            "gate_passed": pred.get("gate_passed", False),
            "min_conf_gate": pred.get("min_conf_gate", 0.77),
            "stop_loss": pred.get("stop_loss", 0.0),
        })
    out = data / "FXJEFE_Predictions.csv"
    pd.DataFrame(rows).to_csv(out, index=False)
    dist = pd.Series([r["signal"] for r in rows]).value_counts().to_dict() if rows else {}
    log.info("Wrote %s predictions -> %s", len(rows), out)
    log.info("Signal distribution: %s", dist)
    return 0


if __name__ == "__main__":
    sys.exit(main())
