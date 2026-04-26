"""主窗口"""

import os
import queue
import subprocess
import threading
from pathlib import Path
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QLabel, QPushButton, QLineEdit, QFileDialog, 
    QMessageBox, QGroupBox, QDialog,
    QFrame, QProgressBar
)
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices, QFont

from backend import (
    ChannelSpec, RtuSpec, IDSComSettings,
    build_idscom_config, write_text_file, ProtocolCoreError,
    preview_point_table_filenames,
)
from device_defaults import (
    build_auto_protocol,
    build_auto_rtu_name,
    detect_device_kind,
    device_kind_from_payload,
    assign_transport_defaults,
)
from .styles import Fonts, get_stylesheet
from .device_dialog import DeviceDialog
from .device_table import DeviceTable, DeviceToolbar


DEFAULT_CFG_FILENAME = "配置文件.cfg"


class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("通讯协议汇总工具")
        self.setMinimumSize(1100, 750)
        
        # 数据
        self.devices = []
        self.worker_thread = None
        self.result_queue = queue.Queue()
        self.log_file_path = self._build_log_file_path()
        
        # 设置样式
        self.setStyleSheet(get_stylesheet())
        
        self._setup_ui()
        self._setup_shortcuts()

    def _build_log_file_path(self):
        """构建应用日志文件路径"""
        return Path(__file__).resolve().parent.parent / "protocol_converter.log"
        
    def _setup_ui(self):
        """设置UI"""
        # 中央部件
        central = QWidget()
        self.setCentralWidget(central)
        
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(16)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # === 标题栏 ===
        header = QHBoxLayout()
        
        title_layout = QVBoxLayout()
        title = QLabel("通讯协议汇总工具")
        title.setObjectName("title")
        title.setFont(Fonts.title())
        title_layout.addWidget(title)
        
        header.addLayout(title_layout)
        header.addStretch()
        
        main_layout.addLayout(header)

        # === 协议目录 ===
        protocol_group = QGroupBox("协议目录")
        protocol_layout = QVBoxLayout(protocol_group)

        protocol_row = QHBoxLayout()
        self.protocol_dir_edit = QLineEdit()
        self.protocol_dir_edit.setPlaceholderText("选择包含上位机协议 .xlsx 的文件夹...")
        protocol_row.addWidget(self.protocol_dir_edit)

        protocol_browse_btn = QPushButton("选择目录")
        protocol_browse_btn.setObjectName("secondary")
        protocol_browse_btn.setFixedWidth(100)
        protocol_browse_btn.clicked.connect(self._select_protocol_dir)
        protocol_row.addWidget(protocol_browse_btn)

        protocol_import_btn = QPushButton("批量导入")
        protocol_import_btn.setFixedWidth(100)
        protocol_import_btn.clicked.connect(self._batch_import_protocols)
        protocol_row.addWidget(protocol_import_btn)

        protocol_layout.addLayout(protocol_row)

        main_layout.addWidget(protocol_group)
        
        # === 输出目录 ===
        output_group = QGroupBox("输出目录")
        output_layout = QVBoxLayout(output_group)
        
        output_row = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("选择输出目录...")
        output_row.addWidget(self.dir_edit)
        
        browse_btn = QPushButton("选择目录")
        browse_btn.setObjectName("secondary")
        browse_btn.setFixedWidth(100)
        browse_btn.clicked.connect(self._select_output_dir)
        output_row.addWidget(browse_btn)
        
        output_layout.addLayout(output_row)
        
        main_layout.addWidget(output_group)
        
        # === 设备列表 ===
        device_group = QGroupBox("设备列表")
        device_layout = QVBoxLayout(device_group)
        device_layout.setSpacing(8)
        
        # 工具栏
        self.toolbar = DeviceToolbar()
        self.toolbar.add_clicked.connect(self._add_device)
        self.toolbar.edit_clicked.connect(self._edit_device)
        self.toolbar.delete_clicked.connect(self._remove_device)
        self.toolbar.move_up_clicked.connect(lambda: self._move_device(-1))
        self.toolbar.move_down_clicked.connect(lambda: self._move_device(1))
        device_layout.addWidget(self.toolbar)
        
        # 表格
        self.device_table = DeviceTable()
        self.device_table.edit_requested.connect(self._edit_device_at)
        self.device_table.delete_requested.connect(self._remove_device_at)
        device_layout.addWidget(self.device_table)
        
        # 生成按钮区域
        action_frame = QFrame()
        action_layout = QVBoxLayout(action_frame)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)
        
        # 进度条
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        action_layout.addWidget(self.progress)
        
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(10)
        action_row.addStretch()

        open_log_btn = QPushButton("打开日志")
        open_log_btn.setObjectName("secondary")
        open_log_btn.clicked.connect(self._open_log_file)
        action_row.addWidget(open_log_btn)

        # 打开目录按钮
        open_btn = QPushButton("打开目录")
        open_btn.setObjectName("secondary")
        open_btn.clicked.connect(self._open_output_dir)
        action_row.addWidget(open_btn)
        
        # 生成按钮
        self.generate_btn = QPushButton("生成配置")
        self.generate_btn.setFont(QFont(Fonts.FAMILY, 12, QFont.Weight.Bold))
        self.generate_btn.setMinimumHeight(48)
        self.generate_btn.clicked.connect(self._start_generation)
        action_row.addWidget(self.generate_btn)
        action_layout.addLayout(action_row)
        
        main_layout.addWidget(device_group, 1)
        main_layout.addWidget(action_frame)
        
        # 初始日志
        self._log("程序已启动，请添加设备后生成配置", "info")
        
    def _setup_shortcuts(self):
        """设置快捷键"""
        from PyQt6.QtGui import QShortcut, QKeySequence
        
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._add_device)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self._edit_device)
        
    def _select_output_dir(self):
        """选择输出目录"""
        current = self.dir_edit.text() or os.getcwd()
        selected = QFileDialog.getExistingDirectory(self, "选择输出目录", current)
        if selected:
            self.dir_edit.setText(selected)
            self._log(f"输出目录: {selected}")

    def _select_protocol_dir(self):
        """选择协议目录"""
        current = self.protocol_dir_edit.text() or os.getcwd()
        selected = QFileDialog.getExistingDirectory(self, "选择协议目录", current)
        if selected:
            self.protocol_dir_edit.setText(selected)
            self._log(f"协议目录: {selected}")
            
    def _open_output_dir(self):
        """打开输出目录"""
        output_dir = self.dir_edit.text().strip()
        path = Path(output_dir).expanduser() if output_dir else Path.cwd()
        self._open_path(path, "目录")

    def _open_log_file(self):
        """打开日志文件"""
        self._ensure_log_file_exists()
        self._open_path(self.log_file_path, "日志文件")

    def _open_path(self, path, target_label):
        """使用系统默认程序打开文件或目录"""
        try:
            resolved_path = path.expanduser().resolve()
        except OSError:
            resolved_path = path.expanduser()

        if not resolved_path.exists():
            QMessageBox.warning(self, "提示", f"{target_label}不存在：\n{resolved_path}")
            return

        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved_path))):
            return

        try:
            if os.name == "nt":
                os.startfile(str(resolved_path))
            elif os.uname().sysname == "Darwin":
                subprocess.Popen(["open", str(resolved_path)])
            else:
                subprocess.Popen(["xdg-open", str(resolved_path)])
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开{target_label}失败：\n{e}")

    def _ensure_log_file_exists(self):
        """确保日志文件存在"""
        try:
            self.log_file_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_file_path.touch(exist_ok=True)
        except OSError:
            pass
            
    def _default_device_for(self, devices):
        """获取默认设备配置"""
        defaults = assign_transport_defaults([*devices, {"source_path": ""}])
        if not defaults:
            return {
                "channel_name": "CH01",
                "com_no": "COM1",
                "rtu_address": "01",
            }
        return defaults[-1]

    def _default_device(self):
        return self._default_device_for(self.devices)

    def _apply_auto_assignments_to(self, devices):
        defaults = assign_transport_defaults(devices)
        for device, auto_defaults in zip(devices, defaults):
            if device.get("_auto_assignment", True):
                device.update(auto_defaults)

    def _expand_device_list_area(self):
        """保留接口，当前布局不再需要额外调整"""
        return

    def _normalize_source_path(self, source_path):
        path = Path(source_path).expanduser()
        try:
            return str(path.resolve())
        except OSError:
            return str(path)

    def _detect_device_kind(self, *texts):
        return detect_device_kind(*texts)

    def _device_kind_from_payload(self, device):
        return device_kind_from_payload(device)

    def _build_auto_rtu_name_for_devices(self, source_path, devices):
        return build_auto_rtu_name(source_path, devices)

    def _build_auto_protocol_for_path(self, source_path, fallback_name=""):
        return build_auto_protocol(source_path, fallback_name)

    def _iter_importable_protocol_files(self, folder_path):
        for path in sorted(folder_path.iterdir(), key=lambda item: item.name.lower()):
            if not path.is_file() or path.suffix.lower() != ".xlsx":
                continue
            if "上位机" not in path.stem:
                continue
            yield path

    def _batch_import_protocols(self):
        """批量导入协议目录中的上位机协议文件"""
        folder_text = self.protocol_dir_edit.text().strip()
        if not folder_text:
            QMessageBox.critical(self, "错误", "请先选择协议目录")
            return

        folder_path = Path(folder_text).expanduser()
        if not folder_path.is_dir():
            QMessageBox.critical(self, "错误", "协议目录不存在")
            return

        working_devices = [device.copy() for device in self.devices]
        existing_sources = {
            self._normalize_source_path(device.get("source_path", ""))
            for device in working_devices
            if device.get("source_path", "")
        }
        imported_devices = []

        for path in self._iter_importable_protocol_files(folder_path):
            source_key = self._normalize_source_path(path)
            if source_key in existing_sources:
                continue

            auto_name = self._build_auto_rtu_name_for_devices(path, working_devices)
            auto_protocol = self._build_auto_protocol_for_path(path, auto_name)
            if not auto_protocol:
                continue

            try:
                from backend import summarize_protocol_source
                summary = summarize_protocol_source(path)
            except Exception:
                continue

            defaults = self._default_device_for(working_devices)
            device = {
                "source_path": str(path),
                "channel_name": defaults["channel_name"],
                "com_no": defaults["com_no"],
                "rtu_name": auto_name,
                "rtu_address": defaults["rtu_address"],
                "rtu_protocol": auto_protocol,
                "total_points": summary.total_points,
                "yc_points": summary.yc_points,
                "yx_points": summary.yx_points,
                "_auto_assignment": True,
            }
            working_devices.append(device)
            existing_sources.add(source_key)
            imported_devices.append(device)

        if not imported_devices:
            self._log("未发现可导入的上位机协议 .xlsx 文件", "warning")
            return

        previous_count = len(self.devices)
        self._apply_auto_assignments_to(working_devices)
        self.devices = working_devices

        if previous_count == 0 and not self.dir_edit.text():
            self.dir_edit.setText(str(folder_path))
            self._log(f"自动设置输出目录: {folder_path}")

        self._refresh_table()
        self._expand_device_list_area()
        self.device_table.select_row(len(self.devices) - 1)
        for device in imported_devices:
            self._log(
                f"✓ 已读取: {Path(device['source_path']).name} -> {device['rtu_name']} ({device['total_points']}点)",
                "success",
            )
        self._log(f"批量导入完成，共导入 {len(imported_devices)} 个协议文件", "header")
        
    def _add_device(self):
        """添加设备"""
        dialog = DeviceDialog(
            self,
            self._default_device(),
            existing_devices=self.devices,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
            
        device = dialog.result
        
        # 获取点数统计
        try:
            from backend import summarize_protocol_source
            summary = summarize_protocol_source(device["source_path"])
            device["total_points"] = summary.total_points
            device["yc_points"] = summary.yc_points
            device["yx_points"] = summary.yx_points
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取协议文件失败：\n{e}")
            return
            
        self.devices.append(device)
        self._apply_auto_assignments_to(self.devices)
        
        # 自动设置输出目录（首次）
        if len(self.devices) == 1 and not self.dir_edit.text():
            output_dir = Path(device["source_path"]).parent
            self.dir_edit.setText(str(output_dir))
            self._log(f"自动设置输出目录: {output_dir}")
            
        self._refresh_table()
        self._expand_device_list_area()
        self._log(f"✓ 已添加: {device['rtu_name']} ({device['total_points']}点)", "success")
        
        # 选中新添加的行
        self.device_table.select_row(len(self.devices) - 1)
        
    def _edit_device(self):
        """编辑选中设备"""
        index = self.device_table.get_selected_index()
        if index is None:
            QMessageBox.information(self, "提示", "请先选择一个设备")
            return
        self._edit_device_at(index)
        
    def _edit_device_at(self, index):
        """编辑指定索引的设备"""
        if index < 0 or index >= len(self.devices):
            return
            
        dialog = DeviceDialog(
            self,
            self.devices[index],
            existing_devices=self.devices,
            current_index=index,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
            
        device = dialog.result
        
        # 获取点数统计
        try:
            from backend import summarize_protocol_source
            summary = summarize_protocol_source(device["source_path"])
            device["total_points"] = summary.total_points
            device["yc_points"] = summary.yc_points
            device["yx_points"] = summary.yx_points
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取协议文件失败：\n{e}")
            return
            
        self.devices[index] = device
        self._apply_auto_assignments_to(self.devices)
        self._refresh_table()
        self._expand_device_list_area()
        self._log(f"✓ 已更新: {device['rtu_name']}", "success")
        self.device_table.select_row(index)
        
    def _remove_device(self):
        """删除选中设备"""
        index = self.device_table.get_selected_index()
        if index is None:
            QMessageBox.information(self, "提示", "请先选择一个设备")
            return
        self._remove_device_at(index)
        
    def _remove_device_at(self, index):
        """删除指定索引的设备"""
        if index < 0 or index >= len(self.devices):
            return
            
        device = self.devices[index]
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定删除设备「{device['rtu_name']}」吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply != QMessageBox.StandardButton.Yes:
            return
            
        self.devices.pop(index)
        self._apply_auto_assignments_to(self.devices)
        self._refresh_table()
        self._log(f"已删除: {device['rtu_name']}", "warning")
        
        # 选中下一行或上一行
        if self.devices:
            new_index = min(index, len(self.devices) - 1)
            self.device_table.select_row(new_index)
            
    def _move_device(self, offset):
        """移动设备顺序"""
        index = self.device_table.get_selected_index()
        if index is None:
            return
            
        target = index + offset
        if target < 0 or target >= len(self.devices):
            return
            
        self.devices[index], self.devices[target] = self.devices[target], self.devices[index]
        self._apply_auto_assignments_to(self.devices)
        self._refresh_table()
        self.device_table.select_row(target)
        self._log("已调整设备顺序")
        
    def _refresh_table(self):
        """刷新设备列表和预览信息"""
        self.device_table.set_devices(self.devices)
        self.toolbar.set_count(len(self.devices))

    def _preview_point_table_filenames(self):
        """生成与后端一致的点表文件名预览"""
        source_paths = [device.get("source_path", "") for device in self.devices if device.get("source_path", "")]
        try:
            return preview_point_table_filenames(source_paths)
        except Exception:
            return []
        
    def _start_generation(self):
        """开始生成配置"""
        if self.worker_thread and self.worker_thread.is_alive():
            QMessageBox.information(self, "提示", "任务进行中，请稍候")
            return
            
        output_dir = self.dir_edit.text().strip()
        if not output_dir:
            QMessageBox.critical(self, "错误", "请先选择输出目录")
            return
        if not self.devices:
            QMessageBox.critical(self, "错误", "请至少添加一个设备")
            return
            
        output_path = Path(output_dir).expanduser()
        if not output_path.exists():
            try:
                output_path.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                QMessageBox.critical(self, "错误", f"无法创建输出目录：\n{e}")
                return
                
        cfg_path = output_path / DEFAULT_CFG_FILENAME
        
        payload = {
            "cfg_path": str(cfg_path),
            "output_dir": str(output_path),
            "settings": IDSComSettings(),
            "devices": [d.copy() for d in self.devices],
        }
        
        # UI 状态
        self.generate_btn.setEnabled(False)
        self.generate_btn.setText("生成中...")
        self.progress.show()
        
        self._log(f"开始生成配置 ({len(self.devices)} 个设备)...", "header")
        
        # 启动后台线程
        self.worker_thread = threading.Thread(
            target=self._generate_worker,
            args=(payload,),
            daemon=True
        )
        self.worker_thread.start()
        
        # 定时检查结果
        self._check_timer = QTimer(self)
        self._check_timer.timeout.connect(self._check_result)
        self._check_timer.start(100)
        
    def _generate_worker(self, payload):
        """后台生成任务"""
        try:
            channels, rtus = self._build_specs(payload["devices"])
            outputs = build_idscom_config(
                channels=channels,
                rtus=rtus,
                settings=payload["settings"]
            )
            
            write_text_file(payload["cfg_path"], outputs.cfg_text)
            point_table_paths = []
            output_dir = Path(payload["output_dir"])
            for filename, content in outputs.point_tables.items():
                point_table_path = output_dir / filename
                write_text_file(point_table_path, content, encoding="utf-8-sig")
                point_table_paths.append(str(point_table_path))
            
            self.result_queue.put({
                "status": "success",
                "cfg_path": payload["cfg_path"],
                "point_tables": point_table_paths,
            })
        except Exception as e:
            self.result_queue.put({"status": "error", "message": str(e)})
            
    def _check_result(self):
        """检查生成结果"""
        try:
            result = self.result_queue.get_nowait()
        except queue.Empty:
            return
            
        # 停止检查
        self._check_timer.stop()
        
        # 恢复 UI
        self.generate_btn.setEnabled(True)
        self.generate_btn.setText("生成配置")
        self.progress.hide()
        
        if result["status"] == "success":
            self._log("✓ 生成完成！", "success")
            msg = f"<b>配置文件：</b><br>{result['cfg_path']}<br><br>"
            point_tables = result.get("point_tables", [])
            msg += f"<b>点表文件 ({len(point_tables)} 个)：</b><br>"
            msg += "<br>".join(point_tables) if point_tables else "未生成点表文件"
            QMessageBox.information(self, "完成", msg)
        else:
            self._log(f"✗ 失败: {result['message']}", "error")
            QMessageBox.critical(self, "错误", f"生成失败：<br>{result['message']}")
            
    def _build_specs(self, device_payload):
        """构建设备规格"""
        ordered_payload = sorted(
            device_payload,
            key=lambda device: self._channel_sort_key(device.get("channel_name", "")),
        )
        channel_order = []
        channel_com_map = {}
        
        for device in ordered_payload:
            ch_name = device["channel_name"].strip()
            com_no = device["com_no"].strip()
            
            if ch_name not in channel_com_map:
                channel_order.append(ch_name)
                channel_com_map[ch_name] = com_no
            elif channel_com_map[ch_name] != com_no:
                raise ProtocolCoreError(f"通道 {ch_name} 配置了多个串口")
                
        channels = [
            ChannelSpec(channel_name=name, com_no=channel_com_map[name])
            for name in channel_order
        ]
        
        rtus = []
        for device in ordered_payload:
            seq_raw = device.get("comm_status_seq", "").strip()
            seq = int(seq_raw) if seq_raw.isdigit() else (seq_raw or None)
            
            rtus.append(RtuSpec(
                source_path=device["source_path"].strip(),
                channel_name=device["channel_name"].strip(),
                rtu_name=device["rtu_name"].strip(),
                rtu_desc=device.get("rtu_desc", "").strip() or None,
                rtu_address=device["rtu_address"].strip(),
                rtu_protocol=device["rtu_protocol"].strip(),
                zf_rtu_id=device.get("zf_rtu_id", "").strip() or None,
                point_prefix=device.get("point_prefix", "").strip(),
                comm_status_seq=seq,
            ))
            
        return channels, rtus

    def _channel_sort_key(self, channel_name):
        text = str(channel_name or "").strip().upper()
        if text.startswith("CH") and text[2:].isdigit():
            return int(text[2:])
        return 999
        
    def _log(self, message, level="info"):
        """添加日志"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level_name = str(level or "info").upper()
        self._ensure_log_file_exists()

        try:
            with self.log_file_path.open("a", encoding="utf-8") as log_file:
                log_file.write(f"[{timestamp}] [{level_name}] {message}\n")
        except OSError:
            pass
