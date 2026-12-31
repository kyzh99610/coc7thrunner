from __future__ import annotations

from io import BytesIO
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


from knowledge.ingest import KnowledgeIngestor
from knowledge.schemas import (
    CharacterSheetExtraction,
    ImportFieldProvenance,
    KnowledgeSourceFormat,
    KnowledgeSourceState,
)


COC7TH_TEMPLATE_CARD_PROFILE = KnowledgeIngestor.INTEGRATED_CHARACTER_WORKBOOK_PROFILE
_DEFINED_NAME_TARGET_PATTERN = re.compile(r"^'?([^']+)'?!\$?([A-Z]+\$?\d+)$")


def parse_coc7th_template_card_source(source: KnowledgeSourceState) -> CharacterSheetExtraction:
    if source.source_format != KnowledgeSourceFormat.XLSX:
        raise ValueError("固定模板卡解析器只支持 xlsx 角色卡来源。")

    with zipfile.ZipFile(Path(source.source_path or "")) as workbook:
        return _parse_coc7th_template_card_workbook(source, workbook)


def parse_character_sheet_xlsx_bytes(
    source: KnowledgeSourceState,
    workbook_bytes: bytes,
) -> CharacterSheetExtraction:
    if source.source_format != KnowledgeSourceFormat.XLSX:
        raise ValueError("固定模板卡解析器只支持 xlsx 角色卡来源。")

    with zipfile.ZipFile(BytesIO(workbook_bytes)) as workbook:
        return _parse_coc7th_template_card_workbook(
            source, workbook, require_template=False
        )


def _parse_coc7th_template_card_workbook(
    source: KnowledgeSourceState,
    workbook: zipfile.ZipFile,
    *,
    require_template: bool = True,
) -> CharacterSheetExtraction:
    extraction = KnowledgeIngestor._parse_character_sheet_xlsx_workbook(
        source,
        workbook,
    )
    if extraction.template_profile != COC7TH_TEMPLATE_CARD_PROFILE:
        if require_template:
            raise ValueError("这不是支持的人物卡模板，读不了。")
        return extraction

    luck_value = _extract_defined_stat_value_from_workbook(
        workbook,
        defined_name="Luck",
        fallback_sheet=KnowledgeIngestor.INTEGRATED_CHARACTER_MAIN_SHEET,
        fallback_cell="AG7",
    )
    if luck_value is None:
        return extraction

    updated_derived_stats = dict(extraction.derived_stats)
    updated_derived_stats["luck"] = luck_value
    updated_field_provenance = dict(extraction.field_provenance)
    updated_field_provenance.setdefault(
        "derived_stats.luck",
        ImportFieldProvenance(
            source_workbook=Path(
                source.source_path
                or source.source_metadata.get("source_workbook_filename")
                or ""
            ).name,
            source_sheet=KnowledgeIngestor.INTEGRATED_CHARACTER_MAIN_SHEET,
            source_anchor="AG7",
        ),
    )
    return extraction.model_copy(
        update={
            "derived_stats": updated_derived_stats,
            "field_provenance": updated_field_provenance,
        }
    )


def _read_defined_names(workbook: zipfile.ZipFile) -> dict[str, str]:
    namespace = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    workbook_root = ET.fromstring(workbook.read("xl/workbook.xml"))
    defined_names_parent = workbook_root.find("main:definedNames", namespace)
    if defined_names_parent is None:
        return {}
    defined_names: dict[str, str] = {}
    for defined_name in defined_names_parent.findall("main:definedName", namespace):
        name = defined_name.attrib.get("name")
        target = (defined_name.text or "").strip()
        if name and target:
            defined_names[name] = target
    return defined_names


def _extract_defined_stat_value_from_workbook(
    workbook: zipfile.ZipFile,
    *,
    defined_name: str,
    fallback_sheet: str,
    fallback_cell: str,
) -> int | None:
    shared_strings = KnowledgeIngestor._read_xlsx_shared_strings(workbook)
    sheet_paths = KnowledgeIngestor._read_xlsx_sheet_paths(workbook)
    defined_names = _read_defined_names(workbook)
    resolved_sheet_name = fallback_sheet
    resolved_cell = fallback_cell
    target = defined_names.get(defined_name)
    if target is not None:
        match = _DEFINED_NAME_TARGET_PATTERN.match(target.replace("$", ""))
        if match is not None:
            resolved_sheet_name = match.group(1)
            resolved_cell = match.group(2)
    worksheet_path = sheet_paths.get(resolved_sheet_name)
    if worksheet_path is None:
        return None
    snapshot = KnowledgeIngestor._read_xlsx_sheet_snapshot(
        workbook,
        sheet_name=resolved_sheet_name,
        worksheet_path=worksheet_path,
        shared_strings=shared_strings,
    )
    value = KnowledgeIngestor._optional_sheet_scalar(snapshot, resolved_cell)
    return int(value) if isinstance(value, int) else None


