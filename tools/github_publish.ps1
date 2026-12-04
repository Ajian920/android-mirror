param(
    [string]$Owner = "Ajian920",
    [string]$Repo = "android-mirror",
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string[]]$Assets
)

$ErrorActionPreference = "Stop"
if (-not $env:GH_TOKEN) { throw "GH_TOKEN is not set" }

$api = "https://api.github.com"
$headers = @{
    Authorization          = "Bearer $env:GH_TOKEN"
    Accept                 = "application/vnd.github+json"
    "User-Agent"           = "AndroidMirrorSetup"
    "X-GitHub-Api-Version" = "2022-11-28"
}
$repoApi = "$api/repos/$Owner/$Repo"
$branch = "main"

Write-Host "== target =="
$target = Invoke-RestMethod -Uri $repoApi -Headers $headers -Method Get
if ($target.private) { throw "repository must be public" }
$branch = $target.default_branch
Write-Host "repo: $($target.full_name) branch=$branch"

Write-Host "== build tree =="
$root = (Get-Location).Path
$skipTop = @(".git", "dist", "build", "source-check")
$files = Get-ChildItem -Recurse -File | Where-Object {
    $rel = $_.FullName.Substring($root.Length + 1).Replace("\", "/")
    $top = $rel.Split("/")[0]
    if ($skipTop -contains $top) { return $false }
    if ($top -like ".runtime*") { return $false }
    if ($rel -like "*__pycache__*") { return $false }
    if ($rel -like "*.pyc") { return $false }
    if ($rel -like "*.spec") { return $false }
    return $true
}
Write-Host "files: $($files.Count)"

$treeItems = @()
$i = 0
foreach ($file in $files) {
    $i++
    $rel = $file.FullName.Substring($root.Length + 1).Replace("\", "/")
    if ($i % 20 -eq 0) { Write-Host "  $i / $($files.Count)" }
    $body = @{
        content  = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($file.FullName))
        encoding = "base64"
    }
    $blob = Invoke-RestMethod -Uri "$repoApi/git/blobs" -Headers $headers -Method Post `
        -Body ($body | ConvertTo-Json -Compress) -ContentType "application/json"
    $treeItems += @{ path = $rel; mode = "100644"; type = "blob"; sha = $blob.sha }
}

$tree = Invoke-RestMethod -Uri "$repoApi/git/trees" -Headers $headers -Method Post `
    -Body (@{ tree = $treeItems } | ConvertTo-Json -Depth 6 -Compress) -ContentType "application/json"
Write-Host "tree: $($tree.sha)"

$parentSha = $null
try {
    $ref = Invoke-RestMethod -Uri "$repoApi/git/ref/heads/$branch" -Headers $headers -Method Get
    $parentSha = $ref.object.sha
}
catch {
    $parentSha = $null
}

if ($parentSha) {
    $commitBody = @{ message = "release: v$Version"; tree = $tree.sha; parents = @($parentSha) }
}
else {
    $commitBody = @{ message = "release: v$Version"; tree = $tree.sha }
}
$commit = Invoke-RestMethod -Uri "$repoApi/git/commits" -Headers $headers -Method Post `
    -Body ($commitBody | ConvertTo-Json -Depth 4 -Compress) -ContentType "application/json"
Write-Host "commit: $($commit.sha)"

if ($parentSha) {
    $update = @{ sha = $commit.sha; force = $false } | ConvertTo-Json -Compress
    Invoke-RestMethod -Uri "$repoApi/git/refs/heads/$branch" -Headers $headers -Method Patch `
        -Body $update -ContentType "application/json" | Out-Null
}
else {
    $create = @{ ref = "refs/heads/$branch"; sha = $commit.sha } | ConvertTo-Json -Compress
    Invoke-RestMethod -Uri "$repoApi/git/refs" -Headers $headers -Method Post `
        -Body $create -ContentType "application/json" | Out-Null
}
Write-Host "branch updated"

Write-Host "== release v$Version =="
$release = $null
try {
    $release = Invoke-RestMethod -Uri "$repoApi/releases/tags/v$Version" -Headers $headers -Method Get
}
catch {
    $release = $null
}
if (-not $release) {
    $notes = "## Download`n`n- Windows: AndroidMirror-Free-v$Version-win64.zip`n- Source: AndroidMirror-OpenSource-v$Version.zip`n`nUnzip and run AndroidMirror.exe."
    $releaseBody = @{
        tag_name         = "v$Version"
        target_commitish = $commit.sha
        name             = "Android Mirror Free v$Version"
        body             = $notes
        draft            = $false
        prerelease       = $false
    } | ConvertTo-Json -Compress -Depth 4
    $release = Invoke-RestMethod -Uri "$repoApi/releases" -Headers $headers -Method Post `
        -Body $releaseBody -ContentType "application/json"
}
Write-Host "release: $($release.html_url)"

foreach ($asset in $Assets) {
    $name = Split-Path -Leaf $asset
    $existing = @($release.assets) | Where-Object { $_.name -eq $name }
    if ($existing) {
        Invoke-RestMethod -Uri "$repoApi/releases/assets/$($existing.id)" -Headers $headers -Method Delete | Out-Null
    }
    $uploadUrl = $release.upload_url.Replace("{?name,label}", "?name=$([uri]::EscapeDataString($name))")
    $bytes = [System.IO.File]::ReadAllBytes((Resolve-Path $asset).Path)
    $response = Invoke-RestMethod -Uri $uploadUrl -Headers $headers -Method Post `
        -ContentType "application/zip" -Body $bytes -TimeoutSec 900
    Write-Host "asset: $name ($([math]::Round($response.size / 1MB, 2)) MB)"
}

Write-Host "OK $($release.html_url)"
