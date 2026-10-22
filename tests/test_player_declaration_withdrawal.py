from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import copy

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.application.demo_play_loop import inspect_fog_harbor_demo_round
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest, KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest,
    PlayerActionRequest, KPDraftRequest, ReviewDraftRequest,
    SessionState, SessionStatus, ViewerRole, RollbackRequest,
)
from coc_runner.domain.player_declaration import (
    PLAYER_DECLARATION_WITHDRAWAL, PlayerDeclarationWithdrawalRequest, withdrawn_player_action_ids,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import (
    _start_source, _resolve, _follow_up, SOURCE_ID, KEEPER_ID,
)
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


REASON = "我误写为离开，实际上准备留在码头询问目击者。"


def _state(client: TestClient) -> SessionState:
    return client.app.state.session_service.repository.get(SOURCE_ID)


def _declare(client: TestClient, actor: str = "investigator-1", **overrides):
    return client.app.state.session_service.submit_player_action(SOURCE_ID, PlayerActionRequest(**{
        "actor_id": actor, "action_text": f"{actor} 原先准备离开码头。",
        "expected_state_version": _state(client).state_version, **overrides,
    })).authoritative_action


def _request(client: TestClient, source, **overrides) -> PlayerDeclarationWithdrawalRequest:
    return PlayerDeclarationWithdrawalRequest(**{
        "actor_id": source.actor_id, "source_player_action_id": source.action_id,
        "expected_state_version": _state(client).state_version,
        "reason": REASON, "withdrawal_confirmed": True, **overrides,
    })


def _withdraw(client: TestClient, source, **overrides):
    return client.app.state.session_service.withdraw_player_declaration(SOURCE_ID, _request(client, source, **overrides))


@contextmanager
def _actor_cookie(client: TestClient, actor: str):
    name = session_role_cookie_name(SOURCE_ID)
    previous = [copy(cookie) for cookie in client.cookies.jar if cookie.name == name]
    if previous:
        del client.cookies[name]
    access = client.app.state.session_role_access
    client.cookies.set(name, f"{actor}.{access.code_for(SOURCE_ID, actor)}", domain="testserver.local")
    try:
        yield
    finally:
        if any(cookie.name == name for cookie in client.cookies.jar):
            del client.cookies[name]
        for cookie in previous:
            client.cookies.jar.set_cookie(cookie)


def _web_withdraw(client: TestClient, source, **overrides):
    payload = {"source_player_action_id": source.action_id, "expected_state_version": str(_state(client).state_version),
               "reason": REASON, "withdrawal_confirmed": "true", **overrides}
    with _actor_cookie(client, source.actor_id):
        return client.post(f"/app/sessions/{SOURCE_ID}/investigator/{source.actor_id}/action/withdraw", data=payload, follow_redirects=False)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_withdrawal_keeps_history_world_rules_and_teammates_unchanged(client: TestClient, players: int) -> None:
    _start_source(client, participant_count=players)
    sources = [_declare(client, f"investigator-{i}") for i in range(1, players + 1)]
    before = _state(client).model_dump(mode="json")
    old_round = inspect_fog_harbor_demo_round(_state(client)).round_number
    result = _withdraw(client, sources[0])
    after = _state(client).model_dump(mode="json")
    for field in before.keys() - {"authoritative_actions", "timeline", "audit_log", "state_version", "updated_at"}:
        assert before[field] == after[field], field
    assert after["authoritative_actions"][:-1] == before["authoritative_actions"]
    assert after["timeline"][:-1] == before["timeline"]
    assert after["audit_log"][:-1] == before["audit_log"]
    assert result.effects.model_dump() == sources[0].effects.model_dump()
    assert not result.applied_effects and not result.applied_beat_transitions
    assert result.structured_action["type"] == PLAYER_DECLARATION_WITHDRAWAL
    assert result.structured_action["reason"] == REASON and "。。" not in result.text
    assert inspect_player_turn(_state(client)).source_action_ids == tuple(s.action_id for s in sources[1:])
    assert inspect_fog_harbor_demo_round(_state(client)).round_number == old_round
    assert "investigator-1" in inspect_player_turn(_state(client)).waiting_actor_ids
    assert sources[0].action_id in withdrawn_player_action_ids(_state(client))
    assert REASON not in json.dumps(after["audit_log"], ensure_ascii=False)


def test_withdraw_resubmit_then_keeper_resolves_only_new_action(client: TestClient) -> None:
    _start_source(client)
    old = _declare(client)
    peer = _declare(client, "investigator-2")
    assert _web_withdraw(client, old).status_code == 303
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
    assert "声明已撤回，可以重新选择行动" in page
    assert 'name="action_text"' in page and old.text in page
    assert "<form" not in page.split('id="investigator-turn-status"', 1)[1].split("</article>", 1)[0]
    new = _declare(client, action_text="我沿潮湿脚印检查码头石阶。")
    batch = inspect_fog_harbor_demo_round(_state(client))
    assert set(batch.source_action_ids) == {peer.action_id, new.action_id}
    response = client.post(f"/app/sessions/{SOURCE_ID}/keeper/demo-turn-draft", data={
        "expected_state_version": str(_state(client).state_version)}, follow_redirects=False)
    assert response.status_code == 303
    draft = next(d for d in _state(client).draft_actions if d.review_status == "pending")
    assert old.action_id not in draft.structured_action["source_player_action_ids"]
    reviewed = client.app.state.session_service.review_draft_action(SOURCE_ID, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision="approve", expected_state_version=_state(client).state_version,
    ))
    assert reviewed.reviewed_action is not None
    assert not inspect_player_turn(_state(client)).source_actions
    assert _state(client).progress_state.completed_beats


@pytest.mark.parametrize("overrides,status", [
    ({"reason": " "}, 400), ({"reason": "x" * 301}, 400),
    ({"withdrawal_confirmed": "false"}, 400), ({"expected_state_version": "0"}, 400),
    ({"expected_state_version": "no"}, 400), ({"expected_state_version": "1"}, 409),
])
def test_invalid_request_is_atomic_and_retains_reason(client: TestClient, overrides: dict, status: int) -> None:
    _start_source(client)
    source = _declare(client)
    before = _state(client).model_dump(mode="json")
    response = _web_withdraw(client, source, **overrides)
    assert response.status_code == status
    assert _state(client).model_dump(mode="json") == before
    assert 'name="reason"' in response.text
    assert 'checked' not in response.text.split('name="withdrawal_confirmed"', 1)[1].split("/>", 1)[0]


def test_duplicate_and_concurrent_withdrawals_save_exactly_once(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    request = _request(client, source)
    service = client.app.state.session_service
    def execute() -> bool:
        try:
            service.withdraw_player_declaration(SOURCE_ID, request)
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: execute(), range(2))) == [False, True]
    assert sum(a.structured_action.get("type") == PLAYER_DECLARATION_WITHDRAWAL for a in _state(client).authoritative_actions) == 1
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before


@pytest.mark.parametrize("check_kind", ["skill", "attribute"])
def test_recorded_roll_cannot_be_erased_or_rerolled_by_withdrawing(client: TestClient, check_kind: str) -> None:
    from coc_runner.domain.models import InvestigatorAttributeCheckRequest
    _start_source(client)
    source = _declare(client)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(96)
    service.dice_execution_backend = backend
    payload = {"actor_id": source.actor_id, "source_player_action_id": source.action_id,
               "expected_state_version": _state(client).state_version}
    if check_kind == "skill":
        service.perform_investigator_skill_check(SOURCE_ID, InvestigatorSkillCheckRequest(**payload, skill_name="侦查"))
    else:
        service.perform_investigator_attribute_check(SOURCE_ID, InvestigatorAttributeCheckRequest(**payload, attribute_name="intelligence"))
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError, match="已经检定"):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before and len(backend.requests) == 1
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{source.actor_id}").text
    assert "不能撤回后重掷" in page and 'id="investigator-action-withdrawal"' not in page


def test_keeper_check_request_must_be_cancelled_first(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    service = client.app.state.session_service
    prompt = service.request_investigator_check(SOURCE_ID, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, target_actor_id=source.actor_id, source_player_action_id=source.action_id,
        check_kind="skill", check_name="侦查", expected_state_version=_state(client).state_version,
    ))
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError, match="已请求检定"):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before
    service.cancel_investigator_check(SOURCE_ID, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client).state_version,
    ))
    assert _web_withdraw(client, source).status_code == 303


def test_pending_draft_must_be_rejected_first_and_rejected_draft_stays_rejected(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    client.post(f"/app/sessions/{SOURCE_ID}/keeper/demo-turn-draft", data={"expected_state_version": str(_state(client).state_version)})
    draft = next(d for d in _state(client).draft_actions if d.review_status == "pending")
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError, match="正在审查"):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before
    service = client.app.state.session_service
    service.review_draft_action(SOURCE_ID, draft.draft_id, ReviewDraftRequest(reviewer_id=KEEPER_ID, decision="reject"))
    _withdraw(client, source)
    assert next(d for d in _state(client).draft_actions if d.draft_id == draft.draft_id).review_status == "rejected"
    with pytest.raises((ConflictError, ValueError)):
        service.review_draft_action(SOURCE_ID, draft.draft_id, ReviewDraftRequest(reviewer_id=KEEPER_ID, decision="approve"))


def test_old_source_cannot_roll_via_api_after_withdrawal(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    _withdraw(client, source)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(45)
    service.dice_execution_backend = backend
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError):
        service.perform_investigator_skill_check(SOURCE_ID, InvestigatorSkillCheckRequest(
            actor_id=source.actor_id, source_player_action_id=source.action_id, skill_name="侦查",
            expected_state_version=_state(client).state_version,
        ))
    assert not backend.requests and _state(client).model_dump(mode="json") == before


@pytest.mark.parametrize("decision", ["approve", "edit", "manual_override"])
def test_new_or_edited_draft_cannot_resurrect_withdrawn_declaration(client: TestClient, decision: str) -> None:
    _start_source(client)
    source = _declare(client)
    _withdraw(client, source)
    service = client.app.state.session_service
    draft = service.submit_kp_draft(SOURCE_ID, KPDraftRequest(
        draft_text="不可把已撤回的意图当作执行过的行动。",
        structured_action={"type": "kp_response", **({"source_player_action_id": source.action_id} if decision == "approve" else {})},
    )).draft_action
    before = _state(client).model_dump(mode="json")
    request = ReviewDraftRequest(reviewer_id=KEEPER_ID, decision=decision,
        final_text="不能把旧声明当作新结果。" if decision != "approve" else None,
        final_structured_action={"type": "kp_response", "source_player_action_id": source.action_id} if decision != "approve" else None,
    )
    with pytest.raises(ConflictError, match="声明已由玩家撤回"):
        service.review_draft_action(SOURCE_ID, draft.draft_id, request)
    assert _state(client).model_dump(mode="json") == before


@pytest.mark.parametrize("status", ["paused", "completed", "planned"])
def test_lifecycle_locked_and_resolved_declarations_cannot_withdraw(client: TestClient, status: str) -> None:
    _start_source(client)
    source = _declare(client)
    service = client.app.state.session_service
    state = _state(client)
    expected = state.state_version
    state.status = SessionStatus(status)
    state.state_version += 1
    service.repository.save(state, expected_version=expected, reason="test_lifecycle")
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError, match="进行中的会话"):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before


def test_request_schema_and_generic_player_endpoint_cannot_forge_withdrawal(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    with pytest.raises(ValidationError):
        _request(client, source, effects={"clue_state_effects": []})
    with pytest.raises(ValidationError):
        _request(client, source, expected_state_version=True)
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ValueError):
        _declare(client, structured_action={"type": PLAYER_DECLARATION_WITHDRAWAL, "source_player_action_id": source.action_id})
    assert _state(client).model_dump(mode="json") == before
    with pytest.raises(PermissionError):
        _withdraw(client, source, actor_id="investigator-2")


def test_split_party_withdrawal_preserves_frozen_private_audience(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    source = _declare(client, visibility_scope="shared_subset", visible_to=["investigator-1", "investigator-2"])
    _withdraw(client, source, reason="私密撤回原因：不能让别的分队看到。")
    state = _state(client)
    assert state.authoritative_actions[-1].visible_to == source.visible_to
    for index in range(1, 5):
        page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-{index}").text
        assert ("私密撤回原因" in page) is (index <= 2)
        view = client.app.state.session_service.get_session_view(SOURCE_ID, viewer_id=f"investigator-{index}", viewer_role=ViewerRole.INVESTIGATOR)
        assert (source.action_id in json.dumps(view.model_dump(mode="json"))) is (index <= 2)
    assert "私密撤回原因" in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    assert "私密撤回原因" not in client.get(f"/app/sessions/{SOURCE_ID}").text


def test_reason_is_escaped_in_history_and_stale_form(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    attack = '<script>alert("unsafe")</script><img src="https://invalid.example">'
    stale = _web_withdraw(client, source, reason=attack, expected_state_version="1")
    assert stale.status_code == 409 and attack not in stale.text and "&lt;script&gt;" in stale.text
    _withdraw(client, source, reason=attack)
    for role in ("keeper", "investigator/investigator-1"):
        html = client.get(f"/app/sessions/{SOURCE_ID}/{role}").text
        assert attack not in html and "&lt;script&gt;" in html


def test_role_join_and_origin_enforcement_reject_keeper_peers_and_strangers(client: TestClient) -> None:
    _start_source(client)
    source = _declare(client)
    app = client.app
    before = _state(client).model_dump(mode="json")
    with _network_client(app) as player, _network_client(app) as other:
        for role in ("keeper", "investigator-2", None):
            other.cookies.clear()
            if role:
                assert other.get(f"/app/sessions/{SOURCE_ID}/join").status_code == 200
                joined = other.post(f"/app/sessions/{SOURCE_ID}/join", data={"code": app.state.session_role_access.code_for(SOURCE_ID, role)}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
                assert joined.status_code == 303
            response = other.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/action/withdraw", data={
                "source_player_action_id": source.action_id, "expected_state_version": _state(client).state_version,
                "reason": REASON, "withdrawal_confirmed": "true",
            }, headers={"origin": LOCAL_ORIGIN})
            assert response.status_code == 403
            assert _state(client).model_dump(mode="json") == before
        assert player.get(f"/app/sessions/{SOURCE_ID}/join").status_code == 200
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", data={"code": app.state.session_role_access.code_for(SOURCE_ID, "investigator-1")}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        payload = {"source_player_action_id": source.action_id, "expected_state_version": _state(client).state_version,
                   "reason": REASON, "withdrawal_confirmed": "true", "actor_id": "investigator-2", "effects": "reveal_all"}
        url = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/action/withdraw"
        assert player.post(url, data=payload, headers={"origin": "https://invalid.example"}).status_code == 403
        assert _state(client).model_dump(mode="json") == before
        assert player.post(url, data=payload, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert _state(client).authoritative_actions[-1].actor_id == "investigator-1"


def test_restart_rollback_and_followup_preserve_correct_pending_intent(tmp_path) -> None:
    db = tmp_path / "withdrawal.sqlite"
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as client:
        _start_source(client)
        source = _declare(client)
        original_version = _state(client).state_version
        _withdraw(client, source)
    with TestClient(create_app(settings)) as client:
        assert not inspect_player_turn(_state(client)).source_actions
        assert withdrawn_player_action_ids(_state(client)) == {source.action_id}
        service = client.app.state.session_service
        service.rollback_session(SOURCE_ID, RollbackRequest(target_version=original_version))
        assert inspect_player_turn(_state(client)).source_action_ids == (source.action_id,)
        _withdraw(client, source)
        finished = _resolve(client, SOURCE_ID)
        child = _follow_up(client, finished)
        assert not inspect_player_turn(SessionState.model_validate(child)).source_actions
        assert service.snapshot_session(SOURCE_ID) == finished


@pytest.mark.parametrize("kind", ["combined", "opposed", "san"])
def test_special_keeper_check_requests_lock_intent_until_keeper_cancels(client: TestClient, kind: str) -> None:
    from coc_runner.domain.models import (
        KeeperCombinedSkillCheckPromptRequest, KeeperCombinedSkillCheckPromptCancelRequest,
        KeeperOpposedCheckPromptRequest, KeeperOpposedCheckPromptCancelRequest,
        KeeperSanCheckPromptRequest, KeeperSanCheckPromptCancelRequest,
    )
    _start_source(client)
    source = _declare(client)
    service = client.app.state.session_service
    common = {"operator_id": KEEPER_ID, "target_actor_id": source.actor_id,
              "expected_state_version": _state(client).state_version}
    if kind == "combined":
        prompt = service.request_investigator_combined_skill_check(SOURCE_ID, KeeperCombinedSkillCheckPromptRequest(
            **common, source_player_action_id=source.action_id, skill_names=["侦查", "心理学"], resolution_mode="all_succeed",
        ))
        prompt_id = prompt.combined_skill_prompt_action_id
        cancel = service.cancel_investigator_combined_skill_check
        cancel_request = KeeperCombinedSkillCheckPromptCancelRequest
    elif kind == "opposed":
        prompt = service.request_investigator_opposed_check_prompt(SOURCE_ID, KeeperOpposedCheckPromptRequest(
            **common, source_player_action_id=source.action_id, actor_check_kind="skill", actor_check_name="心理学",
            opponent_label="码头目击者", opponent_goal="保留未经确认的判断", opponent_target_value=40,
        ))
        prompt_id = prompt.opposed_check_prompt_action_id
        cancel = service.cancel_investigator_opposed_check_prompt
        cancel_request = KeeperOpposedCheckPromptCancelRequest
    else:
        prompt = service.request_investigator_san_check(SOURCE_ID, KeeperSanCheckPromptRequest(
            **common, source_label="Keeper 尚未裁定的不自然证据", success_loss="0", failure_loss="1",
        ))
        prompt_id = prompt.san_check_prompt_action_id
        cancel = service.cancel_investigator_san_check
        cancel_request = KeeperSanCheckPromptCancelRequest
    before = _state(client).model_dump(mode="json")
    with pytest.raises(ConflictError, match="已请求检定"):
        _withdraw(client, source)
    assert _state(client).model_dump(mode="json") == before
    cancel(SOURCE_ID, prompt_id, cancel_request(operator_id=KEEPER_ID, expected_state_version=_state(client).state_version))
    _withdraw(client, source)
    assert not inspect_player_turn(_state(client)).source_actions


@pytest.mark.parametrize("mutation", ["actor", "scope", "effects", "source_type", "source_id", "ordering"])
def test_forged_withdrawal_history_cannot_cancel_another_intent(client: TestClient, mutation: str) -> None:
    _start_source(client)
    source = _declare(client)
    _withdraw(client, source)
    state = _state(client)
    withdrawal = state.authoritative_actions[-1]
    if mutation == "actor":
        withdrawal.actor_id = "investigator-2"
    elif mutation == "scope":
        withdrawal.visibility_scope = "investigator_private"
        withdrawal.visible_to = [source.actor_id]
    elif mutation == "effects":
        withdrawal.structured_action["development_mark_added"] = True
    elif mutation == "source_type":
        withdrawal.source_type = "reviewed_draft"
    elif mutation == "source_id":
        withdrawal.structured_action["source_player_action_id"] = [source.action_id]
    else:
        state.authoritative_actions = [withdrawal, *state.authoritative_actions[:-1]]
    assert not withdrawn_player_action_ids(state)
    assert inspect_player_turn(state).source_action_ids == (source.action_id,)


def test_four_investigators_can_correct_intent_across_scenes_and_finish_case(client: TestClient) -> None:
    from tests.test_keeper_supervised_scenario_resolution import _confirm_fog_harbor_rescue, _play_round, FULL_CONCLUSION_ID
    _start_source(client, participant_count=4)
    beats = (
        ("scene.fog_harbor_dock", "码头", "我沿潮湿脚印检查码头石阶。"),
        ("scene.fog_harbor_inn", "旅店", "我去旅店询问阿岚并核对林守潮未寄出的短信。"),
        ("scene.fog_harbor_inn", "旅店", "我逐项核对第三夜账册缺页和复写纸压痕。"),
        ("scene.fog_harbor_tower_mechanism", "钟楼机械层", "我检查钟锤下的新铜销、钢索和退潮刻度。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "我沿钢索抵达潮洞，回应三短一长信号并寻找林守潮。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "我拆开受潮货签夹层，固定搬运日期、暗号与走私证据。"),
    )
    withdrawn = set()
    for scene_id, title, action in beats:
        if _state(client).current_scene.scene_id != scene_id:
            assert client.post(f"/app/sessions/{SOURCE_ID}/keeper/investigator-movement", data={
                "operator_id": KEEPER_ID, "expected_state_version": _state(client).state_version,
                **{f"move_actor__investigator-{i}": "true" for i in range(1, 5)},
                "target_scene_id": scene_id, "public_title": title, "public_summary": "全队共同选择继续调查。",
                "reason": "玩家确认路线。", "transition_confirmed": "true", "keeper_override_confirmed": "true",
            }).status_code == 200
            assert client.post(f"/app/sessions/{SOURCE_ID}/keeper/scene-focus", data={
                "operator_id": KEEPER_ID, "expected_state_version": _state(client).state_version,
                "actor_id": "investigator-1", "focus_confirmed": "true",
            }).status_code == 200
        for i in range(1, 5):
            source = _declare(client, f"investigator-{i}")
            assert _web_withdraw(client, source).status_code == 303
            withdrawn.add(source.action_id)
            if i != 1:
                _declare(client, f"investigator-{i}", action_text=f"我协助核对：{action}")
        _play_round(client, session_id=SOURCE_ID, keeper_id=KEEPER_ID, investigator_id="investigator-1", action_text=action)
        state = _state(client)
        assert not inspect_player_turn(state).source_actions
        assert withdrawn_player_action_ids(state) == withdrawn
        assert all(not withdrawn.intersection(r.final_structured_action.get("source_player_action_ids", [])) for r in state.reviewed_actions)
    _confirm_fog_harbor_rescue(client, session_id=SOURCE_ID, keeper_id=KEEPER_ID)
    before = _state(client)
    assert len(before.progress_state.completed_beats) == 6
    assert client.post(f"/sessions/{SOURCE_ID}/keeper/scenario-resolution", json={
        "operator_id": KEEPER_ID, "expected_state_version": before.state_version, "conclusion_id": FULL_CONCLUSION_ID,
        "public_epilogue": "四名调查员完成案件；改口记录没有被当作世界结果。",
        "resolution_confirmed": True, "override_confirmed": False,
    }).status_code == 201
    with pytest.raises(ConflictError):
        _withdraw(client, source)
    completed = _state(client).model_dump(mode="json")
    child = _follow_up(client, completed)
    assert not inspect_player_turn(SessionState.model_validate(child)).source_actions
    assert _state(client).model_dump(mode="json") == completed


def test_generic_session_withdrawal_expires_old_turn_token_and_requires_new_intent(client: TestClient) -> None:
    from coc_runner.application.player_turn_resolution import build_player_turn_token
    from tests.test_keeper_supervised_player_turn import _start_session, _session, _submit_action
    sid = _start_session(client, participant_count=4)
    service = client.app.state.session_service
    initial = _session(client, sid)
    token = build_player_turn_token(initial)
    assert _submit_action(client, sid, "investigator-1", expected_state_version=initial.state_version,
                          turn_token=token, action_text="我误填了调查方向。").status_code == 200
    source = inspect_player_turn(_session(client, sid)).source_actions[0]
    service.withdraw_player_declaration(sid, PlayerDeclarationWithdrawalRequest(
        actor_id=source.actor_id, source_player_action_id=source.action_id, reason=REASON,
        withdrawal_confirmed=True, expected_state_version=_session(client, sid).state_version,
    ))
    before = _session(client, sid).model_dump(mode="json")
    assert _submit_action(client, sid, "investigator-2", expected_state_version=initial.state_version,
                          turn_token=token, action_text="旧页面不能复用已经改变的回合。").status_code == 409
    assert _session(client, sid).model_dump(mode="json") == before
    refreshed = _session(client, sid)
    assert _submit_action(client, sid, "investigator-1", expected_state_version=refreshed.state_version,
                          turn_token=build_player_turn_token(refreshed), action_text="我改为先询问目击者。").status_code == 200
    batch = inspect_player_turn(_session(client, sid))
    assert batch.source_action_ids != (source.action_id,)
    assert batch.source_actions[0].text == "我改为先询问目击者。"


@pytest.mark.parametrize("consequence", ["mark", "applied_effect", "beat"])
def test_domain_rejects_declared_or_applied_consequences(client: TestClient, consequence: str) -> None:
    from coc_runner.domain.player_declaration import declaration_has_consequences, declaration_withdrawal_block_reason
    _start_source(client)
    source = _declare(client).model_copy(deep=True)
    if consequence == "mark":
        source.structured_action["development_mark_added"] = True
    elif consequence == "applied_effect":
        source.applied_effects.append({"existing_effect": "cannot_discard"})
    else:
        source.applied_beat_transitions.append({"existing_transition": "cannot_discard"})
    assert declaration_has_consequences(source)
    assert "状态变化" in declaration_withdrawal_block_reason(
        _state(client), source, pending_action_ids=(source.action_id,),
        has_rule_evidence=False, under_review=False, check_requested=False,
        current_time=source.created_at,
    )


@pytest.mark.parametrize("competing_change", ["roll", "withdraw"])
def test_stale_form_preserves_reason_readonly_when_withdrawal_is_no_longer_available(
    client: TestClient, competing_change: str,
) -> None:
    _start_source(client)
    source = _declare(client)
    stale_version = _state(client).state_version
    if competing_change == "roll":
        client.app.state.session_service.perform_investigator_skill_check(SOURCE_ID, InvestigatorSkillCheckRequest(
            actor_id=source.actor_id, source_player_action_id=source.action_id,
            skill_name="侦查", expected_state_version=stale_version,
        ))
    else:
        _withdraw(client, source)
    before = _state(client).model_dump(mode="json")
    reason = "未提交原因：<script>不能执行</script>"
    response = _web_withdraw(client, source, expected_state_version=str(stale_version), reason=reason)
    assert response.status_code == 409
    assert "撤回未完成" in response.text and "未提交原因：&lt;script&gt;不能执行&lt;/script&gt;" in response.text
    assert 'aria-label="未提交的撤回原因" rows="2" readonly' in response.text
    assert 'name="withdrawal_confirmed"' not in response.text
    assert _state(client).model_dump(mode="json") == before
