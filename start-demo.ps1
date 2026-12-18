$ErrorActionPreference = "Stop"

Write-Host "Starting Blanket Run local AWS Lambda/DynamoDB API (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$env:PYTHONPATH = "backend/src"
$apiProc = Start-Process -FilePath ".venv\Scripts\python.exe" `
    -ArgumentList "-m", "blanket_run.local_server" `
    -PassThru -NoNewWindow

try {
    Start-Sleep -Seconds 2
    Write-Host "Starting React + Vite frontend (http://localhost:5173)..." -ForegroundColor Cyan
    pnpm --dir frontend run dev
}
finally {
    if ($apiProc -and -not $apiProc.HasExited) {
        Write-Host "Stopping local API server..." -ForegroundColor Yellow
        Stop-Process -Id $apiProc.Id -Force
    }
}
