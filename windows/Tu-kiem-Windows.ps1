# Tu kiem tra cai dat "Nhac viec Viber" (Windows). Toan lenh DOC, khong sua gi.
# Truc trac thi chay cai nay, chup man hinh gui nguoi ho tro.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:VIBERDB_NO_UPDATE_CHECK = "1"
$script:loi = 0
function OK($m) { Write-Host "  [OK] $m" }
function NO($m) { Write-Host "  [X]  $m"; $script:loi++ }

Write-Host "======================================"
Write-Host "   TU KIEM: Nhac viec Viber (Windows)"
Write-Host "======================================"

# 1) Python
$PY = $null
if (Get-Command python -ErrorAction SilentlyContinue) { $PY = "python" }
elseif (Get-Command py -ErrorAction SilentlyContinue) { $PY = "py -3" }
if ($PY) { OK "Python: $PY" } else { NO "Chua co Python -> https://www.python.org/downloads/ (Add to PATH)" }

# 2) Ollama cai?
$coOllama = [bool](Get-Command ollama -ErrorAction SilentlyContinue)
if ($coOllama) { OK "Ollama da cai" } else { NO "Chua cai Ollama -> chay lai Cai-dat-Windows.bat" }

# 3) Ollama chay?
function Ollama-Song { try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; $true } catch { $false } }
$songOllama = Ollama-Song
if ($songOllama) { OK "Ollama dang chay" } else { NO "Ollama CHUA chay -> mo Chay-Windows.bat (tu bat)" }

# 4) Model
$MODEL = if (Test-Path ".model") { (Get-Content ".model" -Raw).Trim() } else { "qwen2.5:14b" }
if (-not $songOllama) { Write-Host "  -   Chua kiem duoc model (bat Ollama roi kiem lai)" }
elseif ((ollama list 2>$null) -match $MODEL.Split(":")[0]) { OK "Model AI da tai: $MODEL" }
else { NO "Chua tai model $MODEL -> chay lai Cai-dat-Windows.bat" }

# 5) Viber Desktop
$viber = Join-Path $env:APPDATA "ViberPC"
if (Test-Path $viber) { OK "Co du lieu Viber Desktop" } else { NO "Chua thay Viber Desktop ($viber)" }

# 6) Doc duoc Viber?
& ".\bin\viberdb.exe" --profile $viber info *> $null
if ($LASTEXITCODE -eq 0) { OK "Doc Viber OK" } else { NO "Chua doc duoc viber.db (Viber chua tai xong tin, hoac chua dang nhap)" }

# 7) Kho viec
if (Test-Path "db.sqlite") { OK "Da co kho du lieu (db.sqlite)" }
else { Write-Host "  -   Chua co kho viec - binh thuong neu chua chay Chay-Windows lan nao" }

Write-Host "--------------------------------------"
if ($script:loi -eq 0) { Write-Host "[OK] TAT CA OK - nhap dup Chay-Windows.bat de dung." }
else { Write-Host "[!] Co $($script:loi) muc chua dat (dau [X] o tren). Lam theo goi y roi kiem lai." }
Write-Host "======================================"
Read-Host "Nhan Enter de dong"
