Set-Location (Split-Path $PSScriptRoot)
& C:\Users\admin\cloudflared\cloudflared.exe tunnel --config scripts\tunnel-config.yml run news-ocr *>> logs\tunnel.log
