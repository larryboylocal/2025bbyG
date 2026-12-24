# -*- coding: utf-8 -*-
"""ZMQ REQ/REP bridge: tcp://127.0.0.1:5555 -> golden HTTP /predict."""

from __future__ import annotations

import json
import logging
import sys
import urllib.request

import zmq

from fxjefe_paths import load_config, server_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
log = logging.getLogger("zmq_inference_server")
ZMQ_BIND = "tcp://127.0.0.1:5555"


def _post_predict(url: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    _root, cfg = load_config()
    predict_url = server_url(cfg) + "/predict"
    log.info("ZMQ Bridge -> Golden Server: %s", predict_url)
    ctx = zmq.Context.instance()
    sock = ctx.socket(zmq.REP)
    sock.bind(ZMQ_BIND)
    log.info("FXJEFE ZMQ Bridge listening on %s", ZMQ_BIND)
    log.info("Waiting for MT5 EA requests …")
    while True:
        raw = sock.recv()
        try:
            payload = json.loads(raw.decode("utf-8"))
            reply = _post_predict(predict_url, payload)
        except Exception as exc:
            reply = {"signal": "hold", "confidence": 0.0, "error": str(exc), "n_models": 0}
        sock.send_json(reply)


if __name__ == "__main__":
    sys.exit(main())
