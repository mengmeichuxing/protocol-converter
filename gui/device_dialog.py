"""设备配置对话框"""

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QGridLayout, QFileDialog, QGroupBox
)

from backend import summarize_protocol_source
from device_defaults import (
    AUTO_PREFIX_RE as AUTO_PREFIX_PATTERN,
    DEVICE_KINDS as SUPPORTED_DEVICE_KINDS,
    PROTOCOL_BY_KIND as DEFAULT_PROTOCOL_BY_KIND,
    build_auto_protocol,
    build_auto_rtu_name,
    detect_device_kind,
    device_kind_from_payload,
    recommend_device_defaults,
)
from .styles import Theme, get_stylesheet


class DeviceDialog(QDialog):
    """设备配置对话框"""

    DEVICE_KINDS = SUPPORTED_DEVICE_KINDS
    PROTOCOL_BY_KIND = DEFAULT_PROTOCOL_BY_KIND
    AUTO_PREFIX_RE = AUTO_PREFIX_PATTERN

    def __init__(self, parent=None, initial=None, existing_devices=None, current_index=None):
        super().__init__(parent)
        self.initial = initial or {}
        self.existing_devices = list(existing_devices or [])
        self.current_index = current_index
        self.result = None
        self._loading_initial = False
        self._last_auto_name = ""
        self._last_auto_protocol = ""
        self._last_auto_channel = ""
        self._last_auto_com = ""
        self._last_auto_address = ""
        self._setup_ui()
        self._load_initial()
        
    def _setup_ui(self):
        self.setWindowTitle("配置设备")
        self.setMinimumWidth(620)
        self.setStyleSheet(get_stylesheet())
        
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # === 协议文件 ===
        file_group = QGroupBox("协议文件")
        file_layout = QVBoxLayout(file_group)
        
        file_row = QHBoxLayout()
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("选择 .xlsx 或 .csv 文件")
        self.source_edit.textChanged.connect(self._on_source_changed)
        file_row.addWidget(self.source_edit)
        
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("secondary")
        browse_btn.setFixedWidth(80)
        browse_btn.clicked.connect(self._browse_file)
        file_row.addWidget(browse_btn)
        file_layout.addLayout(file_row)
        
        self.file_info_label = QLabel("请选择协议文件")
        self.file_info_label.setStyleSheet(f"color: {Theme.TEXT_SECONDARY};")
        file_layout.addWidget(self.file_info_label)
        
        layout.addWidget(file_group)
        
        # === 基础信息 ===
        basic_group = QGroupBox("基础信息")
        basic_layout = QGridLayout(basic_group)
        basic_layout.setSpacing(12)
        
        # RTU名称、地址
        basic_layout.addWidget(QLabel("RTU名称:"), 0, 0)
        self.name_edit = QLineEdit()
        basic_layout.addWidget(self.name_edit, 0, 1)
        
        basic_layout.addWidget(QLabel("RTU地址:"), 0, 2)
        self.address_edit = QLineEdit()
        self.address_edit.setFixedWidth(80)
        self.address_edit.setText("01")
        basic_layout.addWidget(self.address_edit, 0, 3)
        
        # 通道、串口
        basic_layout.addWidget(QLabel("通道名:"), 1, 0)
        self.channel_edit = QLineEdit()
        self.channel_edit.setText("CH01")
        basic_layout.addWidget(self.channel_edit, 1, 1)

        basic_layout.addWidget(QLabel("串口号:"), 1, 2)
        self.com_edit = QLineEdit()
        self.com_edit.setText("COM1")
        self.com_edit.setFixedWidth(80)
        basic_layout.addWidget(self.com_edit, 1, 3)

        # 协议字符串
        basic_layout.addWidget(QLabel("协议字符串:"), 2, 0)
        self.protocol_edit = QLineEdit()
        basic_layout.addWidget(self.protocol_edit, 2, 1, 1, 3)
        
        layout.addWidget(basic_group)
        
        # === 底部按钮 ===
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)
        
        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color: {Theme.ERROR};")
        btn_layout.addWidget(self.error_label)
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("secondary")
        cancel_btn.setMinimumWidth(96)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        confirm_btn = QPushButton("确定")
        confirm_btn.setMinimumWidth(96)
        confirm_btn.clicked.connect(self._on_confirm)
        btn_layout.addWidget(confirm_btn)
        
        layout.addLayout(btn_layout)
        
    def _load_initial(self):
        """加载初始值"""
        if not self.initial:
            return

        self._loading_initial = True
        self.source_edit.setText(self.initial.get("source_path", ""))
        self.name_edit.setText(self.initial.get("rtu_name", ""))
        self.address_edit.setText(self.initial.get("rtu_address", "01"))
        self.channel_edit.setText(self.initial.get("channel_name", "CH01"))
        self.com_edit.setText(self.initial.get("com_no", "COM1"))
        self.protocol_edit.setText(self.initial.get("rtu_protocol", ""))
        self._loading_initial = False
        self._sync_auto_tracking()
        
        # 如果有点数信息，显示出来
        total = self.initial.get("total_points", 0)
        if total > 0:
            yc = self.initial.get("yc_points", 0)
            yx = self.initial.get("yx_points", 0)
            self.file_info_label.setText(f"✓ 已识别点数：{total}（遥测 {yc} / 遥信 {yx}）")
            self.file_info_label.setStyleSheet(f"color: {Theme.SUCCESS};")
        
    def _browse_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择协议文件", "",
            "协议文件 (*.xlsx *.csv);;Excel (*.xlsx);;CSV (*.csv);;所有文件 (*.*)"
        )
        if file_path:
            self.source_edit.setText(file_path)
                
    def _on_source_changed(self, path):
        """源文件路径变化时更新点数信息"""
        path = path.strip()
        if not path:
            self.file_info_label.setText("请选择协议文件")
            self.file_info_label.setStyleSheet(f"color: {Theme.TEXT_SECONDARY};")
            return
            
        if not Path(path).is_file():
            self.file_info_label.setText("✗ 文件不存在")
            self.file_info_label.setStyleSheet(f"color: {Theme.ERROR};")
            return
            
        try:
            summary = summarize_protocol_source(path)
            self.file_info_label.setText(
                f"✓ 已识别点数：{summary.total_points}（遥测 {summary.yc_points} / 遥信 {summary.yx_points}）"
            )
            self.file_info_label.setStyleSheet(f"color: {Theme.SUCCESS};")
            if not self._loading_initial:
                self._apply_detected_defaults()
        except Exception as e:
            self.file_info_label.setText(f"✗ 解析失败：{e}")
            self.file_info_label.setStyleSheet(f"color: {Theme.ERROR};")

    def _detect_device_kind(self, *texts):
        return detect_device_kind(*texts)

    def _device_kind_from_payload(self, device):
        return device_kind_from_payload(device)

    def _recommended_defaults(self, source_path):
        return recommend_device_defaults(
            self.existing_devices,
            source_path,
            current_index=self.current_index,
        )

    def _build_auto_rtu_name(self, source_path):
        return build_auto_rtu_name(
            source_path,
            self.existing_devices,
            current_index=self.current_index,
        )

    def _build_auto_protocol(self, source_path):
        return build_auto_protocol(source_path, self.name_edit.text())

    def _apply_detected_defaults(self):
        source_path = self.source_edit.text().strip()
        auto_defaults = self._recommended_defaults(source_path)
        auto_name = auto_defaults.get("rtu_name", "")
        auto_protocol = auto_defaults.get("rtu_protocol", "")
        auto_channel = auto_defaults.get("channel_name", "")
        auto_com = auto_defaults.get("com_no", "")
        auto_address = auto_defaults.get("rtu_address", "")

        current_name = self.name_edit.text().strip()
        if auto_name and (not current_name or current_name == self._last_auto_name):
            self.name_edit.setText(auto_name)

        current_protocol = self.protocol_edit.text().strip()
        if auto_protocol and (not current_protocol or current_protocol == self._last_auto_protocol):
            self.protocol_edit.setText(auto_protocol)

        current_channel = self.channel_edit.text().strip()
        if auto_channel and (not current_channel or current_channel == self._last_auto_channel):
            self.channel_edit.setText(auto_channel)

        current_com = self.com_edit.text().strip()
        if auto_com and (not current_com or current_com == self._last_auto_com):
            self.com_edit.setText(auto_com)

        current_address = self.address_edit.text().strip()
        if auto_address and (not current_address or current_address == self._last_auto_address):
            self.address_edit.setText(auto_address)

        self._last_auto_name = auto_name
        self._last_auto_protocol = auto_protocol
        self._last_auto_channel = auto_channel
        self._last_auto_com = auto_com
        self._last_auto_address = auto_address

    def _sync_auto_tracking(self):
        source_path = self.source_edit.text().strip()
        auto_defaults = self._recommended_defaults(source_path)
        auto_name = auto_defaults.get("rtu_name", "")
        auto_protocol = auto_defaults.get("rtu_protocol", "")
        self._last_auto_name = auto_name if self.name_edit.text().strip() == auto_name else ""
        self._last_auto_protocol = auto_protocol if self.protocol_edit.text().strip() == auto_protocol else ""

        if self.initial.get("_auto_assignment", True):
            self._last_auto_channel = self.channel_edit.text().strip()
            self._last_auto_com = self.com_edit.text().strip()
            self._last_auto_address = self.address_edit.text().strip()
        else:
            self._last_auto_channel = ""
            self._last_auto_com = ""
            self._last_auto_address = ""

    def _on_confirm(self):
        # 验证
        source_path = self.source_edit.text().strip()
        channel_name = self.channel_edit.text().strip()
        com_no = self.com_edit.text().strip()
        rtu_name = self.name_edit.text().strip()
        rtu_address = self.address_edit.text().strip()
        rtu_protocol = self.protocol_edit.text().strip()
        
        if not source_path:
            self.error_label.setText("请选择协议文件")
            return
        if not Path(source_path).is_file():
            self.error_label.setText("协议文件不存在")
            return
        if not rtu_name:
            self.error_label.setText("RTU名称不能为空")
            self.name_edit.setFocus()
            return
        if not rtu_address:
            self.error_label.setText("RTU地址不能为空")
            return
        if not rtu_protocol:
            self.error_label.setText("协议字符串不能为空")
            self.protocol_edit.setFocus()
            return
        if not channel_name or not com_no:
            self.error_label.setText("通道名和串口号不能为空")
            return

        auto_defaults = self._recommended_defaults(source_path)

        # 收集结果
        self.result = {
            "source_path": source_path,
            "channel_name": channel_name,
            "com_no": com_no,
            "rtu_name": rtu_name,
            "rtu_address": rtu_address,
            "rtu_protocol": rtu_protocol,
            "_auto_assignment": (
                channel_name == auto_defaults.get("channel_name", "")
                and com_no == auto_defaults.get("com_no", "")
                and rtu_address == auto_defaults.get("rtu_address", "")
            ),
        }
        
        self.accept()
