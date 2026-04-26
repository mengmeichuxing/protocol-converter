param(
    [string]$PythonCommand = "",
    [string]$Target = "",
    [switch]$SkipNpmInstall,
    [switch]$SkipPyInstallerInstall
)

$ErrorActionPreference = "Stop"

function Test-Command {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

function Resolve-PythonCommand {
    param(
        [string]$Preferred
    )

    if ($Preferred) {
        if (-not (Test-Command $Preferred)) {
            throw "未找到 Python 命令: $Preferred"
        }
        return $Preferred
    }

    foreach ($candidate in @("python", "py")) {
        if (Test-Command $candidate) {
            return $candidate
        }
    }

    throw "未找到 Python，请先安装 Python 3 并加入 PATH。"
}

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Join-Path $RootDir "protocol-converter-desktop"
$BridgeScript = Join-Path $RootDir "desktop_bridge.py"
$SidecarDistDir = Join-Path $AppDir "dist-sidecar\windows"
$SidecarWorkDir = Join-Path $AppDir "build-sidecar"
$SidecarSpecDir = Join-Path $AppDir "pyinstaller-spec"
$SidecarExe = Join-Path $SidecarDistDir "protocol-bridge.exe"

if (-not (Test-Path $AppDir -PathType Container)) {
    throw "找不到桌面端目录: $AppDir"
}

if (-not (Test-Path $BridgeScript -PathType Leaf)) {
    throw "找不到 Python 桥接脚本: $BridgeScript"
}

if (-not (Test-Command "npm")) {
    throw "未找到 npm，请先安装 Node.js。"
}

if (-not (Test-Command "cargo")) {
    throw "未找到 cargo，请先安装 Rust 工具链。"
}

if (-not (Test-Command "rustc")) {
    throw "未找到 rustc，请先安装 Rust 工具链。"
}

$PythonCommand = Resolve-PythonCommand $PythonCommand

if (-not $Target) {
    try {
        $Target = (& rustc --print host-tuple).Trim()
    }
    catch {
        $HostLine = (& rustc -Vv | Select-String "host:" | Select-Object -First 1).Line
        if ($HostLine) {
            $Target = $HostLine.Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries)[1]
        }
    }
}

if (-not $Target) {
    throw "无法识别 Rust 目标三元组，请手动传入 -Target。"
}

if ($Target -notlike "*windows*") {
    Write-Warning "当前目标不是 Windows: $Target"
}

New-Item -ItemType Directory -Force -Path $SidecarDistDir | Out-Null
New-Item -ItemType Directory -Force -Path $SidecarWorkDir | Out-Null
New-Item -ItemType Directory -Force -Path $SidecarSpecDir | Out-Null

Write-Host "==> 使用 Python: $PythonCommand"
Write-Host "==> 目标三元组: $Target"
Write-Host "==> 构建 Python sidecar..."

if (-not $SkipPyInstallerInstall) {
    & $PythonCommand -m pip install --upgrade pip pyinstaller
}
else {
    & $PythonCommand -c "import PyInstaller" | Out-Null
}

& $PythonCommand -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --name protocol-bridge `
    --distpath $SidecarDistDir `
    --workpath $SidecarWorkDir `
    --specpath $SidecarSpecDir `
    $BridgeScript

if (-not (Test-Path $SidecarExe -PathType Leaf)) {
    throw "sidecar 构建失败，未生成: $SidecarExe"
}

Write-Host "==> sidecar 已生成: $SidecarExe"

Push-Location $AppDir
try {
    if (-not $SkipNpmInstall) {
        Write-Host "==> 安装前端依赖..."
        npm install
    }

    Write-Host "==> 开始执行 Tauri 打包..."
    npm run tauri build -- --target $Target
}
finally {
    Pop-Location
}

$BundleDir = Join-Path $AppDir "src-tauri\target\$Target\release\bundle"
Write-Host "==> 打包完成，输出目录: $BundleDir"
