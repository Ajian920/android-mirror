# Build the Windows distribution as a single self-updating executable.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$version = (Select-String -Path "src\paths.py" -Pattern '^APP_VERSION = "([^"]+)"').Matches[0].Groups[1].Value
Write-Host "== Android Mirror Free build v$version =="

Write-Host "-- main executable (one file) --"
$extra = @("--add-data", "vendor;vendor", "--add-data", "assets;assets")
$helperBuilt = Join-Path $PSScriptRoot "dist\updater.exe"
if (Test-Path -LiteralPath $helperBuilt) {
    # Embed the previously built helper so the app can always restore updater.exe.
    $extra += @("--add-data", "$helperBuilt;.")
}
python -m PyInstaller --noconfirm --clean --windowed --onefile --name AndroidMirror `
    --icon "assets\icon.ico" @extra app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for AndroidMirror" }

Write-Host "-- updater helper --"
python -m PyInstaller --noconfirm --clean --windowed --onefile --name updater `
    --icon "assets\icon.ico" updater.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for updater" }

$exe = Join-Path $PSScriptRoot "dist\AndroidMirror.exe"
$helper = Join-Path $PSScriptRoot "dist\updater.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "missing $exe" }
if (-not (Test-Path -LiteralPath $helper)) { throw "missing $helper" }

$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "AndroidMirror.exe SHA256: $hash"

$zip = Join-Path $PSScriptRoot "dist\AndroidMirror-Free-v$version-win64.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path $exe, $helper -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Built: $zip"

$updateJson = [ordered]@{
    exe_url    = "https://github.com/Ajian920/android-mirror/releases/latest/download/AndroidMirror.exe"
    exe_size   = (Get-Item -LiteralPath $exe).Length
    exe_sha256 = $hash
    page_url   = "https://github.com/Ajian920/android-mirror/releases/latest"
    notes      = "Auto update downloads AndroidMirror.exe from this URL, verifies it and replaces the running program."
}
$updateJson | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot "update.json") -Encoding utf8
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "update.json") -Destination (Join-Path $PSScriptRoot "dist\update.json") -Force
Write-Host "Manifest: update.json (exe_size=$($updateJson.exe_size))"

$info = [ordered]@{
    version   = $version
    exe       = "AndroidMirror.exe"
    helper    = "updater.exe"
    exe_size  = (Get-Item -LiteralPath $exe).Length
    exe_sha256 = $hash
}
$info | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot "dist\build-info.json") -Encoding utf8
Write-Host "Build info: dist\build-info.json"
