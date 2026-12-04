param(
    [string]$Owner = "Ajian920",
    [string]$Repo = "android-mirror",
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string]$InfoFile,
    [string[]]$Assets = @()
)

$ErrorActionPreference = "Stop"
if (-not $env:GH_TOKEN) { throw "GH_TOKEN is not set" }

$api = "https://api.github.com"
$repoApi = "$api/repos/$Owner/$Repo"
$headers = @{
    Authorization          = "Bearer $env:GH_TOKEN"
    Accept                 = "application/vnd.github+json"
    "User-Agent"           = "AndroidMirrorSetup"
    "X-GitHub-Api-Version" = "2022-11-28"
}

function Invoke-Api {
    param([string]$Uri, [string]$Method = "Get", $Body = $null, [string]$ContentType = "application/json")
    $call = @{ Uri = $Uri; Headers = $headers; Method = $Method }
    if ($null -ne $Body) { $call.Body = $Body; $call.ContentType = $ContentType }
    return Invoke-RestMethod @call
}

Write-Host "== target =="
$repoInfo = Invoke-Api -Uri $repoApi
if ($repoInfo.private) { throw "repository must be public" }
$branch = $repoInfo.default_branch
Write-Host "repo: $($repoInfo.full_name) branch=$branch"

Write-Host "== push source =="
if ($env:SKIP_SOURCE_PUSH -ne "1") {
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
    Write-Host "files: $($files.Count)"

    $items = @()
    $i = 0
    foreach ($file in $files) {
        $i++
        $rel = $file.FullName.Substring($root.Length + 1).Replace("\", "/")
        if ($i % 25 -eq 0) { Write-Host "  $i / $($files.Count)" }
        $blob = Invoke-Api -Uri "$repoApi/git/blobs" -Method Post -Body (@{
                content  = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($file.FullName))
                encoding = "base64"
            } | ConvertTo-Json -Compress)
        $items += @{ path = $rel; mode = "100644"; type = "blob"; sha = $blob.sha }
    }

    $tree = Invoke-Api -Uri "$repoApi/git/trees" -Method Post -Body (@{ tree = $items } | ConvertTo-Json -Depth 6 -Compress)
    $parent = $null
    try { $parent = (Invoke-Api -Uri "$repoApi/git/ref/heads/$branch").object.sha } catch { $parent = $null }
    if ($parent) {
        $commitBody = @{ message = "release: v$Version (single exe + auto update)"; tree = $tree.sha; parents = @($parent) }
    }
    else {
        $commitBody = @{ message = "release: v$Version (single exe + auto update)"; tree = $tree.sha }
    }
    $commit = Invoke-Api -Uri "$repoApi/git/commits" -Method Post -Body ($commitBody | ConvertTo-Json -Depth 4 -Compress)
    if ($parent) {
        Invoke-Api -Uri "$repoApi/git/refs/heads/$branch" -Method Patch -Body (@{ sha = $commit.sha } | ConvertTo-Json -Compress) | Out-Null
    }
    else {
        Invoke-Api -Uri "$repoApi/git/refs" -Method Post -Body (@{ ref = "refs/heads/$branch"; sha = $commit.sha } | ConvertTo-Json -Compress) | Out-Null
    }
    Write-Host "commit: $($commit.sha)"
    $targetSha = $commit.sha
}
else {
    $targetSha = (Invoke-Api -Uri "$repoApi/git/ref/heads/$branch").object.sha
    Write-Host "source push skipped, commit: $targetSha"
}

Write-Host "== release v$Version =="
$info = Get-Content -LiteralPath $InfoFile -Raw | ConvertFrom-Json
$notes = @(
    "## Download",
    "",
    "- Recommended: download AndroidMirror.exe and updater.exe into the same folder, then run AndroidMirror.exe.",
    "- Full package: AndroidMirror-Free-v$Version-win64.zip",
    "- Source code: AndroidMirror-OpenSource-v$Version.zip",
    "",
    "## Auto update",
    "",
    "Click the update button in the startup dialog: the app downloads the new exe, replaces itself and restarts (uses the bundled updater.exe).",
    "",
    "## Checksum",
    "",
    "AndroidMirror.exe",
    "size   : $($info.exe_size)",
    "sha256 : $($info.exe_sha256)"
) -join "`n"

$existing = $null
try { $existing = Invoke-Api -Uri "$repoApi/releases/tags/v$Version" } catch { $existing = $null }
if ($existing) { Invoke-Api -Uri "$repoApi/releases/$($existing.id)" -Method Delete | Out-Null; Write-Host "removed old release" }
try { Invoke-Api -Uri "$repoApi/git/refs/tags/v$Version" -Method Delete | Out-Null } catch { }

$release = Invoke-Api -Uri "$repoApi/releases" -Method Post -Body (@{
    tag_name         = "v$Version"
    target_commitish = $targetSha
    name             = "Android Mirror Free v$Version"
    body             = $notes
    draft            = $false
    prerelease       = $false
} | ConvertTo-Json -Depth 4 -Compress)
Write-Host "release: $($release.html_url)"

$release = Invoke-Api -Uri "$repoApi/releases/tags/v$Version"
foreach ($asset in $Assets) {
    $path = (Resolve-Path $asset).Path
    $name = Split-Path -Leaf $path
    $size = (Get-Item -LiteralPath $path).Length
    $uploadUrl = $release.upload_url.Replace("{?name,label}", "?name=$([uri]::EscapeDataString($name))")
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $resp = Invoke-RestMethod -Uri $uploadUrl -Headers $headers -Method Post -ContentType "application/octet-stream" -Body $bytes -TimeoutSec 900
    $verified = (Invoke-Api -Uri "$repoApi/releases/assets/$($resp.id)").size
    $mb = [math]::Round($size / 1MB, 2)
    Write-Host "asset: $name ($mb MB) uploaded=$($resp.state) remote_size=$verified local_size=$size"
    if ($verified -ne $size) { throw "asset size mismatch for $name" }
}

$final = Invoke-Api -Uri "$repoApi/releases/latest"
Write-Host "latest: $($final.tag_name) assets=$(@($final.assets).Count)"
Write-Host "OK $($release.html_url)"
