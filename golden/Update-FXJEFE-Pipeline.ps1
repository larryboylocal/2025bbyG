$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = $src
$whitehomie = 'C:\Users\localonly\Documents\whitehomie'
if (Test-Path $whitehomie) {
  $root = $whitehomie
}

$py = 'C:\Program Files\Python311\python.exe'
if (-not (Test-Path $py)) {
  $py = 'python'
}

$artifacts = @(
  '333ai_server_golden_127001_20261223_FIXED.py',
  'config.json',
  'requirements.txt',
  'pipelinerun.py',
  'Start-FXJEFE-Logon_20261223.ps1',
  'Update-FXJEFE-Pipeline.ps1',
  'Scripts\fxjefe_paths.py',
  'Scripts\csv_io.py',
  'Scripts\future_threshold.py',
  'Scripts\trade_outcome_engineer.py',
  'Scripts\mt5_data_sync.py',
  'Scripts\build_advanced_features.py',
  'Scripts\feature_engineering.py',
  'Scripts\generate_labels.py',
  'Scripts\calculate_future_return.py',
  'Scripts\standardize_columns.py',
  'Scripts\ensemble_predictions.py',
  'Scripts\validate_data.py',
  'Scripts\signal_processor.py',
  'Scripts\parse_signal_to_mt5.py',
  'Scripts\risk_management.py',
  'Scripts\zmq_inference_server.py',
  'MQL5\Scripts\FXJEFE_GenerateFeatures.mq5',
  'MQL5\Experts\FXJEFE_Predict.mq5'
)

New-Item -ItemType Directory -Force -Path (Join-Path $root 'Logs') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'Scripts') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'models') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'Data') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'Data\hist') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'Data\live') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $root 'Data\live\signals') | Out-Null

if ($src -ne $root) {
  foreach ($rel in $artifacts) {
    $from = Join-Path $src $rel
    $to = Join-Path $root $rel
    if (-not (Test-Path $from)) { throw "missing source $from" }
    $destDir = Split-Path -Parent $to
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    attrib -R $to 2>$null
    Copy-Item -Force -Path $from -Destination $to
    Write-Host "copied $rel -> $to"
  }
}

$req = Join-Path $root 'requirements.txt'
$cfg = Join-Path $root 'config.json'
$server = Join-Path $root '333ai_server_golden_127001_20261223_FIXED.py'
$start = Join-Path $root 'Start-FXJEFE-Logon_20261223.ps1'
$future = Join-Path $root 'Scripts\future_threshold.py'
$engineer = Join-Path $root 'Scripts\trade_outcome_engineer.py'
$pipelinePy = Join-Path $root 'pipelinerun.py'
$ensemble = Join-Path $root 'Scripts\ensemble_predictions.py'
$zmqPy = Join-Path $root 'Scripts\zmq_inference_server.py'

foreach ($path in @($req, $cfg, $server, $start, $future, $engineer, $pipelinePy, $ensemble, $zmqPy)) {
  if (-not (Test-Path $path)) { throw "missing $path" }
  attrib -R $path 2>$null
}

foreach ($shadow in @((Join-Path $root 'chardet.py'), (Join-Path $root 'Scripts\chardet.py'))) {
  if (Test-Path $shadow) {
    Move-Item -Force $shadow ($shadow + '.OLD_SHADOW')
    Write-Host "renamed shadow $shadow"
  }
}

Write-Host "Python: $py"
& $py -c "import sys; print(sys.version); assert sys.version_info[:2]==(3,11), 'golden stack needs Python 3.11'"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 check failed' }

$cfgCheck = @'
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
features = cfg.get("features") or []
placeholders = cfg.get("feature_placeholders") or {}
weights = cfg.get("golden_weights") or {}
model_weights = cfg.get("model_weights") or {}
ltdm = ((cfg.get("ml_configuration") or {}).get("ltdm_features") or [])
gate = float(cfg.get("min_confidence_threshold", cfg.get("confidence_threshold", 0)))
assert len(features) == 43, f"config features={len(features)} expected 43"
assert "rsi_m5" in features and "cci_h1" in features, "config missing MTF features"
assert placeholders.get("rsi_m5") == "rsi" and placeholders.get("dummy_43") == 0.0
assert placeholders.get("dummy_44") == 0.0
assert abs(float(weights.get("xgb_6", 0)) - 0.35) < 1e-9
assert abs(float(weights.get("avg_9feat", 0)) - 0.40) < 1e-9
assert abs(float(weights.get("rf_28", 0)) - 0.25) < 1e-9
assert abs(float(weights.get("ltdm", 0)) - 0.10) < 1e-9
assert "rf_big" in model_weights and "xgb_6" in model_weights
assert len(ltdm) == 11, f"ltdm_features={len(ltdm)} expected 11"
assert abs(gate - 0.77) < 1e-9, f"gate={gate} expected 0.77"
assert str(cfg.get("csv_encoding") or "") == "utf-8", "csv_encoding must be utf-8"
paths = cfg.get("csv_paths") or {}
assert paths.get("hist_raw") != paths.get("live_raw"), "hist and live raw paths must be unique"
assert "FXJEFE_Signal.csv" in (cfg.get("expected_headers") or {}), "missing MT5 signal headers"
tid = str((cfg.get("_account") or {}).get("mt5_terminal_id") or "")
assert tid == "608AB61EFF9C7B3585EC08B8CF6800E3", f"mt5_terminal_id={tid}"
assert tid in str(cfg.get("mt5_data_path") or ""), "mt5_data_path missing live terminal id"
assert tid in str((cfg.get("csv_paths") or {}).get("mt5_live_signal") or ""), "csv_paths mt5_live_signal missing live terminal id"
assert str(cfg.get("chart_symbol") or "").upper() == "XAUUSD", "chart_symbol must stay XAUUSD"
assert str(cfg.get("broker") or "").lower() == "eightcap", "broker must be eightcap"
assert str(cfg.get("symbol_suffix") or "") == ".i", "Eightcap Raw suffix must be .i"
assert "EightCap MetaTrader 5" in str(cfg.get("mt5_terminal_exe") or ""), "mt5_terminal_exe must be EightCap MT5"
print("config_ok features=43 ltdm=11 gate=0.77 csv=utf-8 mt5=" + tid)
'@
$reqCheck = @'
import pathlib, sys
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
need = [
    "flask==3.0.3",
    "numpy==1.26.4",
    "tensorflow==2.15.0",
    "xgboost==2.1.0",
    "scikit-learn==1.4.2",
    "debugpy==1.8.1",
    "ccxt==4.3.1",
    "textblob==0.18.0.post0",
    "pyzmq==26.2.0",
    "MetaTrader5==5.0.5735",
]
missing = [pin for pin in need if pin not in text]
assert not missing, "requirements missing: " + ", ".join(missing)
assert "python-debugpy==" not in text, "requirements still pin python-debugpy"
assert "ccxt==4.3.0" not in text, "requirements still pin ccxt==4.3.0"
active = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
assert not any(ln.startswith("pandas-ta==") for ln in active), "pandas-ta pin must stay commented"
assert not any(ln.startswith("ta-lib==") for ln in active), "ta-lib pin must stay commented"
print("requirements_ok")
'@

$cfgCheckPath = Join-Path $env:TEMP 'fxjefe_cfg_check.py'
$reqCheckPath = Join-Path $env:TEMP 'fxjefe_req_check.py'
[IO.File]::WriteAllText($cfgCheckPath, $cfgCheck)
[IO.File]::WriteAllText($reqCheckPath, $reqCheck)
& $py $cfgCheckPath $cfg
if ($LASTEXITCODE -ne 0) { throw 'config.json check failed' }
& $py $reqCheckPath $req
if ($LASTEXITCODE -ne 0) { throw 'requirements.txt check failed' }

Write-Host "Installing $req"
& $py -m pip install -r $req
if ($LASTEXITCODE -ne 0) { throw 'pip install -r requirements.txt failed' }

Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Get-NetTCPConnection -LocalPort 5555 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }

powershell -NoProfile -ExecutionPolicy Bypass -File $start
if ($LASTEXITCODE -ne 0) { throw 'Start-FXJEFE-Logon_20261223.ps1 failed' }

$health = $null
for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Seconds 2
  try {
    $health = Invoke-RestMethod 'http://127.0.0.1:8080/health'
    break
  } catch {
    $health = $null
  }
}
if (-not $health) { throw 'golden server did not answer /health on 8080' }
if ([int]$health.feature_sets.full -ne 43) { throw "health full=$($health.feature_sets.full) expected 43" }
if ([int]$health.feature_sets.'45-feat' -ne 45) { throw "health 45-feat=$($health.feature_sets.'45-feat') expected 45" }
if ([double]$health.gate -ne 0.77) { throw "health gate=$($health.gate) expected 0.77" }
if (-not $health.golden_weights) { throw 'health missing golden_weights' }
if (-not $health.feature_placeholders) { throw 'health missing feature_placeholders' }

Write-Host ("health loaded_models={0} full={1} gate={2}" -f $health.loaded_models, $health.feature_sets.full, $health.gate)
$health | ConvertTo-Json -Depth 6

$payload = @{
  symbol = 'XAUUSD'
  timeframe = 'M15'
  price = 3602.32
  atr = 4.646429
  ema_diff = 0.12
  rsi = 51.1
  garch_vol = 0.012
  macd_diff = 0.04
  vwap = 3601.8
  price_vwap_diff = 0.52
  bb_position = 0.55
  roc = 0.08
  stochastic = 54.0
  cci = 12.0
  williams = -40.0
  momentum = 0.3
  realized_vol = 0.01
  chaikin_vol = 0.02
  adx = 22.0
  rvi = 0.1
  obv = 1200.0
  volume_delta = 15.0
  ad_line = 800.0
  vol_osc = 1.2
  supertrend = 3598.0
  hma = 3601.0
  ichimoku_tenkan = 3600.5
  sar = 3597.0
  dpo = 0.4
  spread = 0.25
  sentiment = 0.0
} | ConvertTo-Json

$pred = Invoke-RestMethod 'http://127.0.0.1:8080/predict' -Method Post -Body $payload -ContentType 'application/json'
if ([double]$pred.min_conf_gate -ne 0.77) { throw "predict min_conf_gate=$($pred.min_conf_gate) expected 0.77" }
if (-not $pred.placeholders_used) { throw 'predict missing placeholders_used' }
Write-Host ("predict signal={0} confidence={1} n_models={2} gate_passed={3} placeholders={4}" -f $pred.signal, $pred.confidence, $pred.n_models, $pred.gate_passed, @($pred.placeholders_used).Count)
$pred | ConvertTo-Json -Depth 6

$featuresCsv = Join-Path $root 'Data\live\FXJEFE_Features.csv'
$legacyFeatures = Join-Path $root 'Data\FXJEFE_Features.csv'
$histRaw = Join-Path $root 'Data\hist\FXJEFE_Raw.csv'
$liveRaw = Join-Path $root 'Data\live\FXJEFE_Raw.csv'
if ((Test-Path $featuresCsv) -or (Test-Path $legacyFeatures) -or ((Test-Path $histRaw) -and (Test-Path $liveRaw))) {
  Write-Host "Running pipelinerun.py"
  $env:FXJEFE_PREDICT_LIMIT = '50'
  & $py -B $pipelinePy
  if ($LASTEXITCODE -ne 0) { throw 'pipelinerun.py failed' }
} else {
  Write-Host "skip pipelinerun.py: missing live/hist CSVs under $root\Data"
}

$resolvePy = @'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "Scripts"))
from fxjefe_paths import load_config, mt5_files_dir
root, cfg = load_config()
print(mt5_files_dir(cfg, root))
'@
$resolvePath = Join-Path $env:TEMP 'fxjefe_mt5_files.py'
[IO.File]::WriteAllText($resolvePath, $resolvePy)
$mt5FilesDir = (& $py $resolvePath $root | Select-Object -Last 1).Trim()
$mt5Files = if ($mt5FilesDir) { Split-Path -Parent $mt5FilesDir } else { '' }
if ($mt5Files -and (Test-Path $mt5Files)) {
  $genSrc = Join-Path $root 'MQL5\Scripts\FXJEFE_GenerateFeatures.mq5'
  $eaSrc = Join-Path $root 'MQL5\Experts\FXJEFE_Predict.mq5'
  if (Test-Path $genSrc) {
    New-Item -ItemType Directory -Force -Path (Join-Path $mt5Files 'Scripts') | Out-Null
    Copy-Item -Force $genSrc (Join-Path $mt5Files 'Scripts\FXJEFE_GenerateFeatures.mq5')
  }
  if (Test-Path $eaSrc) {
    New-Item -ItemType Directory -Force -Path (Join-Path $mt5Files 'Experts') | Out-Null
    Copy-Item -Force $eaSrc (Join-Path $mt5Files 'Experts\FXJEFE_Predict.mq5')
  }
}

$zmqReady = $false
for ($i = 0; $i -lt 10; $i++) {
  Start-Sleep -Seconds 1
  $zmqReady = [bool](Get-NetTCPConnection -LocalPort 5555 -State Listen -ErrorAction SilentlyContinue)
  if ($zmqReady) { break }
}
if (-not $zmqReady) { throw 'ZMQ bridge did not listen on 5555' }

$zmqCheck = @'
import json, zmq
ctx = zmq.Context()
sock = ctx.socket(zmq.REQ)
sock.setsockopt(zmq.RCVTIMEO, 10000)
sock.connect("tcp://127.0.0.1:5555")
sock.send_string(json.dumps({
    "symbol": "XAUUSD", "timeframe": "M15", "price": 3602.32, "atr": 4.64,
    "rsi": 51.1, "ema_diff": 0.12, "macd_diff": 0.04, "garch_vol": 0.012,
    "vwap": 3601.8, "bb_position": 0.55
}))
resp = sock.recv_json()
assert "signal" in resp and "n_models" in resp, resp
assert float(resp.get("min_conf_gate", 0)) == 0.77, resp
print(json.dumps({"zmq_signal": resp.get("signal"), "n_models": resp.get("n_models"), "gate": resp.get("min_conf_gate")}))
'@
$zmqCheckPath = Join-Path $env:TEMP 'fxjefe_zmq_check.py'
[IO.File]::WriteAllText($zmqCheckPath, $zmqCheck)
& $py $zmqCheckPath
if ($LASTEXITCODE -ne 0) { throw 'ZMQ round-trip failed' }
