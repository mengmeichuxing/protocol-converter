from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence
import re


DEVICE_KINDS = ("ACM", "DCM", "TCM", "JCM")
DEVICE_KIND_PRIORITY = {
    "ACM": 0,
    "DCM": 1,
    "TCM": 2,
    "JCM": 2,
}
PROTOCOL_BY_KIND = {
    "ACM": "ismartmodbusACM_E71T,ACM_E71T",
    "DCM": "ismartmodbusDCM_71T1,DCM_71T1",
    "TCM": "ismartmodbusTCM_2T_1,TCME71T1",
}
AUTO_PREFIX_RE = re.compile(r"^[（(]\d+#(?:ACM|DCM|TCM|JCM)[)）]")
ADDRESS_BASE_BY_KIND = {
    "ACM": 4,
    "DCM": 1,
    "TCM": 6,
    "JCM": 7,
}
MAX_CHANNEL_COUNT = 4


def detect_device_kind(*texts) -> str:
    for text in texts:
        upper_text = str(text or "").upper()
        for kind in DEVICE_KINDS:
            if kind in upper_text:
                return kind
    return ""


def device_kind_from_payload(device: Mapping[str, str]) -> str:
    return detect_device_kind(
        Path(device.get("source_path", "")).stem,
        device.get("rtu_name", ""),
        device.get("rtu_protocol", ""),
    )


def device_priority_from_payload(device: Mapping[str, str]) -> int:
    return DEVICE_KIND_PRIORITY.get(device_kind_from_payload(device), 99)


def build_auto_protocol(source_path: str, fallback_name: str = "") -> str:
    kind = detect_device_kind(Path(source_path).stem if source_path else "", fallback_name)
    return PROTOCOL_BY_KIND.get(kind, "")


def _project_devices(
    existing_devices: Sequence[Mapping[str, str]],
    source_path: str,
    current_index: int | None = None,
) -> tuple[list[dict[str, str]], int]:
    projected = [dict(device) for device in existing_devices]
    target_device = {
        "source_path": source_path,
    }

    if current_index is not None and 0 <= current_index < len(projected):
        projected[current_index] = {
            **projected[current_index],
            **target_device,
        }
        return projected, current_index

    projected.append(target_device)
    return projected, len(projected) - 1


def assign_transport_defaults(
    devices: Sequence[Mapping[str, str]],
) -> list[dict[str, str]]:
    if not devices:
        return []

    sorted_indices = sorted(
        range(len(devices)),
        key=lambda index: (DEVICE_KIND_PRIORITY.get(device_kind_from_payload(devices[index]), 99), index),
    )

    assignments = [{} for _ in devices]
    kind_counts: dict[str, int] = {}

    for slot, index in enumerate(sorted_indices, start=1):
        device = devices[index]
        kind = device_kind_from_payload(device)
        kind_counts[kind] = kind_counts.get(kind, 0) + 1

        channel_index = min(slot, MAX_CHANNEL_COUNT)
        address_base = ADDRESS_BASE_BY_KIND.get(kind)
        if address_base is None:
            address_text = f"{min(slot, 99):02d}"
        else:
            address_text = f"{address_base + kind_counts[kind] - 1:02d}"

        assignments[index] = {
            "channel_name": f"CH{channel_index:02d}",
            "com_no": f"COM{channel_index}",
            "rtu_address": address_text,
        }

    return assignments


def recommend_transport_defaults(
    existing_devices: Sequence[Mapping[str, str]],
    source_path: str,
    current_index: int | None = None,
) -> dict[str, str]:
    projected, target_index = _project_devices(existing_devices, source_path, current_index=current_index)
    assignments = assign_transport_defaults(projected)
    if not assignments:
        return {
            "channel_name": "CH01",
            "com_no": "COM1",
            "rtu_address": "01",
        }
    return assignments[target_index]


def sequence_for_kind(
    existing_devices: Sequence[Mapping[str, str]],
    source_path: str,
    current_index: int | None = None,
) -> int:
    kind = detect_device_kind(Path(source_path).stem if source_path else "")
    if not kind:
        return 1

    projected, target_index = _project_devices(existing_devices, source_path, current_index=current_index)
    sequence = 0
    for index, device in enumerate(projected):
        if device_kind_from_payload(device) == kind:
            sequence += 1
        if index == target_index:
            return max(sequence, 1)
    return 1


def build_auto_rtu_name(
    source_path: str,
    existing_devices: Sequence[Mapping[str, str]],
    current_index: int | None = None,
) -> str:
    source_stem = Path(source_path).stem.strip()
    if not source_stem:
        return ""

    kind = detect_device_kind(source_stem)
    if not kind:
        return source_stem

    clean_stem = AUTO_PREFIX_RE.sub("", source_stem).strip()
    return f"（{sequence_for_kind(existing_devices, source_path, current_index=current_index)}#{kind}）{clean_stem}"


def recommend_device_defaults(
    existing_devices: Sequence[Mapping[str, str]],
    source_path: str,
    current_index: int | None = None,
) -> dict[str, str]:
    transport = recommend_transport_defaults(
        existing_devices,
        source_path,
        current_index=current_index,
    )
    auto_name = build_auto_rtu_name(
        source_path,
        existing_devices,
        current_index=current_index,
    )
    auto_protocol = build_auto_protocol(source_path, auto_name)
    return {
        **transport,
        "rtu_name": auto_name,
        "rtu_protocol": auto_protocol,
    }
