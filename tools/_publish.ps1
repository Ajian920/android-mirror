$ErrorActionPreference = "Stop"
$token = $env:GH_TOKEN
if (-not $token) { throw "GH_TOKEN not set" }
$api = "https://api.github.com/repos/Ajian920/android-mirror"
$h = @{
    Authorization          = "Bearer $token"
    Accept                 = "application/vnd.github+json"
    "User-Agent"           = "AndroidMirrorSetup"
    "X-GitHub-Api-Version" = "2022-11-28"
}
$version = "1.5.5"
$root = (Get-Location).Path

# 1. push source snapshot
$skipTop = @(".git", "dist", "build", "source-check")
$files = Get-ChildItem -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($root.Length + 1).Replace("\", "/")
    $top = $rel.Split("/")[0]
    if ($skipTop -contains $top) { return $false }
    if ($top -like ".runtime*") { return $false }
    if ($rel -like "*__pycache__*") { return $false }
    if ($rel -like "*.pyc" -or $rel -like "*.spec") { return $false }
    return $true
}
Write-Host "source files: $($files.Count)"
$items = @()
foreach ($file in $files) {
    $rel = $file.FullName.Substring($root.Length + 1).Replace("\", "/")
    $body = @{ content = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($file.FullName)); encoding = "base64" } | ConvertTo-Json -Compress
    $blob = Invoke-RestMethod -Uri "$api/git/blobs" -Headers $h -Method Post -Body $body -ContentType "application/json"
    $items += @{ path = $rel; mode = "100644"; type = "blob"; sha = $blob.sha }
}
$tree = Invoke-RestMethod -Uri "$api/git/trees" -Headers $h -Method Post -Body (@{ tree = $items } | ConvertTo-Json -Depth 6 -Compress) -ContentType "application/json"
$parent = (Invoke-RestMethod -Uri "$api/git/ref/heads/main" -Headers $h).object.sha
$commitBody = @{ message = "release: v$version (manual download mode)"; tree = $tree.sha; parents = @($parent) } | ConvertTo-Json -Depth 4 -Compress
$commit = Invoke-RestMethod -Uri "$api/git/commits" -Headers $h -Method Post -Body $commitBody -ContentType "application/json"
Invoke-RestMethod -Uri "$api/git/refs/heads/main" -Headers $h -Method Patch -Body (@{ sha = $commit.sha } | ConvertTo-Json -Compress) -ContentType "application/json" | Out-Null
Write-Host "commit: $($commit.sha)"

# 2. remove every existing tag/release so only this one remains
$rels = Invoke-RestMethod -Uri "$api/releases" -Headers $h -Method Get
foreach ($rel in @($rels)) {
    $tag = $rel.tag_name
    Invoke-RestMethod -Uri "$api/releases/$($rel.id)" -Headers $h -Method Delete | Out-Null
    try { Invoke-RestMethod -Uri "$api/git/refs/tags/$tag" -Headers $h -Method Delete | Out-Null } catch { }
    Write-Host "removed $tag"
}

# 3. read build info and create the release
$info = Get-Content -LiteralPath "dist\build-info.json" -Raw | ConvertFrom-Json
$notes = @(
    "## Download",
    "",
    "- AndroidMirror.exe (single file, recommended)",
    "- AndroidMirror-Free-v$version-win64.zip",
    "- AndroidMirror-OpenSource-v$version.zip",
    "",
    "## How to update",
    "",
    "Click the update button in the startup dialog: it opens this release page in the browser.",
    "Download AndroidMirror.exe and replace the old file manually.",
    "",
    "## Checksum",
    "",
    "AndroidMirror.exe",
    "size   : $($info.exe_size)",
    "sha256 : $($info.exe_sha256)"
) -join "`n"
$release = Invoke-RestMethod -Uri "$api/releases" -Headers $h -Method Post -Body (@{
    tag_name         = "v$version"
    target_commitish = $commit.sha
    name             = "Android Mirror Free v$version"
    body             = $notes
    draft            = $false
    prerelease       = $false
} | ConvertTo-Json -Compress -Depth 4) -ContentType "application/json"
Write-Host "release: $($release.html_url)"

# 4. upload assets
$rel = Invoke-RestMethod -Uri "$api/releases/tags/v$version" -Headers $h -Method Get
foreach ($name in @("AndroidMirror.exe", "AndroidMirror-Free-v$version-win64.zip", "AndroidMirror-OpenSource-v$version.zip")) {
    $path = (Resolve-Path -LiteralPath "dist\$name").Path
    $size = (Get-Item -LiteralPath $path).Length
    $upload = $rel.upload_url.Replace("{?name,label}", "?name=" + [uri]::EscapeDataString($name))
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $r = Invoke-RestMethod -Uri $upload -Headers $h -Method Post -ContentType "application/octet-stream" -Body $bytes -TimeoutSec 900
    $remote = (Invoke-RestMethod -Uri "$api/releases/assets/$($r.id)" -Headers $h -Method Get).size
    Write-Host "uploaded $name local=$size remote=$remote ok=$($size -eq $remote)"
}

$latest = Invoke-RestMethod -Uri "$api/releases/latest" -Headers $h -Method Get
Write-Host "latest: $($latest.tag_name) assets=$(@($latest.assets).Count)"
