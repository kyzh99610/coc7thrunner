from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperNarrationNpcOutcome, KeeperNarrationRequest, KPDraftRequest, PlayerActionRequest
from coc_runner.main import create_app
from tests.test_keeper_narration_npc_outcome import _state
from tests.test_local_npc_introduction_reminders import _introduce, _split_table


NPC = "npc.fog_harbor.alan"
TEXT = "阿岚向旅店里的两人介绍自己，仍谨慎地等他们说明来意。_仅本组"


def _outcome(**changes: object) -> dict[str, object]:
    return {"npc_id": NPC, "introduction_only": True, "present_in_current_scene": True,
            "update_confirmed": True, **changes}


def _request(client: TestClient, sid: str) -> dict[str, object]:
    state = _state(client, sid)
    return {"operator_id": state.keeper_id, "expected_state_version": state.state_version,
            "narration_text": TEXT, "visibility_scope": "shared_subset",
            "recipient_actor_ids": ["investigator-1", "investigator-2"],
            "narration_confirmed": True, "npc_outcome": _outcome()}


def _finish_reminder(client: TestClient, sid: str, prompt_id: str) -> None:
    state = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper-prompts/{prompt_id}/status", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "status": "completed", "add_notes": ["已由 Keeper 核对另一地点的原提醒。"],
    })
    assert result.status_code == 200


def test_explicit_introduction_keeps_current_stance_prompts_and_pending_actions(client: TestClient) -> None:
    sid, _ = _split_table(client)
    service = client.app.state.session_service
    for actor in ("investigator-1", "investigator-4"):
        service.submit_player_action(sid, PlayerActionRequest(actor_id=actor,
            expected_state_version=_state(client, sid).state_version, action_text="我向本地工作人员询问旧记录，等待答复。"))
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid))
    assert result.status_code == 201, result.text
    after = _state(client, sid)
    npc = after.canonical_state.npc_runtime[NPC]
    assert npc.stance == before.canonical_state.npc_runtime[NPC].stance == "guarded"
    assert npc.visible_to == ["investigator-1", "investigator-2"]
    assert after.progress_state.queued_kp_prompts == before.progress_state.queued_kp_prompts
    assert inspect_player_turn(after).source_action_ids == inspect_player_turn(before).source_action_ids
    assert after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes and after.current_scene == before.current_scene
    for index in range(1, 5):
        text = client.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": f"investigator-{index}"}).text
        assert (TEXT in text) == (index in {1, 2})
        assert "码头的联络人仍等着原组" not in text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _state(restarted, sid) == after


@pytest.mark.parametrize("changes", [{"stance": "guarded"}, {"stance": "无条件交出所有记录"}])
def test_introduction_and_state_change_are_mutually_exclusive(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="清空 NPC 状态栏"):
        KeeperNarrationNpcOutcome.model_validate(_outcome(**changes))
    with pytest.raises(ValueError, match="请填写 NPC 状态"):
        KeeperNarrationNpcOutcome.model_validate(_outcome(introduction_only=False))


@pytest.mark.parametrize("change", [{"scene_id": None}, {"scene_id": "scene.fog_harbor_inn"},
                                     {"category": "san_aftermath"}])
def test_new_mode_still_respects_global_local_and_rule_prompts(client: TestClient, change: dict[str, object]) -> None:
    sid, _ = _split_table(client, **change)
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid))
    assert result.status_code == 409 and "active_keeper_prompt" in result.text
    assert _state(client, sid) == before


def test_new_mode_cannot_bypass_pending_draft_review(client: TestClient) -> None:
    sid, _ = _split_table(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(draft_text="尚未审核的回答。", expected_state_version=_state(client, sid).state_version))
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid))
    assert result.status_code == 409 and "pending_draft" in result.text
    assert _state(client, sid) == before


@pytest.mark.parametrize("changes", [
    {"npc_outcome": _outcome(update_confirmed=False)},
    {"npc_outcome": _outcome(present_in_current_scene=False)},
    {"visibility_scope": "kp_only", "recipient_actor_ids": []},
    {"recipient_actor_ids": ["investigator-1", "investigator-4"]},
    {"narration_confirmed": False},
])
def test_missing_confirmation_or_nonlocal_audience_cannot_introduce(client: TestClient, changes: dict[str, object]) -> None:
    sid, prompt = _split_table(client)
    _finish_reminder(client, sid, prompt.prompt_id)
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid) | changes)
    assert result.status_code == 400, result.text
    assert _state(client, sid) == before


def test_introduction_only_never_moves_an_npc_from_another_location(client: TestClient) -> None:
    sid, prompt = _split_table(client)
    _finish_reminder(client, sid, prompt.prompt_id)
    state = _state(client, sid)
    state.canonical_state.npc_runtime[NPC].active_scene_id = "scene.fog_harbor_dock"
    version = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, reason="test_npc_elsewhere", expected_version=version)
    before = _state(client, sid)
    assert client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid)).status_code == 400
    assert _state(client, sid) == before


def test_ordinary_update_still_requires_explicit_stance_and_repeat_introduction_is_rejected(client: TestClient) -> None:
    sid, prompt = _split_table(client)
    _finish_reminder(client, sid, prompt.prompt_id)
    assert client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid)).status_code == 201
    before = _state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/narration", json=_request(client, sid))
    assert result.status_code == 400
    assert _state(client, sid) == before


def test_two_introduction_submissions_commit_only_once_and_rollback_revokes_disclosure(client: TestClient) -> None:
    sid, _ = _split_table(client)
    before = _state(client, sid)
    request = KeeperNarrationRequest.model_validate(_request(client, sid))

    def submit(_: int) -> str:
        from coc_runner.domain.errors import ConflictError
        try:
            client.app.state.session_service.record_keeper_narration(sid, request)
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["conflict", "saved"]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = _state(client, sid)
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    from coc_runner.application.ai_turn_context import AiTurnContextBuilder
    from coc_runner.application.ai_provider_contracts import AiTableRole
    # Rollback keeps its audit trail, but revoked narration is not future context.
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(
        sid, role=AiTableRole.PLAYER, actor_id="investigator-1")
    assert TEXT not in context.to_stable_json()


def test_web_can_introduce_without_copying_internal_stance_and_refresh_never_reexecutes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, _ = _split_table(client)
    before = _state(client, sid)
    monkeypatch.setattr(client.app.state.local_llm_service, "generate_assistant", lambda *a, **k: pytest.fail("no provider"))
    html = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'name="npc_introduction_only"' in html and "保留当前态度（状态栏留空）" in html
    fields = {"operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
              "narration_text": TEXT, "visibility_scope": "shared_subset", "narration_confirmed": "true",
              "narration_recipient__investigator-1": "true", "narration_recipient__investigator-2": "true",
              "npc_outcome_id": NPC, "npc_outcome_stance": "", "npc_introduction_only": "true",
              "npc_outcome_present": "true", "npc_outcome_confirmed": "true"}
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=fields, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = _state(client, sid)
    assert after.canonical_state.npc_runtime[NPC].stance == "guarded"
    assert client.get(response.headers["location"]).status_code == 200
    assert _state(client, sid) == after
    assert client.post(f"/app/sessions/{sid}/keeper/narration", data=fields).status_code == 409
    assert _state(client, sid) == after


def test_web_ambiguous_mode_retains_text_but_never_replays_confirmation(client: TestClient) -> None:
    sid, _ = _split_table(client)
    before = _state(client, sid)
    fields = {"operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
              "narration_text": TEXT, "visibility_scope": "shared_subset", "narration_confirmed": "true",
              "narration_recipient__investigator-1": "true", "narration_recipient__investigator-2": "true",
              "npc_outcome_id": NPC, "npc_outcome_stance": "不能悄悄改写的态度", "npc_introduction_only": "true",
              "npc_outcome_present": "true", "npc_outcome_confirmed": "true"}
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=fields)
    assert response.status_code == 400 and "清空 NPC 状态栏" in response.text
    assert TEXT in response.text and "未提交的裁定正文" in response.text
    assert 'name="npc_introduction_only" value="true" checked' not in response.text
    assert _state(client, sid) == before
