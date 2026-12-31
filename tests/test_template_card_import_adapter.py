from __future__ import annotations

from pathlib import Path

import pytest

from coc_runner.application.template_card_import import COC7TH_TEMPLATE_CARD_PROFILE, parse_coc7th_template_card_source
from knowledge.schemas import KnowledgeSourceFormat, KnowledgeSourceKind, KnowledgeSourceState


TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "coc7th rules and templates"
CANONICAL_TEMPLATE_PATH = TEMPLATE_DIR / "COC七版规则空白卡.xlsx"
SAMPLE_TEMPLATE_DIR = TEMPLATE_DIR / "sample templates"
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "knowledge"


def _build_character_sheet_source(path: Path, *, source_id: str) -> KnowledgeSourceState:
    return KnowledgeSourceState(
        source_id=source_id,
        source_kind=KnowledgeSourceKind.CHARACTER_SHEET,
        source_format=KnowledgeSourceFormat.XLSX,
        source_title_zh="模板角色卡",
        document_identity=source_id,
        source_path=str(path),
        default_priority=0,
        is_authoritative=False,
    )


def test_parse_coc7th_template_card_extracts_stable_fields_from_integrated_sample() -> None:
    extraction = parse_coc7th_template_card_source(
        _build_character_sheet_source(
            SAMPLE_TEMPLATE_DIR / "Bruce vain.xlsx",
            source_id="template-card-bruce",
        )
    )

    assert extraction.template_profile == COC7TH_TEMPLATE_CARD_PROFILE
    assert extraction.investigator_name == "布鲁斯·维恩"
    assert extraction.occupation == "总裁"
    assert extraction.age == 22
    assert extraction.core_stats == {
        "strength": 50,
        "dexterity": 50,
        "power": 60,
        "constitution": 60,
        "appearance": 70,
        "education": 75,
        "size": 85,
        "intelligence": 75,
    }
    assert extraction.derived_stats["hp"] == 14
    assert extraction.derived_stats["mp"] == 12
    assert extraction.derived_stats["san"] == 60
    assert extraction.derived_stats["luck"] == 80
    assert extraction.skills["侦查"] == 70
    assert extraction.skills["德语"] == 31
    assert extraction.starting_inventory
    assert extraction.secrets == "小秘密：腹部的一条刀疤，被抢劫捅的"
    assert extraction.field_provenance["investigator_name"].source_anchor == "E3"
    assert extraction.field_provenance["derived_stats.luck"].source_anchor == "AG7"


def test_parse_coc7th_template_card_rejects_non_template_workbook() -> None:
    source = _build_character_sheet_source(
        FIXTURE_DIR / "character_sheet_sample.xlsx",
        source_id="non-template-xlsx",
    )

    with pytest.raises(ValueError, match="不是支持的人物卡模板"):
        parse_coc7th_template_card_source(source)
