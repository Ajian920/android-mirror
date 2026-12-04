# Build the Windows distribution (requires PyInstaller).
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

Write-Host "== Android Mirror Free build =="
python -m PyInstaller --noconfirm --clean --windowed --name AndroidMirror --icon "assets\icon.ico" app.py
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

$dist = Join-Path $PSScriptRoot "dist\AndroidMirror"
if (-not (Test-Path -LiteralPath $dist)) {
    throw "PyInstaller output not found: $dist"
}

Copy-Item -LiteralPath "assets" -Destination $dist -Recurse -Force
Copy-Item -LiteralPath "vendor" -Destination $dist -Recurse -Force
Copy-Item -LiteralPath "README.md" -Destination $dist -Force
Copy-Item -LiteralPath "LICENSE" -Destination $dist -Force
Copy-Item -LiteralPath "THIRD_PARTY_NOTICES.md" -Destination $dist -Force
Copy-Item -LiteralPath "CHANGELOG.md" -Destination $dist -Force
Copy-Item -LiteralPath "screenshots" -Destination $dist -Recurse -Force
Get-ChildItem -LiteralPath $PSScriptRoot -File -Filter "*.txt" | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $dist -Force
}

$zip = Join-Path $PSScriptRoot "dist\AndroidMirror-Free-v1.4.4-win64.zip"
if (Test-Path -LiteralPath $zip) {
    Remove-Item -LiteralPath $zip -Force
}
Compress-Archive -Path (Join-Path $dist "*") -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Built: $zip"
