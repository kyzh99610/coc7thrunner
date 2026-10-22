from __future__ import annotations

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.application.demo_play_loop import build_fog_harbor_demo_turn_draft, inspect_fog_harbor_demo_round
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ActionEffects, KeeperCheckPromptRequest, KeeperNarrationRequest, KPDraftRequest, VisibilityScope
from coc_runner.main import create_app
from tests.test_ai_actions_do_not_resolve_human_declarations import _start, _state, _human, _ai, _review
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE_OLD = "旧存档第二条声明：我私下核对认出旧案家徽的入住簿。"


def _legacy(client: TestClient, *, fog: bool) -> tuple[str, str, str, str]:
    sid = _start(client, fog=fog)
    first = _human(client, sid)
    peer = _human(client, sid, "investigator-2")
    _review(client, sid, _ai(client, sid, [first]))
    service = client.app.state.session_service
    state = _state(client, sid)
    source = next(action for action in state.authoritative_actions if action.action_id == first)
    legacy = source.model_copy(deep=True, update={
        "action_id": f"action-{uuid4().hex}", "text": PRIVATE_OLD,
        "visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": [source.actor_id],
        "created_at": state.updated_at,
    })
    event = next(event for event in state.timeline if event.structured_payload.get("authoritative_action_id") == first)
    state.authoritative_actions.append(legacy)
    state.timeline.append(event.model_copy(deep=True, update={
        "event_id": f"event-{uuid4().hex}", "text": legacy.text,
        "structured_payload": {**event.structured_payload, "authoritative_action_id": legacy.action_id},
        "visibility_scope": legacy.visibility_scope, "visible_to": legacy.visible_to, "created_at": legacy.created_at,
    }))
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason="synthetic_legacy_unresolved_declarations", expected_version=version)
    return sid, first, legacy.action_id, peer


def _role(client: TestClient, sid: str, role: str) -> None:
    code = client.app.state.session_role_access.code_for(sid, role)
    client.cookies.set(session_role_cookie_name(sid), f"{role}.{code}", domain="testserver.local")


@pytest.mark.parametrize("fog", [False, True])
def test_restored_multiple_declarations_remain_readable_scoped_and_unchanged(client: TestClient, fog: bool) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    before = _state(client, sid).model_dump_json()
    _role(client, sid, "keeper")
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert keeper.status_code == 200
    assert "同一调查员有多条待裁定声明" in keeper.text
    assert PRIVATE_OLD in keeper.text
    _role(client, sid, "investigator-1")
    own = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    assert own.status_code == 200, own.text[:500]
    assert "有多条待裁定声明" in own.text
    assert "investigator-1 独立核对码头记录。" in own.text and PRIVATE_OLD in own.text
    assert 'name="source_player_action_id" required' in own.text
    assert first in own.text and second in own.text
    for suffix in ("", "/live", "/recap"):
        _role(client, sid, "investigator-2")
        response = client.get(f"/app/sessions/{sid}/investigator/investigator-2{suffix}")
        assert response.status_code == 200, response.text[:500]
        assert PRIVATE_OLD not in response.text
    assert _state(client, sid).model_dump_json() == before
    assert set(inspect_player_turn(_state(client, sid)).source_action_ids) == {first, second, peer}
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid).model_dump_json() == before


@pytest.mark.parametrize("fog", [False, True])
def test_ambiguous_web_check_never_guesses_or_rolls_and_does_not_block_peer(client: TestClient, fog: bool) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    backend = RecordingDiceBackend(40)
    client.app.state.session_service.dice_execution_backend = backend
    before = _state(client, sid).model_dump_json()
    _role(client, sid, "investigator-1")
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/skill-check", data={
        "skill_name": "侦查", "dice_modifier": "normal", "expected_state_version": _state(client, sid).state_version,
    }, follow_redirects=False)
    assert response.status_code in {303, 409}
    if response.status_code == 303:
        response = client.get(response.headers["location"])
    assert "多条" in response.text and "逐条" in response.text
    assert _state(client, sid).model_dump_json() == before and backend.requests == []
    _role(client, sid, "investigator-2")
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/skill-check", data={
        "skill_name": "侦查", "dice_modifier": "normal", "expected_state_version": _state(client, sid).state_version,
    }, follow_redirects=False)
    assert response.status_code == 303 and len(backend.requests) == 1
    receipts = inspect_player_turn(_state(client, sid)).rule_check_receipts
    assert len(receipts) == 1 and receipts[0].structured_action["source_player_action_id"] == peer


def test_fog_read_inspection_keeps_all_sources_but_unselected_draft_is_rejected(client: TestClient) -> None:
    sid, first, second, peer = _legacy(client, fog=True)
    state = _state(client, sid)
    assert set(inspect_fog_harbor_demo_round(state).source_action_ids) == {first, second, peer}
    with pytest.raises(ConflictError, match="multiple|duplicate"):
        build_fog_harbor_demo_turn_draft(state)
    with pytest.raises(ConflictError, match="multiple|duplicate"):
        build_fog_harbor_demo_turn_draft(state, source_action_ids=(first, second))
    selected = build_fog_harbor_demo_turn_draft(state, source_action_ids=(first,))
    assert selected.source_action_ids == (first,)
    _role(client, sid, "keeper")
    html = client.get(f"/app/sessions/{sid}/keeper").text
    picker = re.search(r'<fieldset class="keeper-draft-source-picker">(.*?)</fieldset>', html, re.S).group(1)
    assert not re.search(r'<input[^>]*\bchecked\b', picker)


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("reviewed", [False, True])
def test_explicit_withdrawal_restores_one_pending_source_without_discarding_history(
    client: TestClient, fog: bool, reviewed: bool,
) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    before = _state(client, sid)
    _role(client, sid, "investigator-1")
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action/withdraw", data={
        "source_player_action_id": second, "expected_state_version": before.state_version,
        "reason": "这份旧声明暂不继续，请保留原文。", "withdrawal_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303
    after = _state(client, sid)
    assert after.authoritative_actions[:-1] == before.authoritative_actions
    assert after.timeline[:-1] == before.timeline
    assert after.character_states == before.character_states and after.scenario == before.scenario
    assert set(inspect_player_turn(after).source_action_ids) == {first, peer}
    assert client.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
    service = client.app.state.session_service
    result_text = "Keeper 已核对并结清第一份旧声明，其余行动不受影响。"
    if reviewed:
        draft = service.submit_kp_draft(sid, KPDraftRequest(
            draft_text=result_text, structured_action={"source_player_action_ids": [first]},
            visibility_scope="public", effects=ActionEffects(), expected_state_version=after.state_version,
        )).draft_action
        _review(client, sid, draft.draft_id)
    else:
        service.record_keeper_narration(sid, KeeperNarrationRequest(
            operator_id=after.keeper_id, expected_state_version=after.state_version,
            narration_text=result_text, visibility_scope="public", source_player_action_ids=[first], narration_confirmed=True,
        ))
    html = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    turn = re.search(r'<article id="investigator-turn-status"[^>]*>(.*?)</article>', html, re.S).group(1)
    assert result_text in turn and "声明已撤回" not in turn
    assert inspect_player_turn(_state(client, sid)).source_action_ids == (peer,)


@pytest.mark.parametrize("fog", [False, True])
def test_keeper_can_settle_one_selected_old_source_without_closing_private_sibling(client: TestClient, fog: bool) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    service = client.app.state.session_service
    before = _state(client, sid)
    service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        narration_text="公开门禁表已核对，旧声明的这一步处理完毕。", visibility_scope="public",
        source_player_action_ids=[first], narration_confirmed=True,
    ))
    after = _state(client, sid)
    assert set(inspect_player_turn(after).source_action_ids) == {second, peer}
    assert after.authoritative_actions[:len(before.authoritative_actions)] == before.authoritative_actions
    _role(client, sid, "investigator-1")
    own = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    assert own.status_code == 200 and "有多条待裁定声明" not in own.text
    assert "等待 Keeper" in own.text and PRIVATE_OLD in own.text
    _role(client, sid, "investigator-2")
    assert PRIVATE_OLD not in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text


@pytest.mark.parametrize("fog", [False, True])
def test_keeper_requested_check_targets_only_named_old_source_and_still_prevents_replay(client: TestClient, fog: bool) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(40)
    service.dice_execution_backend = backend
    state = _state(client, sid)
    prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=state.keeper_id, target_actor_id="investigator-1", source_player_action_id=first,
        check_kind="skill", check_name="侦查", expected_state_version=state.state_version,
    ))
    _role(client, sid, "investigator-1")
    path = f"/app/sessions/{sid}/investigator/investigator-1/requested-check"
    before = _state(client, sid).model_dump_json()
    request = {"check_prompt_action_id": prompt.action_id, "expected_state_version": _state(client, sid).state_version}
    stale = client.post(path, data={**request, "expected_state_version": request["expected_state_version"] - 1}, follow_redirects=False)
    assert stale.status_code == 409 and backend.requests == []
    assert _state(client, sid).model_dump_json() == before
    # Reuse the running lifespan; starting it again would replace the dice backend.
    other_player = _network_client(client.app)
    try:
        other_player.get(f"/app/sessions/{sid}/join")
        code = client.app.state.session_role_access.code_for(sid, "investigator-2")
        joined = other_player.post(f"/app/sessions/{sid}/join", data={"code": code},
                                   headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        denied = other_player.post(path, data=request, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403 and backend.requests == []
    finally:
        other_player.close()
    _role(client, sid, "investigator-1")
    response = client.post(path, data=request, follow_redirects=False)
    assert response.status_code == 303 and len(backend.requests) == 1
    rolled = _state(client, sid)
    receipt = inspect_player_turn(rolled).rule_check_receipts[-1]
    assert receipt.structured_action["source_player_action_id"] == first
    assert set(inspect_player_turn(rolled).source_action_ids) == {first, second, peer}
    html = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    selector = re.search(r'<select name="source_player_action_id" required>(.*?)</select>', html, re.S).group(1)
    assert f'value="{first}"' not in selector and f'value="{second}"' in selector
    assert 'value="" selected disabled' in selector
    denied = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action/withdraw", data={
        "source_player_action_id": first, "expected_state_version": rolled.state_version,
        "reason": "尝试撤回已有骰点的旧声明。", "withdrawal_confirmed": "true",
    }, follow_redirects=False)
    assert denied.status_code == 409
    assert _state(client, sid) == rolled
    replay = client.post(path, data={**request, "expected_state_version": rolled.state_version}, follow_redirects=False)
    assert replay.status_code == 409 and len(backend.requests) == 1
    assert _state(client, sid) == rolled


@pytest.mark.parametrize("fog", [False, True])
def test_withdrawal_requires_explicit_own_source_and_current_version(client: TestClient, fog: bool) -> None:
    sid, first, second, peer = _legacy(client, fog=fog)
    before = _state(client, sid).model_dump_json()
    _role(client, sid, "investigator-1")
    path = f"/app/sessions/{sid}/investigator/investigator-1/action/withdraw"
    payload = {"expected_state_version": _state(client, sid).state_version,
               "reason": "逐条核对后的撤回。", "withdrawal_confirmed": "true"}
    for values in ({}, {"source_player_action_id": peer}, {"source_player_action_id": "unknown"},
                   {"source_player_action_id": second, "expected_state_version": payload["expected_state_version"] - 1}):
        result = client.post(path, data={**payload, **values}, follow_redirects=False)
        assert result.status_code in {400, 403, 409, 422}
        assert _state(client, sid).model_dump_json() == before


def test_conflict_display_escapes_own_text_and_never_renders_other_investigator_private_content() -> None:
    from coc_runner.api.web_player_declaration import render_pending_declaration_conflict

    html = render_pending_declaration_conflict({"player_turn_status": {"pending_actions": [
        {"actor_id": "self", "text": "<img src=x onerror=alert(1)>", "visibility_scope": "public"},
        {"actor_id": "peer", "text": "NEVER_SHOW_PEER_PRIVATE", "visibility_scope": "investigator_private"},
        {"actor_id": "self", "text": "<script>own text</script>", "visibility_scope": "investigator_private"},
    ]}}, "self")
    assert "NEVER_SHOW_PEER_PRIVATE" not in html
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html and "你的 2 条声明" in html
