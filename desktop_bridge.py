#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from backend import (
    ChannelSpec,
    IDSComSettings,
    ProtocolCoreError,
    RtuSpec,
    build_idscom_config,
    preview_point_table_filenames,
    summarize_protocol_source,
    write_text_file,
)
from device_defaults import assign_transport_defaults, recommend_device_defaults


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_log_dir() -> Path:
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "ProtocolConverter"

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "ProtocolConverter"

    xdg_state_home = os.environ.get("XDG_STATE_HOME")
    if xdg_state_home:
        return Path(xdg_state_home) / "protocol_converter"

    return Path.home() / ".local" / "state" / "protocol_converter"


PROJECT_ROOT = runtime_root()
DEFAULT_CFG_FILENAME = "配置文件.cfg"
LOG_FILE_PATH = default_log_dir() / "protocol_converter.log"


def append_log(level: str, message: str) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        LOG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE_PATH.open("a", encoding="utf-8") as log_file:
            log_file.write(f"[{timestamp}] [{level.upper()}] {message}\n")
    except OSError:
        # 日志写入失败不应影响主流程，尤其是安装包运行时目录不可写的场景。
        return


def read_payload(payload_file: str | None = None) -> dict[str, Any]:
    if payload_file:
        raw = Path(payload_file).read_text(encoding="utf-8").strip()
    else:
        raw = sys.stdin.read().strip()
    if not raw:
        return {}
    return json.loads(raw)


def emit_result(payload: dict[str, Any], result_file: str | None = None) -> None:
    result_text = json.dumps(payload, ensure_ascii=False)
    if result_file:
        result_path = Path(result_file)
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(result_text, encoding="utf-8")
        return
    sys.stdout.write(result_text)


def normalize_source_path(source_path: str) -> str:
    path = Path(source_path).expanduser()
    try:
        return str(path.resolve())
    except OSError:
        return str(path)


def iter_importable_protocol_files(folder_path: Path) -> Iterable[Path]:
    for path in sorted(folder_path.iterdir(), key=lambda item: item.name.lower()):
        if not path.is_file() or path.suffix.lower() != ".xlsx":
            continue
        if "上位机" not in path.stem:
            continue
        yield path


def apply_auto_assignments_to(devices: list[dict[str, Any]]) -> None:
    defaults = assign_transport_defaults(devices)
    for device, auto_defaults in zip(devices, defaults):
        if device.get("_auto_assignment", True):
            device.update(auto_defaults)


def channel_sort_key(channel_name: str) -> int:
    text = str(channel_name or "").strip().upper()
    if text.startswith("CH") and text[2:].isdigit():
        return int(text[2:])
    return 999


def build_specs(device_payload: list[dict[str, Any]]) -> tuple[list[ChannelSpec], list[RtuSpec]]:
    ordered_payload = sorted(
        device_payload,
        key=lambda device: (channel_sort_key(device.get("channel_name", "")), device.get("rtu_name", "")),
    )
    channel_order: list[str] = []
    channel_com_map: dict[str, str] = {}

    for device in ordered_payload:
        source_path = str(device.get("source_path", "")).strip()
        channel_name = str(device.get("channel_name", "")).strip()
        com_no = str(device.get("com_no", "")).strip()
        rtu_name = str(device.get("rtu_name", "")).strip()
        rtu_address = str(device.get("rtu_address", "")).strip()
        rtu_protocol = str(device.get("rtu_protocol", "")).strip()

        if not source_path:
            raise ProtocolCoreError("存在缺少协议文件路径的设备。")
        if not channel_name or not com_no:
            raise ProtocolCoreError(f"设备 {rtu_name or source_path} 缺少通道或串口配置。")
        if not rtu_name or not rtu_address or not rtu_protocol:
            raise ProtocolCoreError(f"设备 {source_path} 缺少 RTU 基本信息。")

        if channel_name not in channel_com_map:
            channel_order.append(channel_name)
            channel_com_map[channel_name] = com_no
        elif channel_com_map[channel_name] != com_no:
            raise ProtocolCoreError(f"通道 {channel_name} 配置了多个串口。")

    channels = [
        ChannelSpec(channel_name=name, com_no=channel_com_map[name])
        for name in channel_order
    ]

    rtus: list[RtuSpec] = []
    for device in ordered_payload:
        seq_raw = str(device.get("comm_status_seq", "")).strip()
        seq = int(seq_raw) if seq_raw.isdigit() else (seq_raw or None)

        rtus.append(
            RtuSpec(
                source_path=str(device["source_path"]).strip(),
                channel_name=str(device["channel_name"]).strip(),
                rtu_name=str(device["rtu_name"]).strip(),
                rtu_desc=str(device.get("rtu_desc", "")).strip() or None,
                rtu_address=str(device["rtu_address"]).strip(),
                rtu_protocol=str(device["rtu_protocol"]).strip(),
                zf_rtu_id=str(device.get("zf_rtu_id", "")).strip() or None,
                point_prefix=str(device.get("point_prefix", "")).strip(),
                comm_status_seq=seq,
            )
        )

    return channels, rtus


def summarize_and_defaults(
    source_path: str,
    existing_devices: list[dict[str, Any]],
    current_index: int | None = None,
) -> dict[str, Any]:
    summary = summarize_protocol_source(source_path)
    defaults = recommend_device_defaults(
        existing_devices,
        source_path,
        current_index=current_index,
    )

    return {
        "sourcePath": str(Path(source_path).expanduser()),
        "channelName": defaults.get("channel_name", ""),
        "comNo": defaults.get("com_no", ""),
        "rtuName": defaults.get("rtu_name", ""),
        "rtuAddress": defaults.get("rtu_address", ""),
        "rtuProtocol": defaults.get("rtu_protocol", ""),
        "totalPoints": summary.total_points,
        "ycPoints": summary.yc_points,
        "yxPoints": summary.yx_points,
        "autoAssignment": True,
    }


def command_suggest_device(payload: dict[str, Any]) -> dict[str, Any]:
    source_path = str(payload.get("sourcePath", "")).strip()
    if not source_path:
        raise ProtocolCoreError("缺少协议文件路径。")
    if not Path(source_path).is_file():
        raise ProtocolCoreError(f"协议文件不存在: {source_path}")

    devices = [dict(device) for device in payload.get("devices", [])]
    current_index = payload.get("currentIndex")
    if not isinstance(current_index, int):
        current_index = None

    result = summarize_and_defaults(source_path, devices, current_index=current_index)
    append_log("INFO", f"已识别协议文件: {Path(source_path).name}")
    return result


def command_import_protocols(payload: dict[str, Any]) -> dict[str, Any]:
    protocol_dir = str(payload.get("protocolDir", "")).strip()
    if not protocol_dir:
        raise ProtocolCoreError("请先选择协议目录。")

    folder_path = Path(protocol_dir).expanduser()
    if not folder_path.is_dir():
        raise ProtocolCoreError("协议目录不存在。")

    working_devices = [dict(device) for device in payload.get("devices", [])]
    existing_sources = {
        normalize_source_path(str(device.get("source_path", "")))
        for device in working_devices
        if device.get("source_path", "")
    }
    imported_devices: list[dict[str, Any]] = []

    for path in iter_importable_protocol_files(folder_path):
        source_key = normalize_source_path(str(path))
        if source_key in existing_sources:
            continue

        device_info = summarize_and_defaults(str(path), working_devices)
        if not device_info["rtuProtocol"]:
            continue

        device = {
            "source_path": device_info["sourcePath"],
            "channel_name": device_info["channelName"],
            "com_no": device_info["comNo"],
            "rtu_name": device_info["rtuName"],
            "rtu_address": device_info["rtuAddress"],
            "rtu_protocol": device_info["rtuProtocol"],
            "total_points": device_info["totalPoints"],
            "yc_points": device_info["ycPoints"],
            "yx_points": device_info["yxPoints"],
            "_auto_assignment": True,
        }
        working_devices.append(device)
        existing_sources.add(source_key)
        imported_devices.append(device)

    if imported_devices:
        apply_auto_assignments_to(working_devices)
        point_table_filenames = preview_point_table_filenames(
            [device.get("source_path", "") for device in working_devices if device.get("source_path", "")]
        )
        append_log("INFO", f"批量导入完成，共导入 {len(imported_devices)} 个协议文件。")
        return {
            "devices": working_devices,
            "importedCount": len(imported_devices),
            "importedNames": [Path(device["source_path"]).name for device in imported_devices],
            "pointTableFilenames": point_table_filenames,
            "suggestedOutputDir": str(folder_path),
        }

    append_log("WARNING", "批量导入未发现可导入的协议文件。")
    return {
        "devices": working_devices,
        "importedCount": 0,
        "importedNames": [],
        "pointTableFilenames": preview_point_table_filenames(
            [device.get("source_path", "") for device in working_devices if device.get("source_path", "")]
        )
        if working_devices
        else [],
        "suggestedOutputDir": None,
    }


def command_generate_config(payload: dict[str, Any]) -> dict[str, Any]:
    output_dir = str(payload.get("outputDir", "")).strip()
    devices = [dict(device) for device in payload.get("devices", [])]

    if not output_dir:
        raise ProtocolCoreError("请先选择输出目录。")
    if not devices:
        raise ProtocolCoreError("请至少添加一个设备。")

    output_path = Path(output_dir).expanduser()
    output_path.mkdir(parents=True, exist_ok=True)
    cfg_path = output_path / DEFAULT_CFG_FILENAME

    channels, rtus = build_specs(devices)
    outputs = build_idscom_config(
        channels=channels,
        rtus=rtus,
        settings=IDSComSettings(),
    )

    write_text_file(cfg_path, outputs.cfg_text)
    point_table_paths: list[str] = []
    for filename, content in outputs.point_tables.items():
        point_table_path = output_path / filename
        write_text_file(point_table_path, content, encoding="utf-8-sig")
        point_table_paths.append(str(point_table_path))

    append_log("SUCCESS", f"生成完成: {cfg_path}")
    return {
        "cfgPath": str(cfg_path),
        "outputDir": str(output_path),
        "pointTables": point_table_paths,
        "pointTableFilenames": list(outputs.point_tables.keys()),
    }


def command_preview_point_tables(payload: dict[str, Any]) -> dict[str, Any]:
    devices = [dict(device) for device in payload.get("devices", [])]
    source_paths = [str(device.get("source_path", "")).strip() for device in devices if device.get("source_path", "")]
    if not source_paths:
        return {"pointTableFilenames": []}

    return {
        "pointTableFilenames": preview_point_table_filenames(source_paths),
    }


COMMAND_HANDLERS = {
    "suggest-device": command_suggest_device,
    "import-protocols": command_import_protocols,
    "generate-config": command_generate_config,
    "preview-point-tables": command_preview_point_tables,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="协议转换桌面端 Python 桥接")
    parser.add_argument("command", choices=sorted(COMMAND_HANDLERS))
    parser.add_argument("--payload-file", dest="payload_file")
    parser.add_argument("--result-file", dest="result_file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        payload = read_payload(args.payload_file)
        result = COMMAND_HANDLERS[args.command](payload)
        emit_result(result, args.result_file)
        return 0
    except Exception as exc:
        append_log("ERROR", f"{args.command} 失败: {exc}")
        sys.stderr.write(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
