# Quet viec moi tu Viber roi mo BANG VIEC trong trinh duyet (Windows).
# Chay qua Chay-Windows.bat (nhap dup).
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:VIBERDB_NO_UPDATE_CHECK = "1"

function Tim-Python {
  if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
  if (Get-Command py     -ErrorAction SilentlyContinue) { return "py -3" }
  return "python"
}
$PY = Tim-Python

# Bao dam Ollama dang chay
function Ollama-Song { try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; $true } catch { $false } }
if ((Get-Command ollama -ErrorAction SilentlyContinue) -and -not (Ollama-Song)) {
  Start-Process -WindowStyle Hidden ollama -ArgumentList "serve"
  for ($i=0; $i -lt 40 -and -not (Ollama-Song); $i++) { Start-Sleep -Milliseconds 500 }
}

$MODEL = if (Test-Path ".model") { (Get-Content ".model" -Raw).Trim() } else { "qwen2.5:14b" }
$env:VIBER_BACKEND = "ollama"

Write-Host "Dang cap nhat viec tu Viber (lan dau hoi lau, de may chay)..."
Invoke-Expression "$PY nap.py"
Invoke-Expression "$PY loc.py --ngay 14 --xem 0"
Invoke-Expression "$PY phan_tich.py --backend ollama --model $MODEL --xem 0"
Invoke-Expression "$PY nhac_telegram.py khan"   # Telegram la tuy chon; Windows se bao 'chua cai' va bo qua
Invoke-Expression "$PY gui_mail.py"             # Gui email viec moi (neu da bat trong Cau hinh)

# Tien trinh NEN: tu quet dinh ky de bang luon co viec moi (tu tat khi dong cua so)
$pyExe  = if ($PY -eq "py -3") { "py" }        else { "python" }
$pyArg  = if ($PY -eq "py -3") { "-3 theo_doi.py" } else { "theo_doi.py" }
$watch  = Start-Process -PassThru -WindowStyle Hidden -FilePath $pyExe -ArgumentList $pyArg

Write-Host "Mo bang viec trong trinh duyet..."
Start-Process "http://127.0.0.1:8787"
Write-Host "Dong cua so nay de tat bang viec (va dung tu quet)."
try { Invoke-Expression "$PY bang.py" }
finally { if ($watch -and -not $watch.HasExited) { Stop-Process -Id $watch.Id -Force -ErrorAction SilentlyContinue } }
