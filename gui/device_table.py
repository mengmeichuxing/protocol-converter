"""设备列表表格组件"""

from pathlib import Path
from PyQt6.QtWidgets import (
    QTableWidget, QTableWidgetItem, QAbstractItemView, 
    QHeaderView, QWidget, QHBoxLayout, QPushButton, QLabel
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont

from .styles import Theme, Fonts


class DeviceTable(QTableWidget):
    """设备列表表格"""
    
    # 信号
    edit_requested = pyqtSignal(int)  # 编辑请求，参数为行索引
    delete_requested = pyqtSignal(int)  # 删除请求
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self.devices = []
        
    def _setup_ui(self):
        """设置UI"""
        # 列设置
        columns = [
            ("#", 40),
            ("通道", 60),
            ("串口", 60),
            ("RTU名称", 150),
            ("地址", 50),
            ("协议", 120),
            ("总点数", 60),
            ("遥测/遥信", 80),
            ("协议文件", 200),
        ]
        
        self.setColumnCount(len(columns))
        for i, (header, width) in enumerate(columns):
            self.setHorizontalHeaderItem(i, QTableWidgetItem(header))
            self.setColumnWidth(i, width)
        
        # 表头样式
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)  # RTU名称可拉伸
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)  # 协议文件可拉伸
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # 行设置
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.setMinimumHeight(220)
        self.setRowHeight(0, 32)
        
        # 样式
        self.setStyleSheet(f"""
            QTableWidget {{
                border: 1px solid {Theme.BORDER};
                border-radius: 6px;
                background-color: {Theme.BG_PRIMARY};
            }}
            QTableWidget::item {{
                padding: 6px;
                border-bottom: 1px solid {Theme.BORDER};
            }}
            QTableWidget::item:selected {{
                background-color: {Theme.PRIMARY_LIGHT};
                color: {Theme.TEXT_PRIMARY};
            }}
            QHeaderView::section {{
                background-color: {Theme.BG_SECONDARY};
                padding: 8px;
                border: none;
                border-bottom: 2px solid {Theme.BORDER};
                font-weight: bold;
            }}
        """)
        
        # 双击编辑
        self.doubleClicked.connect(self._on_double_click)
        
    def _on_double_click(self, index):
        """双击编辑"""
        self.edit_requested.emit(index.row())
        
    def set_devices(self, devices):
        """设置设备列表数据"""
        self.devices = devices
        self.clearContents()
        self.setRowCount(len(devices))
        
        for i, device in enumerate(devices):
            # 序号
            self.setItem(i, 0, self._create_item(str(i + 1), center=True))
            # 通道
            self.setItem(i, 1, self._create_item(device.get("channel_name", ""), center=True))
            # 串口
            self.setItem(i, 2, self._create_item(device.get("com_no", ""), center=True))
            # RTU名称
            self.setItem(i, 3, self._create_item(device.get("rtu_name", "")))
            # 地址
            self.setItem(i, 4, self._create_item(device.get("rtu_address", ""), center=True))
            # 协议（简化显示）
            protocol = device.get("rtu_protocol", "")
            if protocol:
                protocol = protocol.split(",")[0]
                if len(protocol) > 15:
                    protocol = protocol[:15] + "..."
            self.setItem(i, 5, self._create_item(protocol))
            # 总点数
            total = device.get("total_points", 0)
            item = self._create_item(str(total), center=True)
            if total > 0:
                item.setForeground(Qt.GlobalColor.darkGreen)
            self.setItem(i, 6, item)
            # 遥测/遥信
            yc = device.get("yc_points", 0)
            yx = device.get("yx_points", 0)
            self.setItem(i, 7, self._create_item(f"{yc}/{yx}", center=True))
            # 协议文件
            source = device.get("source_path", "")
            filename = Path(source).name if source else ""
            self.setItem(i, 8, self._create_item(filename))
            
    def _create_item(self, text, center=False):
        """创建表格项"""
        item = QTableWidgetItem(text)
        if center:
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item
        
    def get_selected_index(self):
        """获取选中的行索引"""
        indexes = self.selectedIndexes()
        return indexes[0].row() if indexes else None
        
    def select_row(self, index):
        """选中指定行"""
        if 0 <= index < self.rowCount():
            self.selectRow(index)
            item = self.item(index, 0)
            if item is not None:
                self.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)
            
    def keyPressEvent(self, event):
        """键盘事件"""
        if event.key() == Qt.Key.Key_Delete:
            selected = self.get_selected_index()
            if selected is not None:
                self.delete_requested.emit(selected)
        else:
            super().keyPressEvent(event)


class DeviceToolbar(QWidget):
    """设备列表工具栏"""
    
    add_clicked = pyqtSignal()
    edit_clicked = pyqtSignal()
    delete_clicked = pyqtSignal()
    move_up_clicked = pyqtSignal()
    move_down_clicked = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        
    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        
        # 计数标签
        self.count_label = QLabel("0 台设备")
        self.count_label.setStyleSheet(f"color: {Theme.TEXT_SECONDARY};")
        layout.addWidget(self.count_label)
        
        layout.addStretch()
        
        # 按钮
        btn_style = f"""
            QPushButton {{
                padding: 6px 12px;
                border-radius: 4px;
                font-weight: bold;
            }}
        """
        
        add_btn = QPushButton("➕ 新增")
        add_btn.clicked.connect(self.add_clicked.emit)
        layout.addWidget(add_btn)
        
        edit_btn = QPushButton("✏️ 编辑")
        edit_btn.setObjectName("secondary")
        edit_btn.clicked.connect(self.edit_clicked.emit)
        layout.addWidget(edit_btn)
        
        delete_btn = QPushButton("🗑️ 删除")
        delete_btn.setObjectName("secondary")
        delete_btn.clicked.connect(self.delete_clicked.emit)
        layout.addWidget(delete_btn)
        
        up_btn = QPushButton("↑")
        up_btn.setFixedWidth(36)
        up_btn.setObjectName("secondary")
        up_btn.clicked.connect(self.move_up_clicked.emit)
        layout.addWidget(up_btn)
        
        down_btn = QPushButton("↓")
        down_btn.setFixedWidth(36)
        down_btn.setObjectName("secondary")
        down_btn.clicked.connect(self.move_down_clicked.emit)
        layout.addWidget(down_btn)
        
    def set_count(self, count):
        """设置设备计数"""
        self.count_label.setText(f"{count} 台设备" if count > 0 else "暂无设备")
