# Pasang Clipper Agent di komputer ini. Jalankan dari folder hasil ekstrak zip.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

foreach ($cmd in @("py", "git")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd tidak ditemukan. Pasang dulu lalu ulangi." }
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
}
if (-not (Get-Command yt-dlp -ErrorAction SilentlyContinue)) {
    winget install --id yt-dlp.yt-dlp -e --accept-source-agreements --accept-package-agreements
}

py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path .env)) { New-Item -ItemType File .env | Out-Null }
& .\.venv\Scripts\python.exe -m clipper bench
Write-Output "Selesai. Cek machine.yaml, lalu jalankan: .\.venv\Scripts\python.exe -m pytest -q"
