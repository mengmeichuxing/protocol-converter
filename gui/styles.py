"""主题样式配置"""

from PyQt6.QtGui import QColor, QPalette, QFont
from PyQt6.QtCore import Qt


class Theme:
    """主题颜色配置"""
    
    # 主色调
    PRIMARY = "#2196F3"
    PRIMARY_DARK = "#1976D2"
    PRIMARY_LIGHT = "#BBDEFB"
    
    # 功能色
    SUCCESS = "#4CAF50"
    WARNING = "#FF9800"
    ERROR = "#F44336"
    INFO = "#2196F3"
    
    # 背景色
    BG_PRIMARY = "#FFFFFF"
    BG_SECONDARY = "#F5F5F5"
    BG_CARD = "#FFFFFF"
    BG_HOVER = "#E3F2FD"
    BG_SELECTED = "#BBDEFB"
    
    # 文字色
    TEXT_PRIMARY = "#212121"
    TEXT_SECONDARY = "#757575"
    TEXT_DISABLED = "#BDBDBD"
    
    # 边框
    BORDER = "#E0E0E0"
    BORDER_FOCUS = "#2196F3"
    
    # 深色模式（备用）
    DARK_BG = "#1E1E1E"
    DARK_CARD = "#2D2D2D"
    DARK_TEXT = "#FFFFFF"


class Fonts:
    """字体配置"""
    
    # 中文字体
    FAMILY = "Microsoft YaHei UI"
    FAMILY_FALLBACK = "PingFang SC, Hiragino Sans GB, Noto Sans CJK SC, sans-serif"
    
    @classmethod
    def title(cls) -> QFont:
        return QFont(cls.FAMILY, 16, QFont.Weight.Bold)
    
    @classmethod
    def subtitle(cls) -> QFont:
        return QFont(cls.FAMILY, 10)
    
    @classmethod
    def normal(cls) -> QFont:
        return QFont(cls.FAMILY, 10)
    
    @classmethod
    def small(cls) -> QFont:
        return QFont(cls.FAMILY, 9)
    
    @classmethod
    def mono(cls) -> QFont:
        return QFont("JetBrains Mono, Consolas, monospace", 9)


def get_light_palette() -> QPalette:
    """获取浅色主题调色板"""
    palette = QPalette()
    
    # 窗口背景
    palette.setColor(QPalette.ColorRole.Window, QColor(Theme.BG_SECONDARY))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(Theme.TEXT_PRIMARY))
    
    # 基础背景
    palette.setColor(QPalette.ColorRole.Base, QColor(Theme.BG_PRIMARY))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(Theme.BG_SECONDARY))
    
    # 文字
    palette.setColor(QPalette.ColorRole.Text, QColor(Theme.TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(Theme.TEXT_DISABLED))
    
    # 按钮
    palette.setColor(QPalette.ColorRole.Button, QColor(Theme.BG_PRIMARY))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(Theme.TEXT_PRIMARY))
    
    # 高亮
    palette.setColor(QPalette.ColorRole.Highlight, QColor(Theme.PRIMARY))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    
    return palette


def get_stylesheet() -> str:
    """获取全局样式表"""
    return f"""
    QMainWindow {{
        background-color: {Theme.BG_SECONDARY};
    }}
    
    QGroupBox {{
        font-weight: bold;
        border: 1px solid {Theme.BORDER};
        border-radius: 6px;
        margin-top: 12px;
        padding-top: 12px;
        padding: 12px;
        background-color: {Theme.BG_CARD};
    }}
    
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
        color: {Theme.PRIMARY};
    }}
    
    QPushButton {{
        background-color: {Theme.PRIMARY};
        color: white;
        border: none;
        border-radius: 4px;
        padding: 8px 16px;
        font-weight: bold;
    }}
    
    QPushButton:hover {{
        background-color: {Theme.PRIMARY_DARK};
    }}
    
    QPushButton:pressed {{
        background-color: {Theme.PRIMARY};
    }}
    
    QPushButton:disabled {{
        background-color: {Theme.TEXT_DISABLED};
    }}
    
    QPushButton#secondary {{
        background-color: transparent;
        color: {Theme.TEXT_PRIMARY};
        border: 1px solid {Theme.BORDER};
    }}
    
    QPushButton#secondary:hover {{
        background-color: {Theme.BG_SECONDARY};
    }}
    
    QLineEdit, QComboBox {{
        border: 1px solid {Theme.BORDER};
        border-radius: 4px;
        padding: 6px 10px;
        background-color: {Theme.BG_PRIMARY};
    }}
    
    QLineEdit:focus, QComboBox:focus {{
        border: 2px solid {Theme.PRIMARY};
    }}
    
    QTableWidget {{
        border: 1px solid {Theme.BORDER};
        border-radius: 4px;
        background-color: {Theme.BG_PRIMARY};
        gridline-color: {Theme.BORDER};
    }}
    
    QTableWidget::item {{
        padding: 6px;
        border-bottom: 1px solid {Theme.BORDER};
    }}
    
    QTableWidget::item:selected {{
        background-color: {Theme.BG_SELECTED};
        color: {Theme.TEXT_PRIMARY};
    }}
    
    QTableWidget::item:hover {{
        background-color: {Theme.BG_HOVER};
    }}
    
    QHeaderView::section {{
        background-color: {Theme.BG_SECONDARY};
        padding: 8px;
        border: none;
        border-bottom: 2px solid {Theme.BORDER};
        font-weight: bold;
    }}
    
    QScrollBar:vertical {{
        background-color: {Theme.BG_SECONDARY};
        width: 12px;
        border-radius: 6px;
    }}
    
    QScrollBar::handle:vertical {{
        background-color: {Theme.TEXT_DISABLED};
        border-radius: 6px;
        min-height: 30px;
    }}
    
    QScrollBar::handle:vertical:hover {{
        background-color: {Theme.TEXT_SECONDARY};
    }}
    
    QTextEdit {{
        border: 1px solid {Theme.BORDER};
        border-radius: 4px;
        background-color: #FAFAFA;
        padding: 8px;
    }}
    
    QLabel#title {{
        font-size: 18px;
        font-weight: bold;
        color: {Theme.PRIMARY};
    }}
    
    QLabel#subtitle {{
        font-size: 12px;
        color: {Theme.TEXT_SECONDARY};
    }}
    
    QLabel#success {{
        color: {Theme.SUCCESS};
    }}
    
    QLabel#error {{
        color: {Theme.ERROR};
    }}
    
    QLabel#warning {{
        color: {Theme.WARNING};
    }}
"""
