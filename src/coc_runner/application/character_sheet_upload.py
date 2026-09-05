from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import zipfile
import zlib
from xml.etree import ElementTree as ET
from xml.parsers import expat

from coc_runner.error_details import build_structured_error_detail


MAX_CHARACTER_SHEET_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_CHARACTER_SHEET_ARCHIVE_ENTRIES = 512
MAX_CHARACTER_SHEET_EXPANDED_BYTES = 32 * 1024 * 1024
MAX_CHARACTER_SHEET_ENTRY_BYTES = 8 * 1024 * 1024
REQUIRED_XLSX_ENTRIES = frozenset(
    {
        "[Content_Types].xml",
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
    }
)


@dataclass(frozen=True)
class CharacterSheetUploadIdentity:
    filename: str
    sha256: str
    size_bytes: int
    archive_entry_count: int
    expanded_size_bytes: int


def _upload_error(code: str, message: str) -> ValueError:
    return ValueError(
        build_structured_error_detail(
            code=code,
            message=message,
            scope="character_sheet_upload",
            field_name="character_sheet_file",
        )
    )


def validate_character_sheet_upload(
    *,
    filename: str,
    content: bytes,
) -> CharacterSheetUploadIdentity:
    normalized_filename = filename.strip()
    if (
        not normalized_filename
        or len(normalized_filename) > 255
        or normalized_filename in {".", ".."}
        or any(ord(character) < 32 for character in normalized_filename)
        or "/" in normalized_filename
        or "\\" in normalized_filename
        or ":" in normalized_filename
    ):
        raise _upload_error(
            "character_sheet_upload_invalid_filename",
            "人物卡文件名无效；请选择本地文件本身，不要提交目录路径。",
        )
    if not normalized_filename.lower().endswith(".xlsx"):
        raise _upload_error(
            "character_sheet_upload_invalid_extension",
            "只支持 .xlsx 人物卡；请使用项目随附的空白人物卡填写后导入。",
        )
    if not content:
        raise _upload_error(
            "character_sheet_upload_empty",
            "所选 XLSX 人物卡没有可读取内容。",
        )
    if len(content) > MAX_CHARACTER_SHEET_UPLOAD_BYTES:
        raise _upload_error(
            "character_sheet_upload_too_large",
            "XLSX 人物卡不能超过 4 MiB。",
        )

    try:
        with zipfile.ZipFile(BytesIO(content)) as workbook:
            entries = workbook.infolist()
            if len(entries) > MAX_CHARACTER_SHEET_ARCHIVE_ENTRIES:
                raise _upload_error(
                    "character_sheet_upload_too_many_entries",
                    "XLSX 人物卡包含过多内部文件，当前不会解析或保存。",
                )
            expanded_size = 0
            entry_names: set[str] = set()
            for entry in entries:
                normalized_entry = entry.filename.replace("\\", "/")
                path = PurePosixPath(normalized_entry)
                if (
                    not normalized_entry
                    or normalized_entry.startswith("/")
                    or ".." in path.parts
                    or ":" in normalized_entry
                    or "\\" in entry.filename
                    or any(ord(character) < 32 for character in entry.orig_filename)
                    or entry.flag_bits & 0x1
                    or entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    or normalized_entry in entry_names
                ):
                    raise _upload_error(
                        "character_sheet_upload_unsafe_archive",
                        "XLSX 人物卡包含重复条目、不安全路径或不支持的压缩/加密格式。",
                    )
                if entry.file_size > MAX_CHARACTER_SHEET_ENTRY_BYTES:
                    raise _upload_error(
                        "character_sheet_upload_entry_too_large",
                        "XLSX 人物卡包含过大的内部文件，当前不会解析或保存。",
                    )
                expanded_size += entry.file_size
                if expanded_size > MAX_CHARACTER_SHEET_EXPANDED_BYTES:
                    raise _upload_error(
                        "character_sheet_upload_expanded_too_large",
                        "XLSX 人物卡展开后超过安全上限，当前不会解析或保存。",
                    )
                entry_names.add(normalized_entry)
            if not REQUIRED_XLSX_ENTRIES.issubset(entry_names):
                raise _upload_error(
                    "character_sheet_upload_invalid_workbook",
                    "所选文件不是完整的 XLSX 工作簿。",
                )
            # Read every bounded entry so corrupt CRCs and unsafe XML fail before extraction.
            for entry in entries:
                with workbook.open(entry) as member:
                    expanded = member.read(MAX_CHARACTER_SHEET_ENTRY_BYTES + 1)
                if len(expanded) != entry.file_size:
                    raise _upload_error(
                        "character_sheet_upload_invalid_workbook",
                        "XLSX 人物卡内部文件长度不一致，当前未导入。",
                    )
                if entry.filename.lower().endswith((".xml", ".rels")):
                    _validate_workbook_xml(expanded)
            _validate_referenced_worksheets(workbook, entry_names)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, ET.ParseError) as exc:
        raise _upload_error(
            "character_sheet_upload_invalid_workbook",
            "所选文件不是可读取的 XLSX 工作簿。",
        ) from exc

    return CharacterSheetUploadIdentity(
        filename=normalized_filename,
        sha256=sha256(content).hexdigest(),
        size_bytes=len(content),
        archive_entry_count=len(entries),
        expanded_size_bytes=expanded_size,
    )


def _validate_referenced_worksheets(
    workbook: zipfile.ZipFile,
    entry_names: set[str],
) -> None:
    namespace = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    root = ET.fromstring(workbook.read("xl/workbook.xml"))
    relationships = ET.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
    relationship_map = {
        item.get("Id"): item
        for item in relationships.findall("rel:Relationship", namespace)
    }
    validated_paths = {
        name for name in entry_names if name.lower().endswith((".xml", ".rels"))
    }
    for sheet in root.findall("main:sheets/main:sheet", namespace):
        relationship_id = sheet.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        relationship = relationship_map.get(relationship_id)
        if relationship is None:
            raise _upload_error(
                "character_sheet_upload_invalid_workbook",
                "XLSX 人物卡的工作表引用不完整，当前未导入。",
            )
        target = relationship.get("Target", "").lstrip("/")
        worksheet_path = target if target.startswith("xl/") else f"xl/{target}"
        if (
            relationship.get("TargetMode", "Internal") != "Internal"
            or worksheet_path not in entry_names
        ):
            raise _upload_error(
                "character_sheet_upload_invalid_workbook",
                "XLSX 人物卡的工作表必须位于当前文件内，当前未导入。",
            )
        # Worksheet content is XML regardless of the referenced member's extension.
        if worksheet_path not in validated_paths:
            _validate_workbook_xml(workbook.read(worksheet_path))
            validated_paths.add(worksheet_path)


def _validate_workbook_xml(content: bytes) -> None:
    parser = expat.ParserCreate()
    element_count = 0
    depth = 0

    def reject_doctype(*_args: object) -> None:
        raise _upload_error(
            "character_sheet_upload_unsafe_xml",
            "XLSX 人物卡含有不支持的 XML 实体定义，当前未导入。",
        )

    def start_element(_name: str, _attributes: dict[str, str]) -> None:
        nonlocal element_count, depth
        element_count += 1
        depth += 1
        if element_count > 200_000 or depth > 128:
            raise _upload_error(
                "character_sheet_upload_xml_too_complex",
                "XLSX 人物卡内部结构过于复杂，当前未导入。",
            )

    def end_element(_name: str) -> None:
        nonlocal depth
        depth -= 1

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    try:
        parser.Parse(content, True)
    except expat.ExpatError as exc:
        raise _upload_error(
            "character_sheet_upload_invalid_xml",
            "XLSX 人物卡内部 XML 已损坏，当前未导入。",
        ) from exc
