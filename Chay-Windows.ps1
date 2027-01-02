# Mo BANG VIEC VIBER trong trinh duyet (Windows). Chay qua Chay-Windows.bat (nhap dup).
# Server tu nap tin moi dinh ky; "boc viec" bang AI lam trong tab Hoi AI (API key cua ban).
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:VIBERDB_NO_UPDATE_CHECK = "1"

function Tim-Python {
  if (Get-Command python -ErrorAction SilentlyContinue) { return "python" }
  if (Get-Command py     -ErrorAction SilentlyContinue) { return "py -3" }
  return "python"
}
$PY = Tim-Python

Write-Host "Nap tin Viber (lan dau hoi lau, de may chay)..."
Invoke-Expression "$PY nap.py"

Write-Host "Mo bang viec trong trinh duyet..."
Start-Process "http://127.0.0.1:8787"
Write-Host "Dong cua so nay de tat bang viec."
Invoke-Expression "$PY bang.py"
