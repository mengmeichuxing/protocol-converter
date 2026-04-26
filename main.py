#!/usr/bin/env python3
"""
通讯协议汇总工具 - PyQt6 版本
iDSCom 智能通信处理机配置生成器
"""

import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from gui import MainWindow
from gui.styles import get_light_palette


def main():
    # 启用高分屏支持
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    
    app = QApplication(sys.argv)
    
    # 设置全局字体
    font = QFont("Microsoft YaHei UI", 10)
    if not QFont(font).exactMatch():
        # 备用字体
        font = QFont("PingFang SC", 10)
    if not QFont(font).exactMatch():
        font = QFont("Noto Sans CJK SC", 10)
    if not QFont(font).exactMatch():
        font = QFont("WenQuanYi Micro Hei", 10)
    app.setFont(font)
    
    # 设置调色板
    app.setPalette(get_light_palette())
    
    # 创建主窗口
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
