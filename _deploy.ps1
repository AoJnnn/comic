# 在 D:\AllThing\Documents\program\comic 里把站点推成一个独立的公开仓库。
# 只上传 site/ 下的成品（index.html、assets/、packs/、.nojekyll、favicon.svg、robots.txt）；
# site/pages/ 明文页、local/、脚本与临时文件都在 .gitignore 里，不会被提交。
# 用法：pwsh -File _deploy.ps1            （首次：建仓库 + 开 Pages + push）
#       pwsh -File _deploy.ps1 -KeepRepo  （之后：只 push）
#       pwsh -File _deploy.ps1 -KeepRepo -SkipBuild  （site/ 已经是新的，别重跑 build）
param(
    [switch]$KeepRepo,
    [switch]$SkipBuild,
    [string]$Repo = 'comic',
    [string]$Owner = 'AoJnnn'
)

$ErrorActionPreference = 'Stop'
Set-Location 'D:\AllThing\Documents\program\comic'

if (-not $SkipBuild) {
    Write-Host '== 先跑 build.py（导入 → 重建元数据 → 合并标签 → 加密打包 → 生成页面）'
    python -u build.py
    if ($LASTEXITCODE -ne 0) { throw "build.py 失败（退出码 $LASTEXITCODE），没有提交任何东西。" }
}

$token = $null
("protocol=https`nhost=github.com`n`n" | git credential fill 2>$null) | ForEach-Object {
    if ($_ -match '^password=(.+)$') { $token = $Matches[1] }
}
if (-not $token) { throw '没有拿到 github.com 的凭据，先 git credential 或 gh auth login。' }

$env:GIT_TERMINAL_PROMPT = '0'
$apiHeaders = @{ Authorization = "token $token"; 'User-Agent' = 'AnimeInfo-deploy'; Accept = 'application/vnd.github+json' }

if (-not (Test-Path '.git')) {
    git init -q
    git branch -M main
}
git remote remove origin 2>$null
git remote add origin "https://github.com/$Owner/$Repo.git"

if (-not $KeepRepo) {
    try {
        Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo" -Headers $apiHeaders -Method Get -TimeoutSec 30 | Out-Null
        Write-Host "仓库 $Owner/$Repo 已存在，跳过创建"
    } catch {
        if ($_.Exception.Response.StatusCode.value__ -ne 404) { throw }
        $body = @{
            name        = $Repo
            description = 'AoJnnn / Library - 本地解密的漫画书架'
            private     = $false
            has_issues  = $false
            has_wiki    = $false
            has_projects = $false
        } | ConvertTo-Json
        Invoke-RestMethod -Uri 'https://api.github.com/user/repos' -Headers $apiHeaders -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 60 | Out-Null
        Write-Host "已创建公开仓库 $Owner/$Repo"
    }
}

git add -A
$staged = git diff --cached --numstat | Measure-Object -Line
Write-Host "待提交文件行数（含二进制一行）：$($staged.Lines)"
git diff --cached --name-only | Select-String -Pattern '^(site/pages/|local/|_|__pycache__)' | ForEach-Object {
    throw "不该被提交的文件混进来了：$_"
}

git -c user.name='AoJnnn' -c user.email='wakukuni@outlook.com' commit -qm '漫画书架：加密资源 + 本地解密阅读器' 2>&1 | Out-Null
git push -u origin main 2>&1 | ForEach-Object { if ($_ -match '->|error|rejected|denied') { Write-Host $_ } }

# 开启 GitHub Pages（workflow 构建）
try {
    Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/pages" -Headers $apiHeaders -Method Post -Body (@{ build_type = 'workflow' } | ConvertTo-Json) -ContentType 'application/json' -TimeoutSec 60 | Out-Null
    Write-Host 'Pages 已开启（build_type=workflow）'
} catch {
    $code = $_.Exception.Response.StatusCode.value__
    if ($code -eq 409) { Write-Host 'Pages 之前已经开过了' }
    else { Write-Host "Pages 开启失败：$($_.Exception.Message)" }
}

Write-Host "完成：https://github.com/$Owner/$Repo  站点：https://$($Owner.ToLower()).github.io/$Repo/"
