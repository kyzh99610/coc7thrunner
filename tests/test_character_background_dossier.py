from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.web_character_background import background_href, background_request
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.investigator_card_export import build_investigator_card_export
from coc_runner.application.investigator_creation import build_manual_investigator_source
from coc_runner.domain.character_background import (
    BACKGROUND_LABELS, BackgroundAmendmentRequest, BackgroundDossier, BackgroundRevision,
    CharacterBackground, amend_background,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import CharacterImportSyncPolicy, SessionState, ViewerRole
from coc_runner.main import create_app
from coc_runner.domain.session_record import build_session_record
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID, SOURCE_ID, _start_source, _resolve, _follow_up,
)
from tests.test_manual_investigator_creation import _draft
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE = "妹妹仍住在旧灯塔，这是我不能公开的牵挂。"
FINAL = "我不再相信每份官方记录，但仍会核对证据。"


def _raw(client: TestClient, sid: str = SOURCE_ID) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _form(client: TestClient, *, actor: str = "investigator-1", sid: str = SOURCE_ID, **values: str) -> dict[str, str]:
    session = _raw(client, sid)
    dossier = session.character_states[actor].background_dossier
    current = dossier.current if dossier else CharacterBackground()
    return {
        "operator_id": KEEPER_ID, "expected_state_version": str(session.state_version),
        **{f"background_{field}": getattr(current, field) for field in BACKGROUND_LABELS},
        "background_significant_people": PRIVATE, "background_ideology_and_beliefs": FINAL,
        "reason": "玩家在本案结束前明确要求保留这段经历的变化。",
        "player_agreement_confirmed": "true", "amendment_confirmed": "true", **values,
    }


def _post(client: TestClient, *, actor: str = "investigator-1", sid: str = SOURCE_ID, **values: str):
    return client.post(background_href(sid, actor), data=_form(client, actor=actor, sid=sid, **values))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_human_confirmed_background_changes_only_target_dossier_and_private_receipt(client: TestClient, count: int) -> None:
    _start_source(client, participant_count=count)
    before = _raw(client).model_dump(mode="json")
    assert _post(client).status_code == 200
    after = _raw(client).model_dump(mode="json")
    for field in before.keys() - {"state_version", "updated_at", "audit_log", "timeline", "character_states"}:
        assert before[field] == after[field], field
    for actor, original in before["character_states"].items():
        updated = after["character_states"][actor]
        for key in original.keys() - {"last_updated_at", "background_dossier"}:
            assert updated[key] == original[key], key
        if actor != "investigator-1":
            assert updated == original
    dossier = _raw(client).character_states["investigator-1"].background_dossier
    assert dossier.current.significant_people == PRIVATE
    assert dossier.current.ideology_and_beliefs == FINAL
    assert len(dossier.revisions) == 1
    event = _raw(client).timeline[-1]
    assert event.visible_to == ["investigator-1"] and PRIVATE not in event.model_dump_json()
    assert PRIVATE not in json.dumps(after["audit_log"], ensure_ascii=False)


def test_history_preserves_corrections_explicit_clear_and_legacy_notes(client: TestClient) -> None:
    _start_source(client)
    original_notes = _raw(client).participants[0].character.notes
    assert _post(client).status_code == 200
    assert _post(client, background_significant_people="", background_traits="我会先听完对方的解释。").status_code == 200
    session = _raw(client)
    dossier = session.character_states["investigator-1"].background_dossier
    assert dossier.current.significant_people == ""
    assert dossier.revisions[0].final.significant_people == PRIVATE
    assert session.participants[0].character.notes == original_notes
    page = client.get(background_href(SOURCE_ID, "investigator-1"))
    assert "原：" in page.text and "改为：" in page.text and PRIVATE in page.text
    assert 'name="background_fears_and_weaknesses"' in page.text
    assert "不是诊断" in page.text


@pytest.mark.parametrize("change", ["no_player_agreement", "no_keeper_confirmation", "short_reason", "long_text", "missing_field", "wrong_operator", "unknown_actor", "stale", "same"])
def test_invalid_or_stale_edit_has_no_writes_and_retains_text(client: TestClient, change: str) -> None:
    _start_source(client)
    form = _form(client)
    actor = "investigator-1"
    if change == "no_player_agreement":
        form.pop("player_agreement_confirmed")
    elif change == "no_keeper_confirmation":
        form.pop("amendment_confirmed")
    elif change == "short_reason":
        form["reason"] = "    "
    elif change == "long_text":
        form["background_traits"] = "人" * 601
    elif change == "missing_field":
        form.pop("background_traits")
    elif change == "wrong_operator":
        form["operator_id"] = "investigator-1"
    elif change == "unknown_actor":
        actor = "intruder"
    elif change == "stale":
        assert _post(client, background_traits="第一份背景定稿。").status_code == 200
    elif change == "same":
        assert _post(client).status_code == 200
        form = _form(client)
    before = _raw(client).model_dump(mode="json")
    response = client.post(background_href(SOURCE_ID, actor), data=form)
    assert response.status_code in {400, 403, 409, 422}, response.text
    assert _raw(client).model_dump(mode="json") == before
    if change != "unknown_actor":
        assert PRIVATE in response.text and "你的输入仍在下方" in response.text
        assert 'value="true" required checked' not in response.text
    if change == "stale":
        assert response.status_code == 409


def test_private_dossier_does_not_publish_or_enter_ai_and_prints_only_own_current_background(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    assert _post(client, background_traits='<img src="https://invalid.example">').status_code == 200
    service = client.app.state.session_service
    for i in range(1, 5):
        view = service.get_session_view(SOURCE_ID, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        assert (PRIVATE in view.model_dump_json()) == (i == 1)
        card = build_investigator_card_export(view)
        assert (PRIVATE in card.model_dump_json()) == (i == 1)
    public_record = build_session_record(_raw(client)).model_dump_json()
    assert PRIVATE not in public_record
    for path in [f"/app/sessions/{SOURCE_ID}", f"/app/sessions/{SOURCE_ID}/recap",
                 f"/app/sessions/{SOURCE_ID}/investigator/investigator-2"]:
        assert PRIVATE not in client.get(path).text
    own = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert "我的人物背景" in own.text and PRIVATE in own.text
    card_page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/character-card")
    assert PRIVATE in card_page.text and "&lt;img" in card_page.text
    assert '<img src="https://invalid.example">' not in card_page.text
    builder = AiTurnContextBuilder(service)
    for role, actor in [(AiTableRole.KEEPER, None), (AiTableRole.PLAYER, "investigator-1")]:
        assert PRIVATE not in builder.build_context(SOURCE_ID, role=role, actor_id=actor).to_stable_json()


def test_real_network_role_and_csrf_boundary_cannot_be_bypassed_with_keeper_id(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    assert _post(client).status_code == 200
    app = client.app
    access = app.state.session_role_access
    url = background_href(SOURCE_ID, "investigator-1")
    with _network_client(app) as player, _network_client(app) as keeper:
        for peer, role in [(player, "investigator-1"), (keeper, "keeper")]:
            peer.get(f"/app/sessions/{SOURCE_ID}/join")
            assert peer.post(f"/app/sessions/{SOURCE_ID}/join", data={"code": access.code_for(SOURCE_ID, role)},
                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        before = _raw(client).model_dump_json()
        assert player.get(url, follow_redirects=False).status_code in {303, 403}
        assert player.post(url, data=_form(client), headers={"origin":LOCAL_ORIGIN}).status_code == 403
        page = keeper.get(url)
        assert page.status_code == 200 and PRIVATE in page.text
        assert keeper.post(url, data=_form(client, background_traits="不替玩家做决定。"),
                           headers={"origin":"https://invalid.example"}).status_code == 403
        assert _raw(client).model_dump_json() == before
        assert keeper.post(url, data=_form(client, background_traits="不替玩家做决定。"),
                           headers={"origin":LOCAL_ORIGIN}).status_code == 200


def test_atomic_duplicate_and_conflicting_submissions_do_not_overwrite(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    forms = [_form(client, background_traits=f"不同的最终特质 {i}") for i in range(2)]
    def save(form: dict[str, str]) -> bool:
        try:
            service.amend_character_background(SOURCE_ID, "investigator-1", background_request(form))
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, forms)) == [False, True]
    assert len(_raw(client).character_states["investigator-1"].background_dossier.revisions) == 1


def test_read_projection_repairs_are_not_committed_with_background_edit(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    session = _raw(client)
    old = session.state_version
    session.canonical_state = None
    session.state_version += 1
    service.repository.save(session, expected_version=old, reason="qa_legacy")
    before = _raw(client)
    assert _post(client).status_code == 200
    after = _raw(client)
    assert after.canonical_state is None and after.progress_state == before.progress_state


def test_background_carries_across_cases_without_changing_source(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    assert _post(client).status_code == 200
    resolved = _resolve(client, SOURCE_ID)
    before = _raw(client).model_dump_json()
    readonly = _post(client, background_traits="不应写入已结束的旧案。")
    assert readonly.status_code == 400 and _raw(client).model_dump_json() == before
    follow_up = _follow_up(client, resolved)
    sid = follow_up["session_id"]
    carried = _raw(client, sid).character_states["investigator-1"].background_dossier
    assert carried == _raw(client).character_states["investigator-1"].background_dossier
    assert _post(client, sid=sid, background_traits="经历两案后仍不轻易下结论。").status_code == 200
    assert _raw(client).model_dump_json() == before
    assert _raw(client, sid).character_states["investigator-1"].background_dossier.revisions[-1].session_id == sid


def test_background_is_durable_and_participates_in_explicit_keeper_rollback(client: TestClient) -> None:
    _start_source(client)
    assert _post(client).status_code == 200
    saved = _raw(client)
    assert _post(client, background_traits="本次演练中的错误定稿。").status_code == 200
    current = _raw(client)
    response = client.post(f"/sessions/{SOURCE_ID}/rollback", json={
        "target_version": saved.state_version, "expected_state_version": current.state_version,
    })
    assert response.status_code == 200, response.text
    assert _raw(client).character_states["investigator-1"].background_dossier == saved.character_states["investigator-1"].background_dossier
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _raw(restarted).model_dump_json() == _raw(client).model_dump_json()


def test_structured_creation_background_seeds_once_and_reimport_preserves_revisions(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    source, _ = build_manual_investigator_source(_draft())
    session = _raw(client)
    original_version = session.state_version
    def sync() -> None:
        service._apply_character_sheet_extraction_to_session(session, actor_id="investigator-1", source=source,
            sync_policy=CharacterImportSyncPolicy.FORCE_REPLACE, force_apply_manual_review=True,
            current_time=datetime.now(timezone.utc), language=session.language_preference)
    sync()
    state = session.character_states["investigator-1"]
    assert state.background_dossier.initial.significant_people == _draft().significant_people
    assert state.background_dossier.initial.fears_and_weaknesses == _draft().fears_and_weaknesses
    session.state_version += 1
    service.repository.save(session, expected_version=original_version, reason="qa_import")
    assert _post(client).status_code == 200
    session = _raw(client)
    approved = session.character_states["investigator-1"].background_dossier.model_dump_json()
    sync()
    assert session.character_states["investigator-1"].background_dossier.model_dump_json() == approved


def test_limits_and_extra_fields_fail_closed_without_reclassifying_private_notes() -> None:
    with pytest.raises(ValidationError):
        CharacterBackground.model_validate({"private_notes":"not a background field"})
    now = datetime.now(timezone.utc)
    history = [BackgroundRevision(session_id="case", scenario_title="旧案", operator_id="kp", created_at=now,
        reason="逐次核对的背景变化", final=CharacterBackground(traits=f"特质 {i}")) for i in range(128)]
    dossier = BackgroundDossier(revisions=history)
    request = BackgroundAmendmentRequest(operator_id="kp", expected_state_version=1,
        final=CharacterBackground(traits="新特质"), reason="不覆盖旧版本的变化", player_agreement_confirmed=True,
        amendment_confirmed=True)
    with pytest.raises(ValueError, match="128"):
        amend_background(dossier, request, session_id="case", scenario_title="旧案", now=now, language="zh-CN")
    with pytest.raises(ValidationError, match="时区"):
        BackgroundDossier(revisions=[history[0].model_copy(update={"created_at":now.replace(tzinfo=None)})])
