param([Parameter(Mandatory = $true)][string]$Out)
# Zip kode dan konfigurasi saja. Rahasia, data, dan lingkungan lokal tidak pernah ikut.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$skipDirs = @(".git", ".venv", "work", "ready", "inbox", "runs", "demo", "dist", ".superpowers", "__pycache__", ".pytest_cache", "models")
$skipFiles = @(".env", "machine.yaml")
$skipExt = @(".mp4", ".mov", ".mkv", ".wav", ".mp3", ".bin", ".pyc")

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$outPath = [System.IO.Path]::GetFullPath($Out)
if (Test-Path $outPath) { Remove-Item $outPath -Force }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $outPath) | Out-Null

$zip = [System.IO.Compression.ZipFile]::Open($outPath, "Create")
try {
    Get-ChildItem -Path $root -Recurse -File -Force | ForEach-Object {
        $rel = $_.FullName.Substring($root.Length).TrimStart("\", "/")
        $parts = $rel -split "[\\/]"
        if ($parts[0..($parts.Length - 2)] | Where-Object { $skipDirs -contains $_ }) { return }
        if ($skipFiles -contains $_.Name) { return }
        if ($skipExt -contains $_.Extension.ToLower()) { return }
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, ($rel -replace "\\", "/")) | Out-Null
    }
}
finally { $zip.Dispose() }
Write-Output $outPath
