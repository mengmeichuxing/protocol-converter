# 协议转换桌面端

基于 `Tauri + Vue 3 + TypeScript` 的桌面工具界面，开发时直接调用项目根目录中的 Python 转换核心，Windows 安装包则内置 Python sidecar。

## 当前界面

当前前端已经整理为精简工具页，只保留实际操作需要的部分：

- 目录区：选择协议目录、输出目录，执行批量导入
- 设备区：查看设备列表，新增、编辑、删除、上下调整顺序
- 输出区：查看生成后的 `配置文件.cfg` 路径和点表文件列表
- 设备弹窗：手动修正协议文件、RTU 名称、地址、通道、串口、协议字符串

## 当前能力

- 批量导入目录中的上位机协议文件
- 自动建议设备参数，并允许手动修改
- 生成 `配置文件.cfg` 和对应点表文件
- 直接打开生成的配置文件和输出目录
- 保存上一次的目录、设备列表和生成结果到本地缓存

## 启动与开发

推荐从项目根目录启动桌面开发版。

Linux:

```bash
./run_desktop.sh
```

Windows PowerShell:

```powershell
.\run_desktop.ps1
```

Windows CMD / 双击启动:

```bat
run_desktop.bat
```

前端单独开发时可在当前目录运行：

```bash
npm install
npm run dev
```

构建前端：

```bash
npm run build
```

## Windows 打包

推荐在 Windows 原生环境执行一键打包脚本：

PowerShell:

```powershell
.\build_tauri_windows.ps1
```

CMD:

```bat
build_tauri_windows.bat
```

这个脚本会自动完成两步：

- 使用 `PyInstaller` 把 `desktop_bridge.py` 打成内置 sidecar
- 调用 `npm run tauri build` 生成 Tauri 安装包

默认产物位置：

- sidecar: `dist-sidecar/windows/protocol-bridge.exe`
- 安装包: `src-tauri/target/x86_64-pc-windows-msvc/release/bundle/`

常见产物通常包括：

- `nsis/*.exe` 安装包
- `msi/*.msi` 安装包

## 目录说明

- `src/`：Vue 前端界面
- `src-tauri/`：Tauri 桌面壳和 Rust 桥接
- `../desktop_bridge.py`：连接 Python 核心能力的桥接脚本

## 运行说明

- 桌面端默认从项目根目录解析协议目录和输出目录初始值
- Rust 会优先调用项目根目录下的 `.venv/bin/python`
- 如果虚拟环境不存在，则回退到系统 `python3` 或 `python`
- Windows 安装包运行时会优先调用内置的 `sidecar/protocol-bridge.exe`，不再依赖系统 Python
- Windows 源码运行时建议准备好 `Node.js`、`Rust`、`Python`，可执行 `.\run_desktop.ps1` 或 `run_desktop.bat`
- Windows 打包配置已启用 `WebView2` bootstrapper 嵌入安装，目标机器通常不需要手动额外安装运行时
