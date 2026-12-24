# -*- coding: utf-8 -*-
"""Label the hist feature CSV only. Live bars stay unlabeled."""

from __future__ import annotations

import logging
import sys

import pandas as pd

from csv_io import read_csv, write_features, write_labeled
from fxjefe_paths import FEATURES_29, csv_paths, load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("generate_labels")


def main() -> int:
    root, cfg = load_config()
    paths = csv_paths(cfg, root)
    src = paths["hist_features"]
    if not src.is_file():
        log.error("Missing %s", src)
        return 1
    frame = read_csv(src, cfg)
    log.info("Read %s hist rows from %s", len(frame), src)
    for col in FEATURES_29:
        if col not in frame.columns:
            frame[col] = 0.0
    price = pd.to_numeric(frame.get("price", frame.get("close")), errors="coerce")
    frame["price"] = price
    write_features(frame, paths["hist_features_fixed"], cfg)
    log.info("Saved hist fixed CSV -> %s", paths["hist_features_fixed"])
    labeled = frame.iloc[:-1].copy()
    nxt = price.shift(-1).iloc[:-1]
    labeled["label"] = (nxt > price.iloc[:-1]).astype(int)
    labeled["signal"] = labeled["label"].map({1: "buy", 0: "sell"})
    write_labeled(labeled, paths["hist_features_labeled"], cfg)
    log.info("Saved hist labeled CSV -> %s (%s rows)", paths["hist_features_labeled"], len(labeled))
    return 0


if __name__ == "__main__":
    sys.exit(main())
