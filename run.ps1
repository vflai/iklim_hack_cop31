$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
Start-Process $py -ArgumentList "-m","uvicorn","app.main:app","--port","8000" -WorkingDirectory (Join-Path $root "backend")
Start-Process npm -ArgumentList "run","dev","--","--host","127.0.0.1" -WorkingDirectory (Join-Path $root "frontend")
Write-Host "Arayüz: http://127.0.0.1:5173"
