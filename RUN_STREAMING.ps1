# ver 20260206115500.0
param(
  [Parameter(Mandatory = $false)][string]$PythonExe = "python"
)

function log_message {
  param([string]$Message)
  $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
  Write-Host "[$ts] $Message"
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$cfgPath = Join-Path $root "config\config.json"
if (-not (Test-Path $cfgPath)) { throw "config.json not found" }
$cfg = Get-Content $cfgPath | ConvertFrom-Json

$input = $cfg.input_json_path
$outDir = $cfg.output_dir
$taxonomy = Join-Path $root "taxonomy\themes.json"
$outSources = Join-Path $outDir "sources"
$outIndex = Join-Path $outDir "index"
$py = Join-Path $root "tools\chunker_streaming.py"

if (-not (Test-Path $input)) { throw "Input JSON not found: $input. Please update config\config.json with the absolute path." }

log_message "Installing required python package: ijson"
& $PythonExe -m pip install --quiet ijson
if ($LASTEXITCODE -ne 0) { throw "pip install ijson failed" }

log_message "Running streaming chunker..."
& $PythonExe $py $input $cfgPath $taxonomy $outSources $outIndex
if ($LASTEXITCODE -ne 0) { throw "Chunker failed with exit code $LASTEXITCODE" }

log_message "Done. Upload $outSources\*.md into NotebookLM."
log_message "Indexes are in $outIndex\\"

# Version History Log
# 20260206115500.0 - Runner uses external paths from config.json.