from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union
from zipfile import ZipFile
import csv
import re
import xml.etree.ElementTree as ET


PathLike = Union[str, Path]

XML_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

STANDARD_HEADERS = [
    "功能码",
    "寄存器地址",
    "点的英文名字",
    "点的中文名字",
    "数据类型",
    "应用类型",
    "是否分组",
    "召测组名字",
    "召测组描述",
]
EXTENDED_HEADERS = STANDARD_HEADERS + ["倍率"]

COMMENT_HEADER = [
    ";********************************************************",
    ";**  iDSCom    智能通信处理机 数据库文件                *",
    ";**  上海研电电力科技有限公司 版权所有                  *",
    ";**  技术支持电话13818785789,邮箱:13818785789@126.com   *",
    ";**             www.yandiandianli.com                   *",
    ";**  研电电力提供各种电力产品开发平台和中间件,包括:     *",
    ";**  智能微机保护开发平台(原理图、PCB、源代码),SCADA    *",
    ";**  监控系统源代码,IEC61850平台库源代码, OEM/ODM       *",
    ";********************************************************",
]


class ProtocolCoreError(ValueError):
    pass


@dataclass(frozen=True)
class PointRecord:
    function_code: int
    register_address: int
    point_name_en: str
    point_name_cn: str
    data_type: str
    application_type: str
    grouped: str = "YES"
    group_name: str = ""
    group_desc: str = ""
    scale: float = 1.0


@dataclass(frozen=True)
class ProtocolSource:
    source_path: str
    points: Tuple[PointRecord, ...]


@dataclass(frozen=True)
class SourceSummary:
    source_path: str
    total_points: int
    yc_points: int
    yx_points: int


@dataclass(frozen=True)
class ChannelSpec:
    channel_name: str
    com_no: str
    desc: Optional[str] = None
    name: Optional[str] = None
    com_baud: str = "9600"
    com_check_bit: str = "N:无校验"
    com_data_bit: str = "8"
    com_stop_bit: str = "1"
    chan_polling: str = "100"
    ip: str = ""
    no: str = ""
    port: str = ""
    channel_type: str = "COM:串口"


@dataclass(frozen=True)
class RtuSpec:
    source_path: PathLike
    channel_name: str
    rtu_name: str
    rtu_address: str
    rtu_protocol: str
    rtu_desc: Optional[str] = None
    zf_rtu_id: Optional[str] = None
    point_prefix: str = ""
    comm_status_desc: str = "通信状态"
    comm_status_name: str = "DISt"
    comm_status_seq: Optional[Union[int, str]] = None
    ip: str = ""
    rtu_flag: str = "投运"
    rtu_polling: str = "0"
    smart_para: str = ""
    enabled: bool = True


@dataclass(frozen=True)
class IDSComSettings:
    desc: str = "PM6-DCM"
    ip: str = "192.168.1.27"
    name: str = "DCM_61850"
    converter_type: str = "iDSCom"
    ntp_flag: str = "0"
    ntp_server: str = "NTP服务器IP"
    ntp_timeout: str = "5"
    web_flag: str = "-842150451"
    web_port: str = "80"
    modbus_byte_order: str = "ABCD"
    modbus_crc_order: str = "高在前低在后"
    scada_flag: str = "0"
    iec61850_flag: str = "1"
    iec61850_index: str = "0"
    ied_name: str = "YTHDY"
    igoose2net: str = "0"
    igoose_appid1: str = "0101"
    igoose_appid2: str = "0201"
    igoose_dmac1: str = "01-0C-CD-01-01-01"
    igoose_dmac2: str = "01-0C-CD-01-02-01"
    igoose_flag: str = "0"
    igoose_st: str = "1"
    igoose_t0: str = "5000"
    igoose_t1: str = "2"
    igoose_vlan_id: str = "000"
    igoose_vlan_prop: str = "4"
    iopcda_flag: str = "0"
    modbus_tcp_flag: str = "0"
    zf_baud: str = "9600"
    zf_com: str = "COM1"
    zf_com_value: str = "0"
    zf_port: str = "502"
    zf_type: str = "Modbus-RTU转发"


@dataclass(frozen=True)
class BuildOutputs:
    cfg_text: str
    point_tables: dict[str, str]  # key: 点表文件名, value: CSV内容


def load_protocol_source(source_path: PathLike) -> ProtocolSource:
    path = Path(source_path)
    if not path.is_file():
        raise ProtocolCoreError(f"找不到协议源文件: {path}")

    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        points = _load_points_from_xlsx(path)
    elif suffix == ".csv":
        points = _load_points_from_csv(path)
    else:
        raise ProtocolCoreError(f"暂不支持的协议文件类型: {path.suffix}")

    return ProtocolSource(source_path=str(path), points=tuple(points))


def summarize_protocol_source(source_path: PathLike) -> SourceSummary:
    source = load_protocol_source(source_path)
    yc_points = sum(1 for point in source.points if point.application_type == "遥测")
    yx_points = sum(1 for point in source.points if point.application_type == "遥信")
    return SourceSummary(
        source_path=source.source_path,
        total_points=len(source.points),
        yc_points=yc_points,
        yx_points=yx_points,
    )


def build_point_table_rows(points: Sequence[PointRecord]) -> List[Dict[str, str]]:
    """生成点表数据（不含倍率）"""
    rows: List[Dict[str, str]] = []
    for point in points:
        row = {
            "功能码": str(point.function_code),
            "寄存器地址": str(point.register_address),
            "点的英文名字": point.point_name_en,
            "点的中文名字": point.point_name_cn,
            "数据类型": point.data_type,
            "应用类型": point.application_type,
            "是否分组": point.grouped,
            "召测组名字": point.group_name,
            "召测组描述": point.group_desc,
        }
        rows.append(row)
    return rows


def _generate_point_table_csv(points: Sequence[PointRecord]) -> str:
    """生成单个设备的点表 CSV"""
    import csv
    import io
    
    headers = [
        "功能码", "寄存器地址", "点的英文名字", "点的中文名字",
        "数据类型", "应用类型", "是否分组", "召测组名字", "召测组描述"
    ]
    
    rows = []
    for point in points:
        rows.append({
            "功能码": str(point.function_code),
            "寄存器地址": str(point.register_address),
            "点的英文名字": point.point_name_en,
            "点的中文名字": point.point_name_cn,
            "数据类型": point.data_type,
            "应用类型": point.application_type,
            "是否分组": point.grouped,
            "召测组名字": point.group_name,
            "召测组描述": point.group_desc,
        })
    
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _make_unique_point_table_filename(source_path: PathLike, used_filenames: set[str]) -> str:
    stem = Path(source_path).stem
    candidate = f"{stem}_点表.csv"
    if candidate not in used_filenames:
        used_filenames.add(candidate)
        return candidate

    suffix = 2
    while True:
        candidate = f"{stem}_点表_{suffix}.csv"
        if candidate not in used_filenames:
            used_filenames.add(candidate)
            return candidate
        suffix += 1


def _normalize_source_cache_key(source_path: PathLike) -> str:
    path = Path(source_path).expanduser()
    try:
        return str(path.resolve())
    except OSError:
        return str(path)


def _build_point_tables_from_sources(
    source_items: Sequence[Tuple[PathLike, ProtocolSource]],
) -> Dict[str, str]:
    point_tables: Dict[str, str] = {}
    used_filenames: set[str] = set()
    processed_sources: set[str] = set()

    for source_path, source in source_items:
        source_key = _normalize_source_cache_key(source_path)
        if source_key in processed_sources:
            continue
        processed_sources.add(source_key)

        point_table_filename = _make_unique_point_table_filename(source_path, used_filenames)
        point_tables[point_table_filename] = _generate_point_table_csv(list(source.points))

    return point_tables


def preview_point_table_filenames(source_paths: Sequence[PathLike]) -> List[str]:
    source_cache: Dict[str, ProtocolSource] = {}
    source_items: List[Tuple[PathLike, ProtocolSource]] = []

    for source_path in source_paths:
        cache_key = _normalize_source_cache_key(source_path)
        if cache_key not in source_cache:
            source_cache[cache_key] = load_protocol_source(source_path)
        source_items.append((source_path, source_cache[cache_key]))

    return list(_build_point_tables_from_sources(source_items).keys())


def build_idscom_config(
    channels: Sequence[ChannelSpec],
    rtus: Sequence[RtuSpec],
    settings: Optional[IDSComSettings] = None,
) -> BuildOutputs:
    """生成配置文件和点表文件（每个xlsx一个点表）"""
    settings = settings or IDSComSettings()
    enabled_rtus = [rtu for rtu in rtus if rtu.enabled]
    if not enabled_rtus:
        raise ProtocolCoreError("至少需要一个启用的 RTU 配置。")

    channel_map: Dict[str, ChannelSpec] = {}
    for channel in channels:
        if channel.channel_name in channel_map:
            raise ProtocolCoreError(f"通道名称重复: {channel.channel_name}")
        channel_map[channel.channel_name] = channel

    for rtu in enabled_rtus:
        if rtu.channel_name not in channel_map:
            raise ProtocolCoreError(f"RTU 绑定了未定义的通道: {rtu.channel_name}")

    used_channels: List[Tuple[ChannelSpec, List[RtuSpec]]] = []
    for channel in channels:
        channel_rtus = [rtu for rtu in enabled_rtus if rtu.channel_name == channel.channel_name]
        if channel_rtus:
            used_channels.append((channel, channel_rtus))

    if not used_channels:
        raise ProtocolCoreError("没有可用于生成配置的通道。")

    # 加载所有协议源文件，建立缓存
    source_cache: Dict[str, ProtocolSource] = {}
    for rtu in enabled_rtus:
        cache_key = _normalize_source_cache_key(rtu.source_path)
        if cache_key not in source_cache:
            source_cache[cache_key] = load_protocol_source(rtu.source_path)

    # ========== 生成配置文件 ==========
    channel_lines: List[str] = []
    zf_lines: List[str] = []

    for line in COMMENT_HEADER:
        channel_lines.append(line)
    for channel, channel_rtus in used_channels:
        channel_lines.append(f"{channel.channel_name}RTUInfo/Number={len(channel_rtus)}")
    channel_lines.append(f"CHANInfo/Number={len(used_channels)}")

    zf_index = 0
    global_rtu_index = 1

    for channel_slot, (channel, channel_rtus) in enumerate(used_channels, start=1):
        channel_base = f"CHANInfo_{channel_slot:04d}"
        channel_lines.extend(
            [
                f"{channel_base}/ComB={channel.com_baud}",
                f"{channel_base}/ComCheckBit={channel.com_check_bit}",
                f"{channel_base}/ComDataBit={channel.com_data_bit}",
                f"{channel_base}/ComNo={channel.com_no}",
                f"{channel_base}/ComStopBit={channel.com_stop_bit}",
                f"{channel_base}/Desc={channel.desc or channel.channel_name}",
                f"{channel_base}/IChanPolling={channel.chan_polling}",
                f"{channel_base}/IP={channel.ip}",
                f"{channel_base}/Name={channel.name or channel.channel_name}",
                f"{channel_base}/No={channel.no}",
                f"{channel_base}/Port={channel.port}",
                f"{channel_base}/Type={channel.channel_type}",
            ]
        )

        for rtu_slot, rtu in enumerate(channel_rtus, start=1):
            source = source_cache[_normalize_source_cache_key(rtu.source_path)]
            points = list(source.points)
            rtu_base = f"{channel_base}_{rtu_slot:04d}"
            channel_lines.extend(
                [
                    f"{rtu_base}/Channel={channel.channel_name}",
                    f"{rtu_base}/Desc={rtu.rtu_desc or rtu.rtu_name}",
                    f"{rtu_base}/IP={rtu.ip}",
                    f"{rtu_base}/IRTUFLAG={rtu.rtu_flag}",
                    f"{rtu_base}/IRTUPOLLING={rtu.rtu_polling}",
                    f"{rtu_base}/Name={rtu.rtu_name}",
                    f"{rtu_base}/RTUAddress={rtu.rtu_address}",
                    f"{rtu_base}/RTUProtocol={rtu.rtu_protocol}",
                    f"{rtu_base}/SmartPara={rtu.smart_para}",
                    f"{rtu_base}RtuPoint/Number={len(points)}",
                ]
            )

            yc_count = 0
            yx_count = 0
            zf_rtu_id = rtu.zf_rtu_id or rtu.rtu_name

            for point_index, point in enumerate(points, start=1):
                point_base = f"{rtu_base}_{point_index:04d}"
                point_desc = f"{rtu.point_prefix}{point.point_name_cn}"
                calc_a, calc_b = _calc_values(point)
                channel_lines.extend(
                    [
                        f"{point_base}/CalcA={calc_a}",
                        f"{point_base}/CalcB={calc_b}",
                        f"{point_base}/Desc={point_desc}",
                        f"{point_base}/Name={point.point_name_en}",
                        f"{point_base}/RTU={rtu.rtu_name}",
                        f"{point_base}/Smart=",
                        f"{point_base}/Type={_map_point_type(point.application_type)}",
                    ]
                )

                if point.application_type == "遥测":
                    type_seq = yc_count
                    yc_count += 1
                else:
                    type_seq = yx_count
                    yx_count += 1

                zf_key = f"ZFData/zfdata_{zf_index:04d}"
                zf_lines.append(
                    f"{zf_key}={channel.channel_name},{global_rtu_index},{zf_rtu_id},{point_desc},"
                    f"{type_seq},{_map_point_type(point.application_type)},{point.point_name_en},{rtu.rtu_name}"
                )
                zf_lines.append(f"{zf_key}_ctrlinfo=")
                zf_index += 1

            comm_status_seq = rtu.comm_status_seq if rtu.comm_status_seq is not None else yx_count
            zf_key = f"ZFData/zfdata_{zf_index:04d}"
            zf_lines.append(
                f"{zf_key}={channel.channel_name},{global_rtu_index},{zf_rtu_id},{rtu.comm_status_desc},"
                f"{comm_status_seq},YX:遥信量,{rtu.comm_status_name},{rtu.rtu_name}"
            )
            zf_lines.append(f"{zf_key}_ctrlinfo=")
            zf_index += 1
            global_rtu_index += 1

    zf_point_count = zf_index
    zf_header_lines = _build_zf_header(settings, zf_point_count)

    cfg_text = "\n".join(channel_lines + zf_header_lines + zf_lines) + "\n"

    point_tables = _build_point_tables_from_sources(
        [
            (rtu.source_path, source_cache[_normalize_source_cache_key(rtu.source_path)])
            for rtu in enabled_rtus
        ]
    )

    return BuildOutputs(cfg_text=cfg_text, point_tables=point_tables)


def write_text_file(path: PathLike, content: str, encoding: str = "gbk") -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding=encoding)


def _load_points_from_xlsx(path: Path) -> List[PointRecord]:
    workbook = _SimpleXlsxBook(path)
    yaoce_rows = workbook.read_sheet("遥测")
    yaoxin_rows = workbook.read_sheet("遥信")

    points = _parse_excel_sheet(
        rows=yaoce_rows,
        sheet_name="遥测",
        address_column="寄存器地址\n(十六进制)",
        name_column="名称",
        scale_column="倍率",
        data_type="SHORT",
        function_code=3,
    )
    points.extend(
        _parse_excel_sheet(
            rows=yaoxin_rows,
            sheet_name="遥信",
            address_column="位地址\n(十六进制)",
            name_column="名称",
            scale_column=None,
            data_type="BIT",
            function_code=1,
        )
    )

    return _with_assigned_point_names(points)


def _load_points_from_csv(path: Path) -> List[PointRecord]:
    rows = _read_csv_rows(path)
    if not rows:
        raise ProtocolCoreError(f"CSV 文件没有可用数据: {path}")

    required_headers = {"点的中文名字", "应用类型"}
    missing = [header for header in required_headers if header not in rows[0]]
    if missing:
        raise ProtocolCoreError(f"CSV 缺少必要列: {', '.join(missing)}")

    address_candidates = ["寄存器地址", "位地址", "寄存器地址\n(十六进制)", "位地址\n(十六进制)"]
    address_column = next((name for name in address_candidates if name in rows[0]), None)
    if not address_column:
        raise ProtocolCoreError("CSV 缺少地址列。")

    points: List[PointRecord] = []
    for row in rows:
        address_raw = _clean_value(row.get(address_column, ""))
        point_name_cn = _clean_value(row.get("点的中文名字", ""))
        point_name_en = _clean_value(row.get("点的英文名字", ""))
        application_type = _clean_value(row.get("应用类型", ""))
        if not address_raw or not point_name_cn or application_type not in ("遥测", "遥信"):
            continue

        address = _parse_decimal_address(address_raw)
        if address is None:
            continue

        data_type = _clean_value(row.get("数据类型", "")) or ("SHORT" if application_type == "遥测" else "BIT")
        function_code = _parse_int(row.get("功能码", "")) or (3 if application_type == "遥测" else 1)
        grouped = _clean_value(row.get("是否分组", "")) or "YES"
        group_name = _clean_value(row.get("召测组名字", ""))
        group_desc = _clean_value(row.get("召测组描述", ""))
        scale = _parse_float(row.get("倍率", ""), 1.0)
        points.append(
            PointRecord(
                function_code=function_code,
                register_address=address,
                point_name_en=point_name_en,
                point_name_cn=point_name_cn,
                data_type=data_type,
                application_type=application_type,
                grouped=grouped,
                group_name=group_name,
                group_desc=group_desc,
                scale=scale,
            )
        )

    if not points:
        raise ProtocolCoreError(f"CSV 文件未解析出有效点表: {path}")

    return _with_assigned_point_names(points)


def _with_assigned_point_names(points: Sequence[PointRecord]) -> List[PointRecord]:
    result: List[PointRecord] = []
    for index, point in enumerate(points, start=1):
        point_name_en = point.point_name_en or f"A-{index}"
        result.append(
            PointRecord(
                function_code=point.function_code,
                register_address=point.register_address,
                point_name_en=point_name_en,
                point_name_cn=point.point_name_cn,
                data_type=point.data_type,
                application_type=point.application_type,
                grouped=point.grouped,
                group_name=point.group_name,
                group_desc=point.group_desc,
                scale=point.scale,
            )
        )
    return result


def _parse_excel_sheet(
    rows: Sequence[Dict[str, str]],
    sheet_name: str,
    address_column: str,
    name_column: str,
    scale_column: Optional[str],
    data_type: str,
    function_code: int,
) -> List[PointRecord]:
    if not rows:
        raise ProtocolCoreError(f"工作表为空: {sheet_name}")
    if address_column not in rows[0] or name_column not in rows[0]:
        raise ProtocolCoreError(f"工作表缺少必要列: {sheet_name}")

    prefix = "A" if sheet_name == "遥测" else "B"
    max_points = 64 if sheet_name == "遥测" else 512
    last_address: Optional[int] = None
    current_group_count = 0
    group_index = 0
    points: List[PointRecord] = []

    for row in rows:
        address_raw = _clean_value(row.get(address_column, ""))
        point_name_cn = _clean_value(row.get(name_column, ""))
        if not address_raw or not point_name_cn:
            continue

        address = _parse_hex_address(address_raw)
        if address is None:
            continue

        needs_new_group = False
        if last_address is not None:
            if address != last_address + 1:
                needs_new_group = True
            elif current_group_count >= max_points:
                needs_new_group = True

        if needs_new_group:
            group_index += 1
            current_group_count = 0

        last_address = address
        current_group_count += 1
        scale = _parse_float(row.get(scale_column, ""), 1.0) if scale_column else 1.0

        group_name = f"{prefix}-{group_index + 1}"
        points.append(
            PointRecord(
                function_code=function_code,
                register_address=address,
                point_name_en="",
                point_name_cn=point_name_cn,
                data_type=data_type,
                application_type=sheet_name,
                grouped="YES",
                group_name=group_name,
                group_desc=group_name,
                scale=scale,
            )
        )

    return points


def _read_csv_rows(path: Path) -> List[Dict[str, str]]:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                return list(csv.DictReader(handle))
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ProtocolCoreError(f"无法读取 CSV 编码: {path}") from last_error


def _build_zf_header(settings: IDSComSettings, zf_point_count: int) -> List[str]:
    return [
        f"DSCOMInfo/Desc={settings.desc}",
        f"DSCOMInfo/IP={settings.ip}",
        f"DSCOMInfo/Name={settings.name}",
        f"DSCOMInfo/Type={settings.converter_type}",
        f"DSCOMInfo/iNtpFlag={settings.ntp_flag}",
        f"DSCOMInfo/iNtpServer={settings.ntp_server}",
        f"DSCOMInfo/iNtpTimeout={settings.ntp_timeout}",
        f"DSCOMInfo/iWebFlag={settings.web_flag}",
        f"DSCOMInfo/iWebPort={settings.web_port}",
        f"SCADAClientFlag/ModbusByteOrder={settings.modbus_byte_order}",
        f"SCADAClientFlag/ModbusCRCOrder={settings.modbus_crc_order}",
        f"SCADAClientFlag/SCADAFlag={settings.scada_flag}",
        f"ZFData/IEC61850Flag={settings.iec61850_flag}",
        f"ZFData/IEC61850Index={settings.iec61850_index}",
        f"ZFData/IEDName={settings.ied_name}",
        f"ZFData/IGOOSE2NET={settings.igoose2net}",
        f"ZFData/IGOOSEAPPID1={settings.igoose_appid1}",
        f"ZFData/IGOOSEAPPID2={settings.igoose_appid2}",
        f"ZFData/IGOOSEDMAC1={settings.igoose_dmac1}",
        f"ZFData/IGOOSEDMAC2={settings.igoose_dmac2}",
        f"ZFData/IGOOSEFlag={settings.igoose_flag}",
        f"ZFData/IGOOSESt={settings.igoose_st}",
        f"ZFData/IGOOSET0={settings.igoose_t0}",
        f"ZFData/IGOOSET1={settings.igoose_t1}",
        f"ZFData/IGOOSEVlanID={settings.igoose_vlan_id}",
        f"ZFData/IGOOSEVlanProp={settings.igoose_vlan_prop}",
        f"ZFData/IOPCDAFlag={settings.iopcda_flag}",
        f"ZFData/ModbusTCPFlag={settings.modbus_tcp_flag}",
        f"ZFData/Number={zf_point_count}",
        f"ZFData/ZFB={settings.zf_baud}",
        f"ZFData/ZFCom={settings.zf_com}",
        f"ZFData/ZFComValue={settings.zf_com_value}",
        f"ZFData/ZFPort={settings.zf_port}",
        f"ZFData/ZFType={settings.zf_type}",
    ]


def _map_point_type(application_type: str) -> str:
    return "YC:遥测量" if application_type == "遥测" else "YX:遥信量"


def _calc_values(point: PointRecord) -> Tuple[str, str]:
    if point.application_type != "遥测":
        return "", ""
    if point.scale in (0, 0.0):
        return "1", "0"
    return f"{1.0 / point.scale:g}", "0"


def _clean_value(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _parse_int(value: object) -> Optional[int]:
    text = _clean_value(value)
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except (TypeError, ValueError):
            return None


def _parse_float(value: object, default: float) -> float:
    text = _clean_value(value)
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _parse_hex_address(value: object) -> Optional[int]:
    text = _clean_value(value)
    if not text:
        return None
    try:
        return int(text, 16)
    except ValueError:
        return None


def _parse_decimal_address(value: object) -> Optional[int]:
    text = _clean_value(value)
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except ValueError:
            return None


def _format_scale_value(scale: float) -> str:
    if float(scale).is_integer():
        return str(int(scale))
    return f"{scale:g}"


class _SimpleXlsxBook:
    def __init__(self, path: Path):
        self.path = path
        with ZipFile(path) as archive:
            self.shared_strings = self._load_shared_strings(archive)
            self.sheet_targets = self._load_sheet_targets(archive)
            self.rows_by_name = {
                name: self._read_sheet_rows(archive, target)
                for name, target in self.sheet_targets.items()
            }

    def read_sheet(self, sheet_name: str) -> List[Dict[str, str]]:
        if sheet_name not in self.rows_by_name:
            raise ProtocolCoreError(f"工作簿中不存在工作表: {sheet_name}")
        rows = self.rows_by_name[sheet_name]
        if not rows:
            return []
        header = rows[0]
        result: List[Dict[str, str]] = []
        for row in rows[1:]:
            mapped: Dict[str, str] = {}
            for index, column_name in enumerate(header):
                mapped[column_name] = row[index] if index < len(row) else ""
            result.append(mapped)
        return result

    def _load_sheet_targets(self, archive: ZipFile) -> Dict[str, str]:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        sheets: Dict[str, str] = {}
        sheets_node = workbook.find(f"{{{XML_NS}}}sheets")
        if sheets_node is None:
            return sheets
        for sheet in sheets_node:
            sheet_name = sheet.attrib.get("name", "")
            rel_id = sheet.attrib.get(f"{{{REL_NS}}}id", "")
            target = rel_map.get(rel_id, "")
            if sheet_name and target:
                sheets[sheet_name] = "xl/" + target.lstrip("/")
        return sheets

    def _load_shared_strings(self, archive: ZipFile) -> List[str]:
        shared_path = "xl/sharedStrings.xml"
        if shared_path not in archive.namelist():
            return []

        root = ET.fromstring(archive.read(shared_path))
        strings: List[str] = []
        for string_item in root.findall(f"{{{XML_NS}}}si"):
            texts = [node.text or "" for node in string_item.iter(f"{{{XML_NS}}}t")]
            strings.append("".join(texts))
        return strings

    def _read_sheet_rows(self, archive: ZipFile, target: str) -> List[List[str]]:
        root = ET.fromstring(archive.read(target))
        rows: List[List[str]] = []
        for row in root.findall(f".//{{{XML_NS}}}sheetData/{{{XML_NS}}}row"):
            values: Dict[int, str] = {}
            for cell in row.findall(f"{{{XML_NS}}}c"):
                reference = cell.attrib.get("r", "A1")
                match = re.match(r"[A-Z]+", reference)
                if not match:
                    continue
                column_index = _column_ref_to_index(match.group(0))
                values[column_index] = self._read_cell_value(cell)
            if values:
                max_index = max(values)
                rows.append([values.get(index, "") for index in range(max_index + 1)])
        return rows

    def _read_cell_value(self, cell: ET.Element) -> str:
        cell_type = cell.attrib.get("t")
        if cell_type == "inlineStr":
            node = cell.find(f"{{{XML_NS}}}is/{{{XML_NS}}}t")
            return node.text if node is not None and node.text is not None else ""

        value_node = cell.find(f"{{{XML_NS}}}v")
        if value_node is None or value_node.text is None:
            return ""

        text = value_node.text
        if cell_type == "s":
            try:
                return self.shared_strings[int(text)]
            except (IndexError, ValueError):
                return ""
        return text


def _column_ref_to_index(column_ref: str) -> int:
    value = 0
    for char in column_ref:
        value = value * 26 + (ord(char) - 64)
    return value - 1
