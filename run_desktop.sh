#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${ROOT_DIR}/protocol-converter-desktop"

if [[ ! -d "${APP_DIR}" ]]; then
  echo "找不到桌面端目录: ${APP_DIR}" >&2
  exit 1
fi

need_linux_deps() {
  ! pkg-config --exists glib-2.0
}

if [[ "$(uname -s)" == "Linux" ]] && need_linux_deps; then
  echo "正在安装 Tauri Linux 依赖，可能会要求你输入 sudo 密码..."
  sudo apt update
  sudo apt install -y \
    libwebkit2gtk-4.1-dev \
    build-essential \
    curl \
    wget \
    file \
    libxdo-dev \
    libssl-dev \
    libayatana-appindicator3-dev \
    librsvg2-dev
fi

cd "${APP_DIR}"
npm install
npm run tauri dev
