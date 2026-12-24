# -*- coding: utf-8 -*-
"""Write FXJEFE_Features_fixed.csv and FXJEFE_Features_with_labels.csv."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from fxjefe_paths import FEATURES_29, data_dir, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("generate_labels")


def main() -> int:
    root, cfg = load_config()
    data = data_dir(cfg, root)
    src = data / "FXJEFE_Features.csv"
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = pd.read_csv(src)
    log.info("Read %s rows from %s", len(frame), src)
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
    price = pd.to_numeric(frame.get("price", frame.get("close")), errors="coerce")
    frame["price"] = price
    fixed = data / "FXJEFE_Features_fixed.csv"
    frame.to_csv(fixed, index=False)
    log.info("Saved fixed CSV -> %s", fixed)
    labeled = frame.iloc[:-1].copy()
    nxt = price.shift(-1).iloc[:-1]
    labeled["label"] = (nxt > price.iloc[:-1]).astype(int)
    labeled["signal"] = labeled["label"].map({1: "buy", 0: "sell"})
    out = data / "FXJEFE_Features_with_labels.csv"
    labeled.to_csv(out, index=False)
    log.info("Saved labeled CSV -> %s (%s rows)", out, len(labeled))
    return 0


if __name__ == "__main__":
    sys.exit(main())
