$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Join-Path $RootDir "protocol-converter-desktop"
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"

function Test-Command {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

if (-not (Test-Path $AppDir -PathType Container)) {
    Write-Error "找不到桌面端目录: $AppDir"
}

if (-not (Test-Command "npm")) {
    Write-Error "未找到 npm，请先安装 Node.js。"
}

if (-not (Test-Command "cargo")) {
    Write-Error "未找到 cargo，请先安装 Rust 工具链。"
}

if (-not (Test-Path $VenvPython -PathType Leaf) -and -not (Test-Command "python")) {
    Write-Error "未找到 Python。请先准备 .venv\\Scripts\\python.exe 或把 python 加入 PATH。"
}

Push-Location $AppDir
try {
    npm install
    npm run tauri dev
}
finally {
    Pop-Location
}
