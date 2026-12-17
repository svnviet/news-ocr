Set-Location (Split-Path $PSScriptRoot)
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --env-file .env *>> logs\server.log
