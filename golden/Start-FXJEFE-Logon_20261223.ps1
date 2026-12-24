$ErrorActionPreference = 'Continue'
$root = 'C:\Users\localonly\Documents\whitehomie'
if (-not (Test-Path $root)) {
  $root = Split-Path -Parent $MyInvocation.MyCommand.Path
}
$server = Join-Path $root '333ai_server_golden_127001_20261223_FIXED.py'
$zmq = Join-Path $root 'Scripts\zmq_inference_server.py'
$py = 'C:\Program Files\Python311\python.exe'
if (-not (Test-Path $py)) {
  $py = 'python'
}
$logDir = Join-Path $root 'Logs'
$log = Join-Path $logDir '333ai_server_golden_127001_20261223.log'
$zmqLog = Join-Path $logDir 'zmq_inference_server.log'
$mt5Candidates = @(
  'C:\Program Files\EightCap MetaTrader 5\terminal64.exe',
  'C:\Program Files\Eightcap MetaTrader 5\terminal64.exe'
)
$mt5 = $mt5Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $mt5) {
  $mt5 = $mt5Candidates[0]
}
$mt5Dir = Split-Path -Parent $mt5

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

if (-not (Test-Path $server)) {
  throw "missing $server"
}
if (-not (Test-Path (Join-Path $root 'config.json'))) {
  throw "missing $(Join-Path $root 'config.json')"
}
if (-not (Test-Path (Join-Path $root 'Scripts\future_threshold.py'))) {
  throw "missing Scripts\future_threshold.py"
}
if (-not (Test-Path (Join-Path $root 'Scripts\trade_outcome_engineer.py'))) {
  throw "missing Scripts\trade_outcome_engineer.py"
}

Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Get-NetTCPConnection -LocalPort 5555 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

$cmd = "Set-Location '$root'; & '$py' -B -u '$server' 2>&1 | Tee-Object -FilePath '$log' -Append"
Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoExit','-NoProfile','-ExecutionPolicy','Bypass','-Command',$cmd) -WorkingDirectory $root

if (Test-Path $zmq) {
  $zcmd = "Set-Location '$root'; & '$py' -B -u '$zmq' 2>&1 | Tee-Object -FilePath '$zmqLog' -Append"
  Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoExit','-NoProfile','-ExecutionPolicy','Bypass','-Command',$zcmd) -WorkingDirectory $root
}

if (Test-Path $mt5) {
  $running = Get-CimInstance Win32_Process -Filter "Name='terminal64.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.ExecutablePath -eq $mt5 }
  if (-not $running) {
    Start-Process -FilePath $mt5 -WorkingDirectory $mt5Dir
  }
  $termRoot = Join-Path $env:APPDATA 'MetaQuotes\Terminal'
  $eightcapFiles = $null
  for ($i = 0; $i -lt 20; $i++) {
    if (Test-Path $termRoot) {
      $eightcapFiles = Get-ChildItem $termRoot -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $origin = Join-Path $_.FullName 'origin.txt'
        if (Test-Path $origin) {
          $text = [IO.File]::ReadAllText($origin)
          if ($text -match 'EightCap|Eightcap') {
            Join-Path $_.FullName 'MQL5\Files'
          }
        }
      } | Select-Object -First 1
    }
    if ($eightcapFiles) { break }
    Start-Sleep -Seconds 1
  }
  if ($eightcapFiles) {
    New-Item -ItemType Directory -Force -Path $eightcapFiles | Out-Null
    $genSrc = Join-Path $root 'MQL5\Scripts\FXJEFE_GenerateFeatures.mq5'
    $eaSrc = Join-Path $root 'MQL5\Experts\FXJEFE_Predict.mq5'
    if (Test-Path $genSrc) {
      New-Item -ItemType Directory -Force -Path (Join-Path (Split-Path -Parent $eightcapFiles) 'Scripts') | Out-Null
      Copy-Item -Force $genSrc (Join-Path (Split-Path -Parent $eightcapFiles) 'Scripts\FXJEFE_GenerateFeatures.mq5')
    }
    if (Test-Path $eaSrc) {
      New-Item -ItemType Directory -Force -Path (Join-Path (Split-Path -Parent $eightcapFiles) 'Experts') | Out-Null
      Copy-Item -Force $eaSrc (Join-Path (Split-Path -Parent $eightcapFiles) 'Experts\FXJEFE_Predict.mq5')
    }
    Write-Host "Eightcap MT5 Files: $eightcapFiles"
  } else {
    Write-Host "Eightcap MT5 data folder not ready yet under $termRoot"
  }
}
