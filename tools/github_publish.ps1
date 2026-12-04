param(
    [Parameter(Mandatory = $true)][string]$Owner,
    [Parameter(Mandatory = $true)][string]$Repo,
    [Parameter(Mandatory = $true)][string]$Token,
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string[]]$Assets
)

$ErrorActionPreference = "Stop"
$api = "https://api.github.com"
$headers = @{
    Authorization          = "Bearer $Token"
    Accept                 = "application/vnd.github+json"
    "User-Agent"           = "AndroidMirrorSetup"
    "X-GitHub-Api-Version" = "2022-11-28"
}

function Invoke-GitHub {
    param(
        [string]$Method = "GET",
        [string]$Path,
        $Body = $null,
        [string]$ContentType = "application/json"
    )
    $uri = "$api$Path"
    $args = @{
        Uri         = $uri
        Headers     = $headers
        Method      = $Method
        ErrorAction = "Stop"
    }
    if ($null -ne $Body) {
        $args["Body"] = $Body
        $args["ContentType"] = $ContentType
    }
    try {
        return Invoke-RestMethod @args
    }
    catch {
        Write-Host "HTTP $Method $uri failed: $($_.Exception.Message)"
        if ($_.ErrorDetails) { Write-Host $_.ErrorDetails.Message }
        throw
    }
}

Write-Host "== 1. target repo =="
$target = Invoke-GitHub -Path "/repos/$Owner/$Repo"
Write-Host "repo ok: $($target.full_name) private=$($target.private) default_branch=$($target.default_branch)"
if ($target.private) { throw "Repository must be public for anonymous downloads" }

Write-Host "== 2. push source snapshot =="
$ref = try { Invoke-GitHub -Path "/repos/$Owner/$Repo/git/ref/heads/$($target.default_branch)" } catch { $null }
if ($ref) {
    Write-Host "branch $($target.default_branch) exists at $($ref.object.sha)"
}
else {
    Write-Host "no existing branch"
}

$treeFiles = Get-ChildItem -Path (Get-Location) -Recurse -File | Where-Object {
    $relative = $_.FullName.Substring((Get-Location).Path.Length + 1).Replace("\", "/")
    if ($relative -like ".git/*") { return $false }
    if ($relative -like "dist/*") { return $false }
    if ($relative -like "build/*") { return $false }
    if ($relative -like ".runtime*") { return $false }
    if ($relative -like "*/__pycache__/*") { return $false }
    if ($relative -like "*.pyc") { return $false }
    if ($relative -like "*.spec") { return $false }
    if ($relative -like "source-*/") { return $false }
    return $true
}
Write-Host "uploading $($treeFiles.Count) files"

$entries = @()
$counter = 0
foreach ($file in $treeFiles) {
    $relative = $file.FullName.Substring((Get-Location).Path.Length + 1).Replace("\", "/")
    $counter++
    if ($counter % 20 -eq 0) { Write-Host "  ... $counter / $($treeFiles.Count)" }
    $bytes = [System.IO.File]::ReadAllBytes($file.FullName)
    $content = [Convert]::ToBase64String($bytes)
    $blob = Invoke-GitHub -Method POST -Path "/repos/$Owner/$Repo/git/blobs" -Body (@{
            content  = $content
            encoding = "base64"
        } | ConvertTo-Json -Compress)
    $entries += [pscustomobject]@{
        path = $relative
        mode = "100644"
        type = "blob"
        sha  = $blob.sha
    }
}

$treeBody = @{ tree = $entries } | ConvertTo-Json -Depth 6 -Compress
$tree = Invoke-GitHub -Method POST -Path "/repos/$Owner/$Repo/git/trees" -Body $treeBody
Write-Host "tree: $($tree.sha)"

$commitBody = @{
    message = "chore: release snapshot v$Version from local project"
    tree    = $tree.sha
} | ConvertTo-Json -Compress
$commit = Invoke-GitHub -Method POST -Path "/repos/$Owner/$Repo/git/commits" -Body $commitBody
Write-Host "commit: $($commit.sha)"

$updateBody = @{ sha = $commit.sha; force = $true } | ConvertTo-Json -Compress
if ($ref) {
    Invoke-GitHub -Method PATCH -Path "/repos/$Owner/$Repo/git/refs/heads/$($target.default_branch)" -Body $updateBody | Out-Null
    Write-Host "branch updated"
}
else {
    Invoke-GitHub -Method POST -Path "/repos/$Owner/$Repo/git/refs" -Body (@{
            ref = "refs/heads/$($target.default_branch)"
            sha = $commit.sha
        } | ConvertTo-Json -Compress) | Out-Null
    Write-Host "branch created"
}

Write-Host "== 3. create release =="
$releaseBody = @{
    tag_name         = "v$Version"
    target_commitish = $commit.sha
    name             = "安卓投屏 Free v$Version"
    body             = "## 下载`n`n- Windows 运行包：AndroidMirror-Free-v$Version-win64.zip（解压后运行 AndroidMirror.exe）`n- 开源源码包：AndroidMirror-OpenSource-v$Version.zip`n`n## 更新内容`n`n- 启动时弹出下载窗口：GitHub 直接更新 + 光鸭云盘 / 夸克网盘 / 迅雷网盘`n- “关于和更新”页内置同样的下载入口`n- 多设备投屏、无线配对、设备分组与专属参数、断线看门狗、全局热键、5 套主题与字体大小"
    draft            = $false
    prerelease       = $false
} | ConvertTo-Json -Compress
$release = Invoke-GitHub -Method POST -Path "/repos/$Owner/$Repo/releases" -Body $releaseBody
Write-Host "release: $($release.html_url)"

Write-Host "== 4. upload assets =="
foreach ($asset in $Assets) {
    $name = Split-Path -Leaf $asset
    $uploadUrl = $release.upload_url -replace "\{\?name,label\}", "?name=$([uri]::EscapeDataString($name))"
    $bytes = [System.IO.File]::ReadAllBytes($asset)
    $response = Invoke-RestMethod -Uri $uploadUrl -Headers $headers -Method POST `
        -ContentType "application/zip" -Body $bytes -TimeoutSec 600
    Write-Host "uploaded $name ($([math]::Round($response.size / 1MB, 2)) MB)"
}

Write-Host "DONE"
Write-Output $release.html_url
