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
$root = (Get-Location).Path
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
$commitBody = @{ message = "docs: add AGENTS.md and refresh update docs"; tree = $tree.sha; parents = @($parent) } | ConvertTo-Json -Depth 4 -Compress
$commit = Invoke-RestMethod -Uri "$api/git/commits" -Headers $h -Method Post -Body $commitBody -ContentType "application/json"
Invoke-RestMethod -Uri "$api/git/refs/heads/main" -Headers $h -Method Patch -Body (@{ sha = $commit.sha } | ConvertTo-Json -Compress) -ContentType "application/json" | Out-Null
Write-Host "commit: $($commit.sha)"

$rel = Invoke-RestMethod -Uri "$api/releases/tags/v1.5.5" -Headers $h -Method Get
$old = @($rel.assets) | Where-Object { $_.name -eq "AndroidMirror-OpenSource-v1.5.5.zip" }
if ($old) {
    Invoke-RestMethod -Uri "$api/releases/assets/$($old.id)" -Headers $h -Method Delete | Out-Null
    Write-Host "removed old source asset"
}
$rel = Invoke-RestMethod -Uri "$api/releases/tags/v1.5.5" -Headers $h -Method Get
$name = "AndroidMirror-OpenSource-v1.5.5.zip"
$path = (Resolve-Path -LiteralPath "dist\$name").Path
$size = (Get-Item -LiteralPath $path).Length
$upload = $rel.upload_url.Replace("{?name,label}", "?name=" + [uri]::EscapeDataString($name))
$bytes = [System.IO.File]::ReadAllBytes($path)
$r = Invoke-RestMethod -Uri $upload -Headers $h -Method Post -ContentType "application/octet-stream" -Body $bytes -TimeoutSec 900
$remote = (Invoke-RestMethod -Uri "$api/releases/assets/$($r.id)" -Headers $h -Method Get).size
Write-Host "uploaded $name local=$size remote=$remote ok=$($size -eq $remote)"

$latest = Invoke-RestMethod -Uri "$api/releases/latest" -Headers $h -Method Get
Write-Host "latest: $($latest.tag_name) assets=$(@($latest.assets).Count)"
foreach ($a in $latest.assets) { Write-Host "  $($a.name) $($a.size)" }
