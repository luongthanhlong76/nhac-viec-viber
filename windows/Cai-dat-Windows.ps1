# Bộ cài "Nhắc việc Viber" cho Windows — chạy TẠI MÁY, miễn phí, dữ liệu KHÔNG rời máy.
# Chạy qua Cai-dat-Windows.bat (nhấp đúp). Chỉ cần làm một lần.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:VIBERDB_NO_UPDATE_CHECK = "1"
Write-Host "============================================"
Write-Host "   Cai dat: NHAC VIEC VIBER (chay tai may)"
Write-Host "============================================"

# 1) Python
function Tim-Python {
  if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
  if (Get-Command py     -ErrorAction SilentlyContinue) { return "py -3" }
  return $null
}
$PY = Tim-Python
if (-not $PY) {
  Write-Host "[X] Chua co Python. Cai tai https://www.python.org/downloads/ (nho tich 'Add to PATH'), roi chay lai."
  Read-Host "Nhan Enter de thoat"; exit 1
}
Write-Host "[OK] Python: $PY"

# 2) Ollama (engine AI chay tai may)
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
  Write-Host "- Chua co Ollama. Thu cai bang winget..."
  try { winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements } catch {}
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
  Write-Host "[!] Hay tai Ollama tai https://ollama.com/download , cai xong chay lai bo cai nay."
  Read-Host "Nhan Enter de thoat"; exit 1
}
Write-Host "[OK] Ollama da cai"

# 3) Bat Ollama (nen)
function Ollama-Song { try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; $true } catch { $false } }
if (-not (Ollama-Song)) {
  Start-Process -WindowStyle Hidden ollama -ArgumentList "serve"
  for ($i=0; $i -lt 40 -and -not (Ollama-Song); $i++) { Start-Sleep -Milliseconds 500 }
}

# 4) Model theo RAM (<18GB dung ban nhe)
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$MODEL = if ($ramGB -lt 18) { "qwen2.5:7b" } else { "qwen2.5:14b" }
Write-Host "- RAM ${ramGB}GB -> model $MODEL. Dang tai (mot lan, vai GB, co the lau)..."
ollama pull $MODEL
Set-Content -Path ".model" -Value $MODEL -NoNewline

# 5) Viber Desktop + doc thu
$viber = Join-Path $env:APPDATA "ViberPC"
if (-not (Test-Path $viber)) {
  Write-Host "[!] Chua thay Viber Desktop ($viber). Cai & DANG NHAP Viber, de no tai tin ve, roi chay lai."
  Read-Host "Nhan Enter de thoat"; exit 1
}
Write-Host "- Kiem tra doc Viber cua may nay..."
& ".\bin\viberdb.exe" --profile $viber info *> $null
if ($LASTEXITCODE -eq 0) { Write-Host "[OK] Doc Viber OK (Windows khong ma hoa nen doc de)" }
else { Write-Host "[!] Chua doc duoc (Viber chua tai xong tin?) - van tiep tuc, chay lai sau neu can" }

# 6) Danh tinh chu may (de nhan viec nho dich danh) - tong quat, khong gan cung ten
$info = & ".\bin\viberdb.exe" --profile $viber info 2>$null
$acc  = ($info | Select-String '^account' | Select-String 'default=true' | Select-Object -First 1)
if (-not $acc) { $acc = ($info | Select-String '^account' | Select-Object -First 1) }
$HANDLE = if ($acc) { ($acc.ToString() -split '\s+')[3] } else { "?" }
Write-Host ""
Write-Host "- Tai khoan Viber may nay (tu do): @$HANDLE"
if (Test-Path "cau-hinh.json") {
  Write-Host "- Da co cau-hinh.json - giu nguyen."
} else {
  Write-Host "  Moi nguoi hay goi ten ban trong Viber la gi? (vd: Long, sep Long)"
  Write-Host "  Go, cach nhau bang dau phay. Bo trong neu chu yeu bi @tag roi Enter."
  $TENGOI = Read-Host "  Ten goi"
  $ten = @($TENGOI -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  $cfg = [ordered]@{ handle = ""; ten_goi = $ten; so_ngay = 14; diem_toi_thieu = 6 }
  ($cfg | ConvertTo-Json) | Set-Content -Path "cau-hinh.json" -Encoding UTF8
  if ($ten.Count) { Write-Host "[OK] Da tao cau-hinh.json (ten: $($ten -join ', '))" }
  else { Write-Host "[OK] Da tao cau-hinh.json (chi dung @tag)" }
}

Write-Host "============================================"
Write-Host "[XONG] Nhap dup Chay-Windows.bat de quet viec va xem bang."
Write-Host "============================================"
Read-Host "Nhan Enter de dong"
