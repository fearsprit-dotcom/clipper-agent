# Ambil rilis terbaru dari GitHub tanpa menyentuh .env, machine.yaml, work/, ready/, atau .venv.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw "GitHub CLI (gh) belum terpasang atau belum login." }

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("clipper-update-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    gh release download --repo fearsprit-dotcom/clipper-agent --pattern "clipper-agent.zip" --dir $tmp
    Expand-Archive -Path (Join-Path $tmp "clipper-agent.zip") -DestinationPath (Join-Path $tmp "x")
    $keep = @(".env", "machine.yaml")
    Get-ChildItem (Join-Path $tmp "x") -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring((Join-Path $tmp "x").Length).TrimStart("\")
        if ($keep -contains $_.Name) { return }
        $dest = Join-Path $root $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item $_.FullName $dest -Force
    }
    & (Join-Path $root ".venv\Scripts\python.exe") -m pip install -r (Join-Path $root "requirements.txt")
    Write-Output "Pembaruan selesai."
}
finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
