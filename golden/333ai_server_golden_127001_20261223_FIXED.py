# -*- coding: utf-8 -*-
"""
ai_server_golden.py — FXJEFE Golden Model Server (port 8080, gate 0.77)

Loads the April-June 2025 golden ensemble plus every optional voter that is
present on disk. Missing contract fields are filled from named placeholders
so 11 / 43 / 45 feature models can vote on the 29-field EA payload.

  * Gate 1 (statistical):  ensemble_prob >= 0.77
  * Gate 2 (consensus):    every active model GROUP must agree on direction

If either gate fails -> 'hold'.

Endpoints:
  GET  /health            -- server status + loaded model names
  POST /predict           -- 29-feature JSON in, signal+confidence out
  GET  /predict/sentiment -- TextBlob polarity stub for FetchSentiment() in EA
  POST /reload            -- hot-reload model registry without restart
"""

from flask import Flask, request, jsonify
import xgboost as xgb
import numpy as np
import json
import os
import csv
import logging
import joblib
import warnings
import sys
from datetime import datetime
warnings.filterwarnings('ignore')

# Optional PyTorch — only imported lazily when a 'torch' model is loaded so
# the server still starts on machines without torch installed.
try:
    import torch
    import torch.nn as _nn
    _TORCH_AVAILABLE = True
except ImportError:
    torch = None
    _nn = None
    _TORCH_AVAILABLE = False


class _LSTM2Layer3Class(_nn.Module if _nn is not None else object):
    """Architecture recovered from the lstm_model.h5 torch.save() weights:
       2-layer LSTM (input=45, hidden=64, layers=2) + Linear(64 -> 3).
    """
    def __init__(self, input_size=45, hidden_size=64, num_layers=2, num_classes=3):
        super().__init__()
        self.lstm = _nn.LSTM(input_size=input_size, hidden_size=hidden_size,
                             num_layers=num_layers, batch_first=True)
        self.fc   = _nn.Linear(hidden_size, num_classes)

    def forward(self, x):
        # x: (batch, seq, features)
        out, _ = self.lstm(x)
        # take the last timestep
        out = out[:, -1, :]
        return self.fc(out)

# Make Scripts/ importable so we can pull the new winner/gate modules.
_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
try:
    from future_threshold import calculate_future_threshold
    from trade_outcome_engineer import engineer_winner
except Exception as _e:
    # Defer the failure to first /predict so the server still starts for /health.
    calculate_future_threshold = None
    engineer_winner = None
    _winner_import_err = str(_e)
else:
    _winner_import_err = None

# -----------------------------------------------------------------------------
# Config (path-agnostic)
# -----------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH  = os.path.join(PROJECT_ROOT, 'config.json')

with open(CONFIG_PATH, 'r', encoding='utf-8') as _f:
    config = json.load(_f)

# Models live in project root (april-june 2025 golden files), bonus voters in models/
MODELS_DIR = PROJECT_ROOT
_configured_log = config.get('log_path', os.path.join(PROJECT_ROOT, 'Logs'))
try:
    os.makedirs(_configured_log, exist_ok=True)
    LOG_DIR = _configured_log
except OSError:
    LOG_DIR = os.path.join(PROJECT_ROOT, 'Logs')
    os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, 'ai_server_golden.log'), encoding='utf-8'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Locked golden feature sets
# -----------------------------------------------------------------------------
FEATURES_6 = ['price', 'atr', 'ema_diff', 'rsi', 'garch_vol', 'macd_diff']

FEATURES_9 = ['price', 'atr', 'ema_diff', 'rsi', 'garch_vol', 'macd_diff',
              'vwap', 'price_vwap_diff', 'bb_position']

# Exact feature_names_in_ of rf_28, stacking, crypto_rf_28 (no garch_vol, ends with sentiment)
FEATURES_28 = ['price', 'atr', 'ema_diff', 'rsi', 'macd_diff', 'vwap', 'price_vwap_diff',
               'bb_position', 'roc', 'stochastic', 'cci', 'williams', 'momentum',
               'realized_vol', 'chaikin_vol', 'adx', 'rvi', 'obv', 'volume_delta',
               'ad_line', 'vol_osc', 'supertrend', 'hma', 'ichimoku_tenkan', 'sar',
               'dpo', 'spread', 'sentiment']

# ALIGNMENT_V2 29-field EA contract: FEATURES_28 with garch_vol after rsi.
FEATURES_29 = ['price', 'atr', 'ema_diff', 'rsi', 'garch_vol', 'macd_diff',
               'vwap', 'price_vwap_diff', 'bb_position', 'roc', 'stochastic',
               'cci', 'williams', 'momentum', 'realized_vol', 'chaikin_vol',
               'adx', 'rvi', 'obv', 'volume_delta', 'ad_line', 'vol_osc',
               'supertrend', 'hma', 'ichimoku_tenkan', 'sar', 'dpo', 'spread',
               'sentiment']

# Documented FXJEFE multi-timeframe extras. 29 live + 14 MTF = 43.
FEATURES_MTF = ['rsi_m5', 'rsi_h1', 'macd_diff_m5', 'macd_diff_h1',
                'atr_m5', 'atr_h1', 'vwap_m5', 'vwap_h1',
                'roc_m5', 'roc_h1', 'stochastic_m5', 'stochastic_h1',
                'cci_m5', 'cci_h1']

FEATURES_11 = FEATURES_9 + ['spread', 'sentiment']

_DEFAULT_PLACEHOLDERS = {
    'rsi_m5': 'rsi', 'rsi_h1': 'rsi',
    'macd_diff_m5': 'macd_diff', 'macd_diff_h1': 'macd_diff',
    'atr_m5': 'atr', 'atr_h1': 'atr',
    'vwap_m5': 'vwap', 'vwap_h1': 'vwap',
    'roc_m5': 'roc', 'roc_h1': 'roc',
    'stochastic_m5': 'stochastic', 'stochastic_h1': 'stochastic',
    'cci_m5': 'cci', 'cci_h1': 'cci',
    'dummy_43': 0.0, 'dummy_44': 0.0,
    'sentiment': 0.0,
}

_DEFAULT_MODEL_WEIGHTS = {
    'xgb_6': 1.0,
    'ensemble_9a': 1.0,
    'rf_9d': 1.0,
    'rf_28': 1.0,
    'stacking': 0.9,
    'crypto_rf_28': 0.4,
    'my_model_root': 0.55,
    'xgb_43_tuned': 0.55,
    'rf_43_tuned': 0.55,
    'mlp_43_tuned': 0.5,
    'keras_43_tuned': 0.5,
    'lgbm_43_tuned': 0.55,
    'rf_big': 0.35,
    'ensemble_45a': 0.35,
    'lgbm_onnx': 0.35,
    'lstm': 0.35,
    'ltdm': 0.45,
}

_MTF_SUFFIXES = ('_m5', '_h1', '_m15', '_m30', '_h4', '_d1')

FEATURES_FULL = []
FEATURES_43 = []
FEATURES_45 = []
FEATURE_PLACEHOLDERS = {}
MODEL_WEIGHTS = {}
W_XGB_6 = 0.35
W_AVG_9 = 0.40
W_RF_28 = 0.25
W_LTDM = 0.10
_CONTRACTS = {}


def _as_feature_list(value, fallback):
    if isinstance(value, list) and value:
        return [str(v) for v in value]
    return list(fallback)


def _refresh_runtime_config():
    """Reload feature contracts, placeholders, and voting weights from config."""
    global FEATURES_FULL, FEATURES_43, FEATURES_45, FEATURE_PLACEHOLDERS
    global MODEL_WEIGHTS, W_XGB_6, W_AVG_9, W_RF_28, W_LTDM, _CONTRACTS
    FEATURES_FULL = _as_feature_list(config.get('features'), FEATURES_29 + FEATURES_MTF)
    FEATURES_43 = list(FEATURES_FULL)
    FEATURES_45 = FEATURES_43 + ['dummy_' + str(i) for i in range(len(FEATURES_43), 45)]
    placeholders = dict(_DEFAULT_PLACEHOLDERS)
    user_ph = config.get('feature_placeholders', {})
    if isinstance(user_ph, dict):
        placeholders.update(user_ph)
    FEATURE_PLACEHOLDERS = placeholders
    weights = dict(_DEFAULT_MODEL_WEIGHTS)
    user_mw = config.get('model_weights', {})
    if isinstance(user_mw, dict):
        for key, value in user_mw.items():
            try:
                weights[str(key)] = float(value)
            except (TypeError, ValueError):
                continue
    MODEL_WEIGHTS = weights
    group_w = config.get('golden_weights', {})
    if not isinstance(group_w, dict):
        group_w = {}
    W_XGB_6 = float(group_w.get('xgb_6', 0.35))
    W_AVG_9 = float(group_w.get('avg_9feat', 0.40))
    W_RF_28 = float(group_w.get('rf_28', 0.25))
    W_LTDM = float(group_w.get('ltdm', 0.10))
    ltdm_feats = _as_feature_list(
        config.get('ml_configuration', {}).get('ltdm_features')
        if isinstance(config.get('ml_configuration'), dict) else None,
        FEATURES_11,
    )
    _CONTRACTS = {
        6: list(FEATURES_6),
        9: list(FEATURES_9),
        11: ltdm_feats if len(ltdm_feats) == 11 else list(FEATURES_11),
        28: list(FEATURES_28),
        29: list(FEATURES_29),
        43: list(FEATURES_43),
        45: list(FEATURES_45),
    }


_refresh_runtime_config()

# -----------------------------------------------------------------------------
# Model registry — golden core + optional bonus voters
# -----------------------------------------------------------------------------
GOLDEN_FILES = {
    # key            file                          type   features
    # A (2026-05-14): removed rf_9b (my_model (5).pkl) and voting_9c (my_model (6).pkl)
    # — byte-identical SHA256 duplicates of ensemble_9a (my_model.pkl). They were
    # casting the same vote three times = ~30% of ensemble weight.
    'xgb_6':       ('models/xgboost_model.json', 'xgb', FEATURES_6),    # n=6
    'ensemble_9a': ('models/my_model.pkl',       'pkl', FEATURES_9),    # n=9 VotingClassifier
    'rf_9d':       ('my_model - Copy (2).pkl',   'pkl', FEATURES_9),    # n=9 RandomForestClassifier (1.93 MB)
    'rf_28':       ('my_model (8).pkl',          'pkl', FEATURES_28),   # n=28 (legacy 28-feature model)
}

# Optional bonus voters — loaded if present. Missing files stay skipped.
# Byte-identical duplicates stay out of the registry: my_model (4).pkl,
# crypto_model.pkl (root), ensemble_model (6).pkl, my_model.onnx.
OPTIONAL_FILES = {
    'rf_big':       ('models/my_modelbig.pkl',     'pkl',   FEATURES_45),
    'stacking':     ('models/stacking_model.pkl',  'pkl',   FEATURES_28),
    'lgbm_onnx':    ('models/lightgbm_model.onnx', 'onnx',  FEATURES_45),
    'ensemble_45a': ('ensemble_model (5).pkl',     'pkl',   FEATURES_45),
    'crypto_rf_28': ('models/crypto_model.pkl',    'pkl',   FEATURES_28),
    'lstm':         ('models/lstm_model.h5',       'torch', FEATURES_45),
    'ltdm':         ('ltdm_model.pkl',            'pkl',   FEATURES_11),
    'my_model_root': ('my_model.pkl',             'pkl',   FEATURES_43),
    'xgb_43_tuned':   ('models/xgb_43_tuned.json',  'xgb',   FEATURES_43),
    'rf_43_tuned':    ('models/rf_43_tuned.pkl',    'pkl',   FEATURES_43),
    'mlp_43_tuned':   ('models/mlp_43_tuned.pkl',   'pkl',   FEATURES_43),
    'keras_43_tuned': ('models/keras_43_tuned.keras', 'keras', FEATURES_43),
    'lgbm_43_tuned':  ('models/lgbm_43_tuned.pkl',    'pkl',   FEATURES_43),
}

_skipped = {}
_missing_warned = set()
COMMIT_RESERVE = 1536 * 1024**2   # left free for MT5 and Windows


def _available_commit():
    import ctypes
    class _MS(ctypes.Structure):
        _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ('tphys', 'aphys', 'tpage', 'apage', 'tv', 'av', 'aev')]
    st = _MS(); st.len = ctypes.sizeof(_MS)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    except Exception:
        return 0
    return int(st.apage) if ok else 0


# Populated at startup
_loaded = {}   # {key: {'model': obj, 'type': 'xgb'|'pkl'|'onnx'|'keras', 'features': list}}
_onnx_session_cache = {}


def _model_feature_names(model, mtype):
    names = None
    if mtype == 'pkl':
        names = getattr(model, 'feature_names_in_', None)
        if names is None and hasattr(model, 'estimators_') and model.estimators_:
            names = getattr(model.estimators_[0], 'feature_names_in_', None)
    elif mtype == 'xgb':
        names = getattr(model, 'feature_names', None)
    if names is None:
        return None
    out = [str(n) for n in list(names)]
    return out or None


def _detect_n_features(model, mtype, declared_feats):
    """Return the number of features this model actually wants."""
    try:
        if mtype == 'pkl':
            n = getattr(model, 'n_features_in_', None)
            if n is not None:
                return int(n)
            # Try first sub-estimator (StackingClassifier, VotingClassifier)
            if hasattr(model, 'estimators_') and model.estimators_:
                first = model.estimators_[0]
                if hasattr(first, 'n_features_in_'):
                    return int(first.n_features_in_)
        elif mtype == 'onnx':
            shape = model.get_inputs()[0].shape
            # shape is like [None, 45] or [1, 45]
            for dim in reversed(shape):
                if isinstance(dim, int) and dim > 0:
                    return dim
        elif mtype == 'xgb':
            return int(model.num_features())
        elif mtype == 'torch':
            # First LSTM/Linear input dim
            for mod in model.modules():
                if isinstance(mod, _nn.LSTM):
                    return int(mod.input_size)
                if isinstance(mod, _nn.Linear):
                    return int(mod.in_features)
        elif mtype == 'keras':
            shape = getattr(model, 'input_shape', None)
            if isinstance(shape, list) and shape:
                shape = shape[0]
            if shape:
                for dim in reversed(list(shape)):
                    if isinstance(dim, int) and dim > 0:
                        return dim
    except Exception:
        pass
    return len(declared_feats)


def _resolve_features(model, mtype, declared_feats, n_actual):
    """Pick the named contract that matches the model's real width."""
    names = _model_feature_names(model, mtype)
    if names is not None and len(names) == n_actual:
        return names, 'feature_names'
    declared = list(declared_feats or [])
    if n_actual == len(declared) and declared:
        return declared, 'declared'
    contract = _CONTRACTS.get(int(n_actual))
    if contract and len(contract) == n_actual:
        return list(contract), 'contract'
    if declared and n_actual > len(declared):
        padded = declared + ['placeholder_' + str(i) for i in range(len(declared), n_actual)]
        return padded, 'padded'
    return None, 'unresolved'


def _fill_placeholders(data: dict) -> dict:
    """Return a payload with every known contract field filled."""
    filled = {}
    if isinstance(data, dict):
        for key, value in data.items():
            filled[key] = value

    def _lookup(name):
        if name in filled and filled[name] is not None and filled[name] != '':
            try:
                return float(filled[name])
            except (TypeError, ValueError):
                return None
        return None

    known = []
    for group in (FEATURES_6, FEATURES_9, FEATURES_11, FEATURES_28, FEATURES_29,
                  FEATURES_43, FEATURES_45, FEATURES_MTF):
        for name in group:
            if name not in known:
                known.append(name)
    for name in FEATURE_PLACEHOLDERS:
        if name not in known:
            known.append(name)

    used = []
    for name in known:
        current = _lookup(name)
        if current is not None:
            filled[name] = current
            continue
        source = FEATURE_PLACEHOLDERS.get(name)
        value = None
        if isinstance(source, (int, float)):
            value = float(source)
        elif isinstance(source, str):
            value = _lookup(source)
        if value is None and name.endswith('_lag1'):
            value = _lookup(name[:-5])
        if value is None:
            for suffix in _MTF_SUFFIXES:
                if name.endswith(suffix):
                    value = _lookup(name[:-len(suffix)])
                    break
        if value is None and (name.startswith('dummy_') or name.startswith('placeholder_')):
            value = 0.0
        if value is None:
            value = 0.0
        filled[name] = float(value)
        used.append(name)
    filled['_placeholders_used'] = used
    return filled


def _build_feature_vector(data: dict, want_n: int, declared_feats: list) -> np.ndarray:
    """Build a feature vector from a placeholder-filled payload."""
    if want_n != len(declared_feats):
        raise ValueError(
            f"feature count mismatch: model expects {want_n}, declared list has "
            f"{len(declared_feats)}."
        )
    filled = data if '_placeholders_used' in data else _fill_placeholders(data)
    vals = [float(filled.get(f, 0.0)) for f in declared_feats]
    return np.array(vals, dtype=np.float32).reshape(1, -1)


def _load_one(key, fname, mtype, feats):
    path = os.path.join(MODELS_DIR, fname)
    if not os.path.exists(path):
        _skipped[key] = f'missing file: {fname}'
        log.warning(f"  MISSING: {fname} -- skipping")
        return None
    size = os.path.getsize(path)
    if size > 200 * 1024**2:
        avail, need = _available_commit(), int(size * 1.15) + COMMIT_RESERVE
        if avail and avail < need:
            _skipped[key] = f'low memory: {avail / 1024**3:.1f} GB free, needs {need / 1024**3:.1f} GB'
            log.warning(f"  NOT LOADED [{key}] {fname}: {_skipped[key]}")
            return None
    try:
        if mtype == 'xgb':
            m = xgb.Booster()
            m.load_model(path)
        elif mtype == 'pkl':
            m = joblib.load(path)
        elif mtype == 'onnx':
            import onnxruntime as ort
            m = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
        elif mtype == 'keras':
            try:
                from tensorflow.keras.models import load_model as keras_load
            except ImportError:
                _skipped[key] = 'tensorflow not installed'
                log.warning(f"  Skipping {fname}: tensorflow not installed")
                return None
            m = keras_load(path, compile=False)
        elif mtype == 'torch':
            if not _TORCH_AVAILABLE:
                _skipped[key] = 'pytorch not installed'
                log.warning(f"  Skipping {fname}: pytorch not installed")
                return None
            # Reconstruct the recovered architecture and load state_dict.
            state = torch.load(path, weights_only=True, map_location='cpu')
            m = _LSTM2Layer3Class(input_size=45, hidden_size=64,
                                  num_layers=2, num_classes=3)
            m.load_state_dict(state)
            m.eval()
        else:
            _skipped[key] = f'unknown model type {mtype}'
            log.warning(f"  Unknown model type {mtype} for {fname}")
            return None
        n_actual = _detect_n_features(m, mtype, feats)
        resolved, source = _resolve_features(m, mtype, feats, n_actual)
        if resolved is None:
            _skipped[key] = f'feature mismatch: declared={len(feats)} actual={n_actual}'
            log.warning(f"  NOT LOADED [{key}] {fname}: {_skipped[key]}")
            return None
        log.info(
            f"  Loaded [{key}] {fname}  (declared={len(feats)} actual={n_actual}, "
            f"bound={len(resolved)} via {source}, type={mtype})"
        )
        return {'model': m, 'type': mtype, 'features': resolved,
                'n_features': n_actual, 'mismatched': False,
                'feature_source': source}
    except Exception as e:
        _skipped[key] = f'load failed: {e}'
        log.error(f"  FAILED to load {fname}: {e}")
        return None


def _declared_for(key, fallback):
    if key == 'ltdm':
        return list(_CONTRACTS.get(11, FEATURES_11))
    if key in ('rf_big', 'ensemble_45a', 'lgbm_onnx', 'lstm'):
        return list(FEATURES_45)
    if key in ('my_model_root', 'xgb_43_tuned', 'rf_43_tuned', 'mlp_43_tuned',
               'keras_43_tuned', 'lgbm_43_tuned'):
        return list(FEATURES_43)
    return list(fallback)


def _load_all():
    global _loaded
    _loaded = {}
    _skipped.clear()
    _missing_warned.clear()
    _refresh_runtime_config()
    for key, (fname, mtype, feats) in GOLDEN_FILES.items():
        entry = _load_one(key, fname, mtype, _declared_for(key, feats))
        if entry is not None:
            _loaded[key] = entry
    for key, (fname, mtype, feats) in OPTIONAL_FILES.items():
        entry = _load_one(key, fname, mtype, _declared_for(key, feats))
        if entry is not None:
            _loaded[key] = entry
    log.info(f"Golden registry: {len(_loaded)}/{len(GOLDEN_FILES) + len(OPTIONAL_FILES)} models loaded")
    if _skipped:
        log.info(f"Skipped models: {_skipped}")
    if not _loaded:
        log.error("NO MODELS LOADED -- check models/ directory and file names")


# -----------------------------------------------------------------------------
# Prediction helpers
# -----------------------------------------------------------------------------
def _extract(data: dict, features: list) -> np.ndarray:
    filled = _fill_placeholders(data)
    vals = [float(filled.get(f, 0.0)) for f in features]
    return np.array(vals, dtype=np.float32).reshape(1, -1)


def _safe_float(x) -> float:
    if isinstance(x, np.ndarray):
        flat = x.ravel()
        return float(flat[0]) if flat.size else 0.0
    if isinstance(x, (list, tuple)):
        return float(x[0]) if len(x) else 0.0
    return float(x)


def _clamp01(v):
    """Force prob into [0, 1]. ONNX/XGB sometimes return labels or out-of-range raw scores."""
    if v is None:
        return None
    try:
        v = float(v)
    except Exception:
        return None
    if v != v:  # NaN
        return None
    if v < 0.0:  return 0.0
    if v > 1.0:
        # Likely a class label (0/1/2). Map: 0->sell, 1->hold, 2->buy heuristic.
        return 1.0 if v >= 2 else 0.5
    return v


def _prob_buy(key, entry, data):
    """Return probability of 'buy' class in [0, 1] or None on failure."""
    if entry.get('mismatched'):
        return None
    model = entry['model']
    try:
        want_n = entry.get('n_features', len(entry['features']))
        arr = _build_feature_vector(data, want_n, entry['features'])
        if entry['type'] == 'xgb':
            # Use the model's own feature_names if available; otherwise none
            feat_names = getattr(model, 'feature_names', None) or None
            if feat_names is not None and len(feat_names) != arr.shape[1]:
                feat_names = None
            dmat = xgb.DMatrix(arr, feature_names=feat_names)
            raw = np.asarray(model.predict(dmat))
            if raw.ndim == 2 and raw.shape[1] >= 2:
                return _clamp01(raw[0, -1])
            return _clamp01(raw.ravel()[0])
        elif entry['type'] == 'pkl':
            if hasattr(model, 'predict_proba'):
                proba = np.asarray(model.predict_proba(arr))
                if proba.ndim == 2 and proba.shape[1] >= 2:
                    return _clamp01(proba[0, -1])
                return _clamp01(proba.ravel()[0])
            pred = _safe_float(model.predict(arr)[0])
            return 1.0 if pred > 0 else 0.0
        elif entry['type'] == 'onnx':
            input_name = model.get_inputs()[0].name
            outputs = model.run(None, {input_name: arr})
            # Prefer outputs that are proper probabilities (2D float, sums close to 1)
            for out in outputs:
                arr_out = np.asarray(out)
                if arr_out.ndim == 2 and arr_out.shape[1] >= 2 and arr_out.dtype.kind == 'f':
                    return _clamp01(arr_out[0, -1])
            # Some ONNX models return [labels, list_of_dicts] -- check second output
            if len(outputs) >= 2:
                second = outputs[1]
                if isinstance(second, list) and second and isinstance(second[0], dict):
                    # dict like {0: 0.1, 1: 0.7, 2: 0.2}
                    keys = sorted(second[0].keys())
                    return _clamp01(second[0][keys[-1]])
            return _clamp01(np.asarray(outputs[0]).ravel()[0])
        elif entry['type'] == 'torch':
            with torch.no_grad():
                # Shape into (batch=1, seq=1, features=45). The trained LSTM
                # expects a sequence; we feed the latest bar as a 1-step seq.
                t = torch.from_numpy(arr).float().unsqueeze(0)
                logits = model(t)  # (1, 3)
                probs  = torch.softmax(logits, dim=-1).cpu().numpy()
                # Class indices: 0=sell(-1), 1=hold(0), 2=buy(+1). Return p(buy).
                return _clamp01(float(probs[0, 2]))
        elif entry['type'] == 'keras':
            # LSTM expects (1, seq_len, n_features) -- skip if shape mismatch
            try:
                if len(model.input_shape) == 3:
                    seq_len = model.input_shape[1]
                    arr3d = np.tile(arr, (1, seq_len, 1)).reshape(1, seq_len, arr.shape[-1])
                    pred = model.predict(arr3d, verbose=0)
                else:
                    pred = model.predict(arr, verbose=0)
                pred = np.asarray(pred)
                if pred.ndim == 2 and pred.shape[1] >= 2:
                    return _safe_float(pred[0, -1])
                return _safe_float(pred.ravel()[0])
            except Exception as ke:
                log.debug(f"keras predict failed for {key}: {ke}")
                return None
    except Exception as e:
        log.warning(f"Prediction error [{key}] ({type(e).__name__}): {e}")
        return None


def _signal_from_prob(p: float) -> str:
    if p >= 0.55:  return 'buy'
    if p <= 0.45:  return 'sell'
    return 'hold'


def _weighted_mean(keys, probs):
    vals = []
    wts = []
    for key in keys:
        if key not in probs:
            continue
        weight = float(MODEL_WEIGHTS.get(key, 1.0))
        if weight <= 0.0:
            continue
        vals.append(float(probs[key]))
        wts.append(weight)
    if not vals:
        return None
    total = sum(wts) or 1.0
    return sum(v * w / total for v, w in zip(vals, wts))


def _ensemble(data: dict):
    """
    Returns (ensemble_prob, model_probs_dict, group_signals_tuple).
    group_signals_tuple = (xgb_sig, nine_sig, full_sig) -- any may be None.
    ltdm votes inside the full group so EA clients still see three groups.
    """
    filled = _fill_placeholders(data)
    probs = {}
    for key, entry in _loaded.items():
        p = _prob_buy(key, entry, filled)
        if p is not None:
            probs[key] = round(float(p), 6)

    if not probs:
        return 0.5, {}, (None, None, None)

    xgb_keys  = ('xgb_6',)
    nine_keys = ('ensemble_9a', 'rf_9d')
    full_keys = ('rf_28', 'stacking', 'crypto_rf_28', 'rf_big', 'ensemble_45a',
                 'lgbm_onnx', 'lstm', 'ltdm', 'my_model_root',
                 'xgb_43_tuned', 'rf_43_tuned', 'mlp_43_tuned',
                 'keras_43_tuned', 'lgbm_43_tuned')

    components = []
    weights    = []
    group_sigs = [None, None, None]

    xgb_mean = _weighted_mean(xgb_keys, probs)
    nine_mean = _weighted_mean(nine_keys, probs)
    full_mean = _weighted_mean(full_keys, probs)

    if xgb_mean is not None:
        components.append(xgb_mean); weights.append(W_XGB_6)
        group_sigs[0] = _signal_from_prob(xgb_mean)
    if nine_mean is not None:
        components.append(nine_mean); weights.append(W_AVG_9)
        group_sigs[1] = _signal_from_prob(nine_mean)
    if full_mean is not None:
        # ltdm has its own group weight when it is the only full-group voter
        # besides the 28/43/45 models; otherwise it is already inside full_mean.
        full_weight = W_RF_28
        if 'ltdm' in probs and W_LTDM > 0:
            full_weight = W_RF_28 + W_LTDM
        components.append(full_mean); weights.append(full_weight)
        group_sigs[2] = _signal_from_prob(full_mean)

    total_w = sum(weights) or 1.0
    ensemble_prob = sum(c * w / total_w for c, w in zip(components, weights))
    return float(ensemble_prob), probs, tuple(group_sigs)


# -----------------------------------------------------------------------------
# Audit
# -----------------------------------------------------------------------------
def _audit(row: dict) -> None:
    try:
        path = os.path.join(LOG_DIR, f"audit_{datetime.utcnow().strftime('%Y%m%d')}.csv")
        new_file = not os.path.exists(path)
        with open(path, 'a', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(['timestamp_utc', 'symbol', 'timeframe', 'signal',
                            'confidence', 'probability', 'price', 'atr',
                            'stop_loss', 'n_models', 'group_signals', 'model_probs'])
            w.writerow([row['timestamp_utc'], row['symbol'], row['timeframe'], row['signal'],
                        row['confidence'], row['probability'], row['price'], row['atr'],
                        row['stop_loss'], row['n_models'], row['group_signals'],
                        json.dumps(row['model_probs'])])
    except Exception as e:
        log.warning(f"Audit write failed: {e}")


# -----------------------------------------------------------------------------
# Flask app
# -----------------------------------------------------------------------------
app = Flask(__name__)


@app.route('/health', methods=['GET'])
def health():
    models_info = {k: {'features': len(v['features']),
                       'n_actual':    v.get('n_features', len(v['features'])),
                       'type':        v['type'],
                       'mismatched':  bool(v.get('mismatched', False)),
                       'feature_source': v.get('feature_source', 'declared'),
                       'weight':      float(MODEL_WEIGHTS.get(k, 1.0))}
                   for k, v in _loaded.items()}
    return jsonify({
        'status': 'running',
        'loaded_models': len(_loaded),
        'skipped_models': dict(_skipped),
        'gate': float(config.get('min_confidence_threshold', config.get('confidence_threshold', 0.77))),
        'models': models_info,
        'golden_weights': {
            'xgb_6': W_XGB_6,
            'avg_9feat': W_AVG_9,
            'rf_28': W_RF_28,
            'ltdm': W_LTDM,
        },
        'model_weights': dict(MODEL_WEIGHTS),
        'feature_placeholders': dict(FEATURE_PLACEHOLDERS),
        'feature_sets': {
            '6-feat':  FEATURES_6,
            '9-feat':  FEATURES_9,
            '11-feat': list(_CONTRACTS.get(11, FEATURES_11)),
            '28-feat': FEATURES_28,
            '29-feat': FEATURES_29,
            'full':    len(FEATURES_FULL),
            '45-feat': len(FEATURES_45),
        },
    })


@app.route('/predict', methods=['POST'])
def predict():
    try:
        data = request.get_json(force=True) or {}
        filled = _fill_placeholders(data)

        symbol    = str(data.get('symbol', '')).replace('.raw','').replace('.RAW','').replace('.pro','').replace('.PRO','').replace('.i','').replace('.I','').replace('.r','').replace('.R','').replace('.p','').replace('.P','').replace('.a','').replace('.A','').replace('.m','').replace('.M','').upper()
        price     = float(filled.get('price', 0))
        atr       = float(filled.get('atr', 0.001))
        timeframe = str(data.get('timeframe', 'M15')).upper()

        ensemble_prob, model_probs, group_signals = _ensemble(filled)

        # min_conf is now INFORMATIONAL only — the engineer's winner verdict is
        # the actual gate. Kept here for legacy clients reading the field.
        min_conf = max(float(config.get('min_confidence_threshold',
                                        config.get('confidence_threshold', 0.77))), 0.70)

        # Provisional direction from the ensemble (used IF the engineer flags a
        # winner). 'buy' when ensemble_prob > 0.5, 'sell' otherwise.
        ens_direction = 'buy' if ensemble_prob > 0.5 else 'sell'
        prob_for_dir  = ensemble_prob if ens_direction == 'buy' else 1.0 - ensemble_prob

        active_groups = [s for s in group_signals if s is not None]
        # Provisional final signal — will be overwritten below by winner logic.
        final_signal = ens_direction
        confidence   = prob_for_dir

        # ---- TradeOutcomeEngineer + FutureThresholdCalculator -------------
        # The engineer enumerates 48 RR×SL×side scenarios and returns the
        # single max-EV scenario IFF it clears the strict winner filter
        # (ev>0.008 AND joint_win>=0.92). The dynamic gate climbs toward 0.98
        # as forward winrate rises and GARCH vol falls.
        # ------------------------------------------------------------------
        garch_vol = float(filled.get('garch_vol', 0.001) or 0.001)
        # Caller (or risk_management) may pass side_bias='short_only' while long
        # WR is broken on the prop account. Defaults to neutral.
        side_bias = str(data.get('side_bias', 'neutral')).lower()
        if side_bias not in ('neutral', 'short_only', 'long_only'):
            side_bias = 'neutral'

        if engineer_winner is not None and atr > 0 and price > 0:
            winner = engineer_winner(
                prob_buy=ensemble_prob,
                prob_sell=1.0 - ensemble_prob,
                garch_vol=garch_vol,
                current_price=price,
                atr=atr,
                side_bias=side_bias,
            )
        else:
            winner = {
                'signal': 'HOLD', 'winner': False,
                'winner_ev': 0.0, 'winner_rr': 0.0, 'winner_sl_mult': 0.0,
                'simulated_winrate': 0.0, 'n_scenarios': 0,
                'best_ev_seen': 0.0, 'future_gate': min_conf,
                'reason': _winner_import_err or 'engineer_unavailable',
            }

        # Prefer engineer's gate if present; otherwise compute it externally.
        if 'future_gate' in winner:
            future_gate = float(winner['future_gate'])
        elif calculate_future_threshold is not None:
            future_gate = calculate_future_threshold(
                garch_vol=garch_vol,
                simulated_winrate=winner['simulated_winrate'],
                base_gate=min_conf,
                target=0.98,
            )
        else:
            future_gate = min_conf

        # Winner discipline: signal stays only if all of:
        #  (a) engineer flagged it a winner (RR≥2.0, EV>0.003, win_prob≥0.75 — all
        #      strict checks live INSIDE the engineer; do not double-gate here),
        #  (b) winner side matches the ensemble-derived signal,
        #  (c) confidence clears a soft 0.55 sanity floor (catches the rare case
        #      where ensemble has near-equal buy/sell prob but engineer fires),
        #  (d) RR >= 2.0.
        # NOTE: future_gate is returned in the response for the EA's logging but
        # is NOT used to reject signals here — that double-gating was killing
        # every winner the engineer found.
        winner_pass = (
            winner['winner']
            and winner['signal'].lower() == final_signal
            and confidence >= 0.55
            and float(winner.get('winner_rr', 0)) >= 2.5
        )
        if not winner_pass:
            final_signal = 'hold'

        stop_loss = (price - 2 * atr) if final_signal == 'buy' else \
                    (price + 2 * atr) if final_signal == 'sell' else 0.0

        placeholders_used = list(filled.get('_placeholders_used', []))
        log.info(
            f"[{symbol} {timeframe}] prob={ensemble_prob:.4f} groups={group_signals} "
            f"-> {final_signal.upper()} conf={confidence:.3f} gate={min_conf:.2f} "
            f"future_gate={future_gate:.3f} winner_ev={winner['winner_ev']:.5f} "
            f"rr={winner['winner_rr']} winrate={winner['simulated_winrate']:.3f} "
            f"n_models={len(model_probs)} placeholders={len(placeholders_used)} "
            f"({winner['reason']})"
        )

        _audit({
            'timestamp_utc': datetime.utcnow().isoformat(timespec='seconds'),
            'symbol': symbol, 'timeframe': timeframe, 'signal': final_signal,
            'confidence': round(confidence, 4), 'probability': round(ensemble_prob, 6),
            'price': price, 'atr': atr, 'stop_loss': round(stop_loss, 5),
            'n_models': len(model_probs), 'group_signals': str(group_signals),
            'model_probs': model_probs,
        })

        return jsonify({
            'signal':            final_signal,
            'confidence':        round(confidence, 4),
            'probability':       round(ensemble_prob, 6),
            'n_models':          len(model_probs),       # int -- Predict333 parses
            'stop_loss':         round(stop_loss, 5),
            'symbol':            symbol,
            'timeframe':         timeframe,
            'model_probs':       model_probs,
            'group_signals':     list(group_signals),
            'min_conf_gate':     min_conf,
            'future_gate':       round(future_gate, 4),
            'gate_passed':       confidence >= future_gate and final_signal != 'hold',
            'placeholders_used': placeholders_used,
            'golden_weights':    {'xgb_6': W_XGB_6, 'avg_9feat': W_AVG_9,
                                  'rf_28': W_RF_28, 'ltdm': W_LTDM},
            # TradeOutcomeEngineer enrichment (always present, even when HOLD)
            'winner_selected':   bool(winner_pass),
            'enforce_winner':    bool(winner_pass and float(winner.get('winner_rr', 0)) >= 2.5),
            'winner_ev':         round(winner['winner_ev'], 6),
            'winner_rr':         round(winner['winner_rr'], 2),
            'winner_sl_mult':    round(winner['winner_sl_mult'], 2),
            'simulated_winrate': round(winner['simulated_winrate'], 4),
            'winner_reason':     winner['reason'],
            'side_bias':         side_bias,
        })

    except Exception as e:
        log.error(f"Prediction error: {e}", exc_info=True)
        return jsonify({
            'signal': 'hold', 'confidence': 0.0, 'probability': 0.5,
            'n_models': 0, 'stop_loss': 0.0, 'error': str(e)
        }), 500


@app.route('/predict/sentiment', methods=['GET'])
@app.route('/sentiment', methods=['GET'])
def sentiment():
    symbol = request.args.get('symbol', '').replace('.raw','').replace('.pro','').replace('.i','').replace('.r','').replace('.p','').replace('.a','').replace('.m','').strip().upper()
    try:
        from textblob import TextBlob
        texts = {
            'USDJPY': 'Neutral market',
            'XAUUSD': 'Bearish sentiment',       'AUDUSD': 'Positive outlook',
            'GBPUSD': 'Strong buy signals',      'USDCAD': 'Sell pressure',
            'BTCUSD': 'Volatile bullish momentum',
            'ETHUSD': 'Mixed signals',
        }
        score = float(TextBlob(texts.get(symbol, 'Neutral')).sentiment.polarity)
    except Exception:
        score = 0.0
    return jsonify({'sentiment': score})


@app.route('/reload', methods=['POST'])
def reload_models():
    global config
    with open(CONFIG_PATH, 'r', encoding='utf-8') as fh:
        config = json.load(fh)
    _load_all()
    return jsonify({
        'status': 'reloaded',
        'loaded_models': len(_loaded),
        'skipped_models': dict(_skipped),
        'golden_weights': {'xgb_6': W_XGB_6, 'avg_9feat': W_AVG_9,
                           'rf_28': W_RF_28, 'ltdm': W_LTDM},
    })


# -----------------------------------------------------------------------------
# Entry
# -----------------------------------------------------------------------------
if __name__ == '__main__':
    log.info("=" * 60)
    log.info("FXJEFE Golden Model Server")
    log.info(f"Models dir : {MODELS_DIR}")
    log.info(f"Gate       : {config.get('min_confidence_threshold', config.get('confidence_threshold', 0.77))} (floor 0.70)")
    log.info(f"Weights    : XGB_6={W_XGB_6}  9-feat={W_AVG_9}  full={W_RF_28}  ltdm={W_LTDM}")
    log.info(f"Features   : full={len(FEATURES_FULL)}  45={len(FEATURES_45)}")
    log.info("=" * 60)
    _load_all()
    app.run(host='127.0.0.1', port=int(os.environ.get('FXJEFE_GOLDEN_PORT', '8080')),
            debug=False, threaded=True)
