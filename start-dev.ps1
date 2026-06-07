$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting Python backend in a new PowerShell window..."
Start-Process powershell -ArgumentList "-NoExit","-Command","Set-Location '$projectRoot\server'; python -m uvicorn main:app --reload --host 0.0.0.0 --port 4000"

Start-Sleep -Seconds 2
Write-Host "Starting React frontend in a new PowerShell window..."
Start-Process powershell -ArgumentList "-NoExit","-Command","Set-Location '$projectRoot\client'; npm run dev"
