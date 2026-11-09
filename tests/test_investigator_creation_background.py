from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _manual_investigator_form_values_from_source
from coc_runner.application.investigator_creation import (
    build_manual_investigator_preview, build_manual_investigator_source,
    manual_investigator_draft_from_source,
)
from coc_runner.domain.character_background import (
    BACKGROUND_LABELS, CREATION_BACKGROUND_REQUIRED_FIELDS, missing_creation_background,
)
from coc_runner.domain.investigator_workcopy import CHARACTER_CONFIRMATIONS, InvestigatorWorkCopy
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.investigator_card_export import build_investigator_card_export
from coc_runner.domain.models import CharacterImportSyncPolicy, ViewerRole
from coc_runner.domain.session_record import build_session_record
from coc_runner.main import create_app
from tests.test_manual_investigator_creation import _draft, _form
from tests.test_keeper_supervised_campaign_world_memory import SOURCE_ID, _start_source


FEAR = "PRIVATE-FEAR-ONLY-OWNER-AND-KEEPER"
REASON = "KEEPER-ONLY-本团玩家选择在开场共同补充背景。"


@pytest.mark.parametrize("field", CREATION_BACKGROUND_REQUIRED_FIELDS)
@pytest.mark.parametrize("blank", [None, "", " \n "])
def test_background_completeness_blocks_only_finalization(field: str, blank: str | None) -> None:
    draft = _draft().model_copy(update={field: blank})
    assert missing_creation_background(draft.model_dump()) == [BACKGROUND_LABELS[field]]
    assert build_manual_investigator_preview(draft).character.name == draft.investigator_name
    with pytest.raises(ValueError, match=BACKGROUND_LABELS[field].replace(" / ", ".*")):
        build_manual_investigator_source(draft)


def test_skill_override_and_private_notes_are_not_background_or_campaign_rulings() -> None:
    draft = _draft().model_copy(update={"fears_and_weaknesses": None,
        "keeper_skill_rule_override": True, "keeper_skill_rule_override_reason": REASON})
    with pytest.raises(ValueError, match="心理弱点"):
        build_manual_investigator_source(draft)


@pytest.mark.parametrize("confirmed,reason", [(False, REASON), (True, None), (True, "短")])
def test_background_exception_needs_its_own_confirmation_and_reason(confirmed: bool, reason: str | None) -> None:
    draft = _draft().model_copy(update={"core_motivation": None,
        "keeper_background_override": confirmed, "keeper_background_override_reason": reason})
    with pytest.raises(ValueError):
        build_manual_investigator_source(draft)


def test_explicit_campaign_ruling_roundtrip_keeps_reason_private_and_needs_reconfirmation() -> None:
    draft = _draft().model_copy(update={"core_motivation": None,
        "keeper_background_override": True, "keeper_background_override_reason": REASON})
    source, preview = build_manual_investigator_source(draft)
    assert REASON not in preview.model_dump_json()
    assert REASON not in json.dumps(source.source_metadata)
    assert any("背景例外" in text for text in source.character_sheet_review.warnings)
    restored = manual_investigator_draft_from_source(source)
    assert restored.keeper_background_override_reason == REASON
    assert restored.keeper_background_override is False
    with pytest.raises(ValueError):
        build_manual_investigator_source(restored.model_copy(update={"keeper_review_confirmed": True}))


def test_private_weakness_roundtrips_without_public_notes_or_preview_exposure() -> None:
    draft = _draft().model_copy(update={"fears_and_weaknesses": FEAR})
    source, preview = build_manual_investigator_source(draft)
    assert FEAR not in preview.model_dump_json()
    assert FEAR not in source.character_sheet_extraction.background_traits
    assert FEAR not in json.dumps(source.source_metadata)
    assert FEAR not in source.character_sheet_extraction.source_metadata["background_sections_json"]
    restored = manual_investigator_draft_from_source(source)
    assert restored.fears_and_weaknesses == FEAR
    assert restored.social_background == draft.social_background
    assert restored.core_motivation == draft.core_motivation


def test_web_rejection_preserves_input_and_never_writes_or_hides_behind_skill_override(client: TestClient) -> None:
    values = _form(confirmed=True) | {"fears_and_weaknesses": "", "intent": "save"}
    result = client.post("/app/investigators/new", data=values)
    assert result.status_code == 400 and "人物背景尚缺" in result.text
    assert values["core_motivation"] in result.text
    assert not client.app.state.knowledge_service.list_sources()
    assert not client.app.state.session_service.repository.list_sessions()
    saved = client.post("/app/investigators/new", data=values | {
        "keeper_background_override_confirmed": "confirmed", "keeper_background_override_reason": REASON,
    }, follow_redirects=False)
    assert saved.status_code == 303
    detail = client.get(saved.headers["location"])
    assert REASON not in detail.text and "背景例外" in detail.text
    source = client.app.state.knowledge_service.list_sources()[0]
    restored, _, _ = _manual_investigator_form_values_from_source(source)
    assert restored["keeper_background_override_confirmed"] == ""
    assert restored["keeper_background_override_reason"] == REASON


def test_background_fields_survive_private_workcopy_archive_without_confirmation() -> None:
    values = {key: value for key, value in _form().items()
              if key not in {"character_workcopy_id", "character_workcopy_revision", *CHARACTER_CONFIRMATIONS}}
    values |= {"fears_and_weaknesses": FEAR, "keeper_background_override_reason": REASON}
    content = InvestigatorWorkCopy(fields=values)
    restored = InvestigatorWorkCopy.import_archive(content.model_dump_json().encode(), creation_request_id="c" * 32)
    assert restored.fields["fears_and_weaknesses"] == FEAR
    assert restored.fields["keeper_background_override_reason"] == REASON
    assert not CHARACTER_CONFIRMATIONS & restored.fields.keys()


def test_creation_page_has_private_escaped_fields_and_explains_missing_requirements(client: TestClient) -> None:
    page = client.get("/app/investigators/new")
    assert "定稿前还需填写" in page.text and "保存未完成人物卡" in page.text
    values = _form() | {"fears_and_weaknesses": '<script>private</script>',
        "keeper_background_override_reason": '<img src="https://invalid.example">'}
    result = client.post("/app/investigators/new", data=values | {"intent": "preview"})
    assert result.status_code == 200
    assert "<script>private" not in result.text and "&lt;script&gt;private" in result.text
    assert '<img src="https://invalid.example">' not in result.text
    assert re.search(r'name="fears_and_weaknesses"[^>]*maxlength="600"', result.text)


def test_legacy_cards_without_new_fields_remain_readable(client: TestClient) -> None:
    source, _ = build_manual_investigator_source(_draft())
    extraction = source.character_sheet_extraction
    metadata = dict(extraction.source_metadata)
    fields = json.loads(metadata["background_sections_json"])
    fields.pop("social_background")
    fields.pop("core_motivation")
    metadata["background_sections_json"] = json.dumps(fields)
    metadata.pop("background_fears_and_weaknesses")
    legacy = source.model_copy(update={"character_sheet_extraction": extraction.model_copy(update={"source_metadata": metadata})})
    restored = manual_investigator_draft_from_source(legacy)
    assert restored.fears_and_weaknesses is None and restored.social_background is None
    assert restored.significant_people == _draft().significant_people
    assert build_manual_investigator_preview(restored).character.name == _draft().investigator_name


def test_creation_weakness_reaches_only_owner_dossier_and_survives_restart(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    service = client.app.state.session_service
    session = service.repository.get(SOURCE_ID)
    old_version = session.state_version
    source, _ = build_manual_investigator_source(_draft().model_copy(update={"fears_and_weaknesses": FEAR}))
    service._apply_character_sheet_extraction_to_session(
        session, actor_id="investigator-1", source=source,
        sync_policy=CharacterImportSyncPolicy.FORCE_REPLACE, force_apply_manual_review=True,
        current_time=datetime.now(timezone.utc), language=session.language_preference,
    )
    assert session.character_states["investigator-1"].background_dossier.current.fears_and_weaknesses == FEAR
    session.state_version += 1
    service.repository.save(session, expected_version=old_version, reason="qa_import")
    for index in range(1, 5):
        view = service.get_session_view(SOURCE_ID, viewer_id=f"investigator-{index}", viewer_role=ViewerRole.INVESTIGATOR)
        assert (FEAR in view.model_dump_json()) == (index == 1)
        assert (FEAR in build_investigator_card_export(view).model_dump_json()) == (index == 1)
        page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-{index}")
        assert (FEAR in page.text) == (index == 1)
    assert FEAR not in build_session_record(session).model_dump_json()
    for path in [f"/app/sessions/{SOURCE_ID}", f"/app/sessions/{SOURCE_ID}/recap"]:
        assert FEAR not in client.get(path).text
    context = AiTurnContextBuilder(service)
    for role, actor in [(AiTableRole.KEEPER, None), (AiTableRole.PLAYER, "investigator-1")]:
        assert FEAR not in context.build_context(SOURCE_ID, role=role, actor_id=actor).to_stable_json()
    with TestClient(create_app(client.app.state.settings)) as restarted:
        restored = restarted.app.state.session_service.repository.get(SOURCE_ID)
        assert restored.character_states["investigator-1"].background_dossier.current.fears_and_weaknesses == FEAR
