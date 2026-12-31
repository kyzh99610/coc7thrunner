from __future__ import annotations

from io import BytesIO
from pathlib import Path
import zipfile

from knowledge.ingest import KnowledgeIngestor
from knowledge.investigator_workbook import WORKBOOK_PROFILE
from knowledge.schemas import CharacterSheetExtraction, KnowledgeSourceFormat, KnowledgeSourceState


COC7TH_TEMPLATE_CARD_PROFILE = WORKBOOK_PROFILE


def parse_coc7th_template_card_source(source: KnowledgeSourceState) -> CharacterSheetExtraction:
    _require_xlsx(source)
    with zipfile.ZipFile(Path(source.source_path or "")) as workbook:
        extraction = KnowledgeIngestor._parse_character_sheet_xlsx_workbook(source, workbook)
    if extraction.template_profile != COC7TH_TEMPLATE_CARD_PROFILE:
        raise ValueError("这不是支持的人物卡模板，读不了。")
    return extraction


def parse_character_sheet_xlsx_bytes(
    source: KnowledgeSourceState, workbook_bytes: bytes,
) -> CharacterSheetExtraction:
    _require_xlsx(source)
    with zipfile.ZipFile(BytesIO(workbook_bytes)) as workbook:
        return KnowledgeIngestor._parse_character_sheet_xlsx_workbook(source, workbook)


def _require_xlsx(source: KnowledgeSourceState) -> None:
    if source.source_format != KnowledgeSourceFormat.XLSX:
        raise ValueError("只能读 .xlsx 的人物卡。")
