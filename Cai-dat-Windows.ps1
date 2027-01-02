# Bo cai "Nhac viec Viber" cho Windows. Chay qua Cai-dat-Windows.bat (nhap dup). Lam mot lan.
# Chay tai may, du lieu KHONG roi may. "Boc viec" bang AI qua API key cua ban
# (ket noi ngay trong tab Hoi AI) - khong can cai engine gi nang.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:VIBERDB_NO_UPDATE_CHECK = "1"
Write-Host "============================================"
Write-Host "   Cai dat: NHAC VIEC VIBER"
Write-Host "============================================"

# 1) Python (toan bo dung thu vien chuan - khong can cai them goi nao)
function Tim-Python {
  if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
  if (Get-Command py     -ErrorAction SilentlyContinue) { return "py -3" }
  return $null
}
$PY = Tim-Python
if (-not $PY) {
  Write-Host "[X] Chua co Python. Cai tai https://www.python.org/downloads/ (tich 'Add to PATH'), roi chay lai."
  Read-Host "Nhan Enter de thoat"; exit 1
}
Write-Host "[OK] Python: $PY"

# 2) Viber Desktop + doc thu (Windows khong ma hoa nen doc de)
$viber = Join-Path $env:APPDATA "ViberPC"
if (-not (Test-Path $viber)) {
  Write-Host "[!] Chua thay Viber Desktop ($viber). Cai & DANG NHAP Viber, de no tai tin ve, roi chay lai."
  Read-Host "Nhan Enter de thoat"; exit 1
}
Write-Host "- Kiem tra doc Viber cua may nay..."
& ".\bin\viberdb.exe" --profile $viber info *> $null
if ($LASTEXITCODE -eq 0) { Write-Host "[OK] Doc Viber OK" }
else { Write-Host "[!] Chua doc duoc (Viber chua tai xong tin?) - van tiep tuc, chay lai sau neu can" }

# 3) Danh tinh chu may (de nhan viec nho dich danh) - tu do, khong gan cung ten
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
  $cfg = [ordered]@{ handle = ""; ten_goi = $ten; so_ngay = 14 }
  ($cfg | ConvertTo-Json) | Set-Content -Path "cau-hinh.json" -Encoding UTF8
  if ($ten.Count) { Write-Host "[OK] Da tao cau-hinh.json (ten: $($ten -join ', '))" }
  else { Write-Host "[OK] Da tao cau-hinh.json (chi dung @tag)" }
}

Write-Host "============================================"
Write-Host "[XONG] Nhap dup Chay-Windows.bat de mo bang viec."
Write-Host "       Lan dau vao tab Hoi AI, dan API key (khuyen nghi DeepSeek) de bat AI."
Write-Host "============================================"
Read-Host "Nhan Enter de dong"
