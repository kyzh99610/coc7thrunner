from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path
from threading import Barrier, Event
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.api.routes.character_sheet_review import (
    imported_character_review_values,
    review_draft_from_form,
)
import coc_runner.application.knowledge_service as knowledge_module
from coc_runner.application.imported_character_review import (
    build_reviewed_imported_character,
    imported_character_fingerprint,
    preview_imported_character_review,
)
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.character_sheet_review import validate_reviewed_character_resources
from coc_runner.domain.models import Character, CharacterAttributes
from coc_runner.main import create_app
from tests.helpers import all_sessions, part
from knowledge.schemas import CharacterSheetExtraction, CharacterSheetImportRequest, KnowledgeSourceState


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "coc7th rules and templates/sample templates/Bruce vain.xlsx"


@pytest.fixture
def source(client: TestClient) -> KnowledgeSourceState:
    return client.app.state.knowledge_service.import_uploaded_character_sheet(
        filename="Bruce vain.xlsx", workbook_bytes=SAMPLE.read_bytes(),
    ).source


def _url(source: KnowledgeSourceState) -> str:
    return f"/app/knowledge/{source.source_id}/review-character-sheet"


def _form(source: KnowledgeSourceState) -> dict[str, str]:
    return {
        **imported_character_review_values(source),
        "reviewer_name": "测试主持人",
        "review_note": "已对照人物卡检查职业、技能和武器；空白占位技能保持未填。",
        "keeper_review_confirmed": "confirmed",
        "intent": "save",
    }


def _load(client: TestClient, source: KnowledgeSourceState) -> KnowledgeSourceState:
    return client.app.state.knowledge_service.get_source(source.source_id)


def _setup(client: TestClient, source: KnowledgeSourceState) -> str:
    response = client.post("/app/setup", data={
        "keeper_name": "复核自测主持人", "scenario_template": "fog_harbor_bells",
        "investigator_1_source_id": source.source_id,
        "investigator_2_name": "同行调查员", "investigator_2_profile": "field_medic",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    return response.headers["location"].rsplit("/", 1)[-1]


def test_upload_detail_has_keeper_review_entry_and_get_never_writes(client: TestClient, source: KnowledgeSourceState) -> None:
    detail = client.get(f"/app/knowledge/{source.source_id}")
    page = client.get(_url(source))
    assert page.status_code == 200
    assert 'name="luck"' in page.text and 'value="80"' in page.text
    assert "都读出来了" in page.text and "读卡时有疑问的地方" not in page.text
    assert page.headers["cache-control"] == "no-store"
    assert _load(client, source) == source


def test_preview_does_not_write_and_requires_confirmation_again(client: TestClient, source: KnowledgeSourceState) -> None:
    values = {**_form(source), "investigator_name": "修订后的调查员", "intent": "preview"}
    page = client.post(_url(source), data=values)
    assert page.status_code == 200, page.text
    assert "还没保存" in page.text
    assert "名字：布鲁斯·维恩 → 修订后的调查员" in page.text
    assert 'name="keeper_review_confirmed" value="confirmed" checked' not in page.text
    assert _load(client, source) == source
    assert all_sessions(client.app.state.session_service) == []


def test_browser_crlf_round_trip_keeps_unedited_notes_byte_for_byte(source: KnowledgeSourceState) -> None:
    values = {key: value.replace("\r\n", "\n").replace("\n", "\r\n") for key, value in _form(source).items()}
    values["investigator_name"] = "只改姓名"
    preview = preview_imported_character_review(source, review_draft_from_form(values))
    assert preview.changed_fields == ["investigator_name"]
    for field in ("background_traits", "campaign_notes", "secrets"):
        assert getattr(preview.extraction, field) == getattr(source.character_sheet_extraction, field)


def test_confirmation_preserves_original_and_full_provenance(client: TestClient, source: KnowledgeSourceState) -> None:
    original = source.character_sheet_extraction.model_copy(deep=True)
    values = {**_form(source), "luck": "51", "investigator_name": "新姓名", "review_note": "人工纠正幸运与姓名。"}
    response = client.post(_url(source), data=values, follow_redirects=True)
    saved = _load(client, source)
    assert response.status_code == 200, response.text
    assert saved.character_sheet_extraction.derived_stats["luck"] == 51
    assert saved.source_title_zh == "新姓名 人物卡"
    assert saved.character_sheet_review.manual_review_required is False
    assert saved.character_sheet_review.warnings == source.character_sheet_review.warnings
    assert saved.character_sheet_extraction.ambiguous_fields == original.ambiguous_fields
    revision = saved.character_sheet_revisions[0]
    assert revision.previous_extraction == original
    assert revision.approved_extraction == saved.character_sheet_extraction
    assert revision.previous_review == source.character_sheet_review
    assert revision.reviewer_name == "测试主持人"
    assert revision.previous_fingerprint == imported_character_fingerprint(source)
    for key in ("template_profile", "field_provenance", "source_metadata", "weapons", "melee_weapons", "secrets", "campaign_notes"):
        assert getattr(saved.character_sheet_extraction, key) == getattr(original, key)
    assert saved.is_authoritative is False
    assert saved.source_path is None and saved.raw_text is None
    assert saved.default_visibility == source.default_visibility


def test_name_and_note_of_the_reviewer_may_stay_empty(client: TestClient, source: KnowledgeSourceState) -> None:
    values = {**_form(source), "reviewer_name": "", "review_note": ""}
    assert client.post(_url(source), data=values, follow_redirects=False).status_code == 303
    revision = _load(client, source).character_sheet_revisions[0]
    assert (revision.reviewer_name, revision.review_note) == ("主持人", "")


def test_confirmation_missing_rejects_without_write(client: TestClient, source: KnowledgeSourceState) -> None:
    values = _form(source)
    values["keeper_review_confirmed"] = ""
    response = client.post(_url(source), data=values)
    assert response.status_code == 400
    assert _load(client, source) == source


@pytest.mark.parametrize(("field", "value"), [
    ("strength", "100"), ("age", "14"), ("hp", "99"), ("mp", "99"),
    ("san", "100"), ("luck", "-1"), ("armor", "-1"),
    ("skills_text", "侦查=101"), ("skills_text", "侦查=30\n侦查=40"),
    ("skills_text", "侦查=" + "9" * 5000), ("skills_text", ""),
    ("investigator_name", "   "), ("intent", "approve_all"),
])
def test_invalid_fields_are_rejected_without_overwriting(client: TestClient, source: KnowledgeSourceState, field: str, value: str) -> None:
    response = client.post(_url(source), data={**_form(source), field: value})
    assert response.status_code == 400, response.text
    assert "没有保存" in response.text
    assert _load(client, source) == source


def test_zero_current_resources_not_refilled(client: TestClient, source: KnowledgeSourceState) -> None:
    values = {**_form(source), "hp": "0", "mp": "0", "san": "0", "luck": "0"}
    response = client.post(_url(source), data=values, follow_redirects=False)
    assert response.status_code == 303, response.text
    saved = _load(client, source)
    assert all(saved.character_sheet_extraction.derived_stats[key] == 0 for key in ("hp", "mp", "san", "luck"))


@pytest.mark.parametrize("skills", [{"克苏鲁神话": 50}, {"克苏鲁神话": 0, "Cthulhu Mythos": 50}])
def test_domain_review_sanity_cap_uses_rulebook_and_all_aliases(skills: dict[str, int]) -> None:
    character = Character(name="测试", occupation="研究员", age=30, attributes=CharacterAttributes(**{
        key: 60 for key in CharacterAttributes.model_fields
    }), skills=skills)
    assert validate_reviewed_character_resources(character, hit_points=0, magic_points=0, sanity=49) == 49
    with pytest.raises(ValueError, match="理智最多"):
        validate_reviewed_character_resources(character, hit_points=12, magic_points=12, sanity=50)


def test_review_does_not_silently_clamp_sanity_or_approve_over_cap(client: TestClient, source: KnowledgeSourceState) -> None:
    values = {**_form(source), "skills_text": "克苏鲁神话=50\n侦查=70\n图书馆使用=60", "san": "60"}
    response = client.post(_url(source), data=values)
    assert response.status_code == 400
    assert _load(client, source) == source
    accepted = client.post(_url(source), data={**values, "san": "49"}, follow_redirects=False)
    assert accepted.status_code == 303


def test_duplicate_and_stale_tabs_do_not_overwrite(client: TestClient, source: KnowledgeSourceState) -> None:
    values = _form(source)
    first = client.post(_url(source), data=values, follow_redirects=False)
    assert first.status_code == 303
    saved = _load(client, source)
    for intent in ("preview", "save"):
        repeated = client.post(_url(source), data={**values, "intent": intent, "luck": "1"})
        assert repeated.status_code == 409
        assert _load(client, source) == saved


def test_concurrent_reviews_have_exactly_one_winner(client: TestClient, source: KnowledgeSourceState, monkeypatch: pytest.MonkeyPatch) -> None:
    service = client.app.state.knowledge_service
    original_save = service.repository.save_source_if_unchanged
    barrier = Barrier(2)

    def competing_save(candidate: KnowledgeSourceState, *, expected_source: KnowledgeSourceState) -> bool:
        barrier.wait(timeout=10)
        return original_save(candidate, expected_source=expected_source)

    monkeypatch.setattr(service.repository, "save_source_if_unchanged", competing_save)

    def worker(luck: int) -> bool:
        try:
            service.review_imported_character(
                source.source_id, review_draft_from_form({**_form(source), "luck": str(luck)}),
                expected_fingerprint=imported_character_fingerprint(source),
            )
        except ConflictError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, (23, 47)))
    assert sorted(results) == [False, True]
    saved = _load(client, source)
    assert len(saved.character_sheet_revisions) == 1
    assert saved.character_sheet_revisions[0].previous_extraction == source.character_sheet_extraction


def test_reviewed_source_survives_restart_reupload_and_reimport(client: TestClient, source: KnowledgeSourceState) -> None:
    assert client.post(_url(source), data={**_form(source), "luck": "51"}, follow_redirects=False).status_code == 303
    saved = _load(client, source)
    with TestClient(create_app(Settings(db_url=str(client.app.state.settings.db_url)))) as restarted:
        service = restarted.app.state.knowledge_service
        duplicate = service.import_uploaded_character_sheet(filename="renamed.xlsx", workbook_bytes=SAMPLE.read_bytes())
        assert duplicate.created is False
        assert duplicate.source == saved
        result = service.import_character_sheet(CharacterSheetImportRequest(source_id=source.source_id))
        assert result.source == saved
        page = restarted.get(_url(saved))
        assert "最初读到的是 布鲁斯·维恩" in page.text
        assert "检查过 1 次" in page.text
        assert 'value="51"' in page.text


def _path_source(client: TestClient, source: KnowledgeSourceState) -> KnowledgeSourceState:
    local_source = source.model_copy(deep=True, update={
        "source_id": "legacy-path-character", "source_path": str(SAMPLE),
        "document_identity": "legacy-path-character",
        "source_metadata": {"creation_origin": "local_path"},
    })
    client.app.state.knowledge_service.repository.create_source(local_source)
    return local_source


def test_prepare_path_import_has_no_partial_persistence(client: TestClient, source: KnowledgeSourceState) -> None:
    local_source = _path_source(client, source)
    service = client.app.state.knowledge_service
    cached_sources = dict(service.ingestor._registered_sources)
    prepared, extraction = service.ingestor.prepare_character_sheet_import(local_source)
    assert extraction is not None and prepared.character_sheet_extraction == extraction
    assert _load(client, local_source) == local_source
    assert service.ingestor._registered_sources == cached_sources
    reviewed = service.review_imported_character(
        local_source.source_id, review_draft_from_form({**_form(local_source), "luck": "51"}),
        expected_fingerprint=imported_character_fingerprint(local_source),
    )
    result = service.import_character_sheet(CharacterSheetImportRequest(source_id=local_source.source_id))
    assert result.source == reviewed


@pytest.mark.parametrize("fallback_parser", [False, True])
@pytest.mark.parametrize("web_form", [False, True])
def test_path_reimport_cannot_overwrite_concurrent_keeper_review(
    client: TestClient, source: KnowledgeSourceState, monkeypatch: pytest.MonkeyPatch,
    fallback_parser: bool, web_form: bool,
) -> None:
    local_source = _path_source(client, source)
    service = client.app.state.knowledge_service
    parsing = Event()
    finish_parsing = Event()

    def delayed_parse(stale_source: KnowledgeSourceState) -> CharacterSheetExtraction:
        parsing.set()
        assert finish_parsing.wait(timeout=10)
        assert stale_source.character_sheet_extraction is not None
        return stale_source.character_sheet_extraction.model_copy(deep=True)

    def unsupported_template(_: KnowledgeSourceState) -> CharacterSheetExtraction:
        raise ValueError("Use the generic XLSX parser.")

    monkeypatch.setattr(
        knowledge_module, "parse_coc7th_template_card_source",
        unsupported_template if fallback_parser else delayed_parse,
    )
    if fallback_parser:
        monkeypatch.setattr(service.ingestor, "_parse_character_sheet_xlsx", delayed_parse)

    def reimport() -> Response:
        if web_form:
            return client.post(f"/app/knowledge/{local_source.source_id}/import-character-sheet")
        return client.post("/knowledge/import-character-sheet", json={"source_id": local_source.source_id})

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(reimport)
        try:
            assert parsing.wait(timeout=10)
            reviewed = service.review_imported_character(
                local_source.source_id,
                review_draft_from_form({**_form(local_source), "luck": "51"}),
                expected_fingerprint=imported_character_fingerprint(local_source),
            )
        finally:
            finish_parsing.set()
        response = pending.result(timeout=10)
    assert response.status_code == 409, response.text
    assert _load(client, local_source) == reviewed


def test_review_updates_only_future_sessions_and_preserves_secret_scoping(client: TestClient, source: KnowledgeSourceState) -> None:
    service = client.app.state.session_service
    existing_session = _setup(client, source)
    before = service.snapshot_session(existing_session)
    values = {
        **_form(source), "investigator_name": "修订调查员", "luck": "51",
        "campaign_notes": "PRIVATE-CARD-NOTE-771", "secrets": "KEEPER-CARD-TRUTH-772",
        "review_note": "AUDIT-KEEPER-NOTE-773",
    }
    response = client.post(_url(source), data=values, follow_redirects=False)
    assert response.status_code == 303, response.text
    assert service.snapshot_session(existing_session) == before
    new_session = _setup(client, source)
    snapshot = service.snapshot_session(new_session)
    new_state = snapshot["character_states"]["investigator-1"]
    assert new_state["import_review_pending"] is False
    assert new_state["import_manual_review_required"] is False
    assert new_state["current_luck"] == 51
    review_page = client.get(_url(source))
    assert values["secrets"] in review_page.text
    assert values["campaign_notes"] in review_page.text
    assert values["review_note"] in review_page.text
    for route in (
        "/app/setup", f"/app/knowledge/{source.source_id}",
        f"/app/sessions/{new_session}/investigator/investigator-2",
    ):
        page = client.get(route)
        assert page.status_code == 200
        assert values["secrets"] not in page.text
        assert values["campaign_notes"] not in page.text
        assert values["review_note"] not in page.text
    owner = client.get(f"/app/sessions/{new_session}/investigator/investigator-1")
    assert owner.status_code == 200
    assert " (0)</option>" not in owner.text
    assert values["campaign_notes"] in owner.text
    assert values["secrets"] not in owner.text


def test_second_review_preserves_first_original_and_intermediate_final(client: TestClient, source: KnowledgeSourceState) -> None:
    service = client.app.state.knowledge_service
    first = service.review_imported_character(source.source_id, review_draft_from_form({**_form(source), "luck": "40"}), expected_fingerprint=imported_character_fingerprint(source))
    second = service.review_imported_character(source.source_id, review_draft_from_form({**_form(first), "luck": "41"}), expected_fingerprint=imported_character_fingerprint(first))
    assert second.character_sheet_revisions[0] == first.character_sheet_revisions[0]
    assert second.character_sheet_revisions[1].previous_extraction == first.character_sheet_extraction
    assert second.character_sheet_revisions[0].previous_extraction == source.character_sheet_extraction


def test_review_escaping_and_form_tampering(client: TestClient, source: KnowledgeSourceState) -> None:
    attack = '<img src=x onerror="alert(1)">'
    values = {**_form(source), "investigator_name": attack, "secrets": attack, "review_note": attack, "intent": "preview"}
    page = client.post(_url(source), data=values)
    assert page.status_code == 200
    assert attack not in page.text and "&lt;img" in page.text
    for extra in ("expected_fingerprint=forged", "source_path=data/coc_runner.db", "is_authoritative=true"):
        malformed = client.post(_url(source), content=urlencode(_form(source)) + "&" + extra, headers={"content-type": "application/x-www-form-urlencoded"})
        assert malformed.status_code == 400
    oversized = client.post(_url(source), content=b"x" * (256 * 1024 + 1), headers={"content-type": "application/x-www-form-urlencoded"})
    assert oversized.status_code in {400, 413}
    assert _load(client, source) == source


def test_review_requires_local_browser_capability_and_same_origin(client: TestClient, source: KnowledgeSourceState) -> None:
    origin = "http://127.0.0.1:8765"
    with TestClient(client.app, base_url=origin, client=("127.0.0.1", 41000)) as network:
        assert network.post(_url(source), data=_form(source), follow_redirects=False).status_code == 403
        assert network.get(_url(source)).status_code == 200
        denied = network.post(_url(source), data=_form(source), headers={"Origin": "http://outside.invalid"})
        assert denied.status_code == 403
        assert _load(network, source) == source
        accepted = network.post(_url(source), data=_form(source), headers={"Origin": origin}, follow_redirects=False)
        assert accepted.status_code == 303


def test_wrong_source_and_missing_source_fail_closed(client: TestClient, source: KnowledgeSourceState) -> None:
    wrong = source.model_copy(update={"source_format": "json"})
    with pytest.raises(ValueError, match="手动创建的人物卡请用"):
        preview_imported_character_review(wrong, review_draft_from_form(_form(source)))
    assert client.get("/app/knowledge/not-found/review-character-sheet").status_code == 404
    assert client.post("/app/knowledge/not-found/review-character-sheet", data=_form(source)).status_code == 404
    with pytest.raises(ConflictError):
        build_reviewed_imported_character(source, review_draft_from_form(_form(source)), expected_fingerprint="forged")


def test_legacy_source_serialization_omits_empty_revision_field(source: KnowledgeSourceState) -> None:
    assert "character_sheet_revisions" not in source.model_dump(mode="json")
    assert KnowledgeSourceState.model_validate_json(source.model_dump_json()) == source


def test_a_keeper_may_grant_hit_points_but_not_take_the_rules_away(client: TestClient, source: KnowledgeSourceState) -> None:
    refused = client.post(_url(source), data={**_form(source), "hp_max": "13", "hp": "13"})
    assert refused.status_code == 400 and "生命上限至少 14" in refused.text
    assert _load(client, source) == source
    granted = client.post(_url(source), data={**_form(source), "hp_max": "16", "hp": "15"}, follow_redirects=False)
    assert granted.status_code == 303, granted.text
    session_id = _setup(client, source)
    person = client.app.state.session_service.repository.get(session_id)
    seat = next(one for one in person.participants if one.actor_id == "investigator-1")
    assert seat.character.max_hit_points == 16
    assert person.character_states["investigator-1"].current_hit_points == 15


def test_weapons_can_be_put_right_while_looking_over_a_card(client: TestClient, source: KnowledgeSourceState) -> None:
    assert source.character_sheet_extraction is not None
    dart = source.character_sheet_extraction.melee_weapons[0]
    gun = "左轮手枪 | 射击（手枪） | 40 | 1d10 | 15 | 是 | 1 | 6 | 100 | 12"
    written = {**_form(source), "weapons_text": gun, "melee_weapons_text": f"{_form(source)['melee_weapons_text']}\n短棍 | 斗殴 | 60 | 1d6+DB | 否"}
    preview = client.post(_url(source), data={**written, "intent": "preview"})
    assert preview.status_code == 200 and "左轮手枪" in preview.text and "短棍" in preview.text
    assert client.post(_url(source), data=written, follow_redirects=False).status_code == 303
    checked = _load(client, source).character_sheet_extraction
    assert checked is not None
    assert checked.melee_weapons[0] == dart, "a line nobody touched keeps where it was read from"
    assert [one.name for one in checked.melee_weapons] == [dart.name, "短棍"] and checked.melee_weapons[1].source_anchor is None
    assert (checked.weapons[0].magazine_capacity, checked.weapons[0].starting_reserve_ammo) == (6, 12)
    session = client.app.state.session_service.repository.get(_setup(client, source))
    seat = next(one for one in session.participants if one.actor_id == "investigator-1")
    assert [one.name for one in seat.character.weapons] == ["左轮手枪"]
    state = session.character_states["investigator-1"].weapon_states[seat.character.weapons[0].weapon_id]
    assert (state.loaded_ammo, state.reserve_ammo) == (6, 12)


@pytest.mark.parametrize(("field", "line", "said"), [
    ("weapons_text", "左轮手枪 | 射击（手枪） | 40 | 很疼 | 15 | 是 | 1 | 6 | 100 | 12", "左轮手枪"),
    ("melee_weapons_text", "短棍 | 斗殴 | 六十 | 1d6 | 否", "短棍"),
])
def test_a_weapon_that_makes_no_sense_is_named(
    client: TestClient, source: KnowledgeSourceState, field: str, line: str, said: str,
) -> None:
    answer = client.post(_url(source), data={**_form(source), field: line})
    assert answer.status_code == 400
    assert said in part(answer.text, "main-content") and line in unescape(answer.text)
    assert _load(client, source) == source
