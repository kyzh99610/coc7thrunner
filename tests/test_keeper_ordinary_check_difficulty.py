from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.session_service import SessionService
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.domain.check_difficulty import difficulty_target, meets_difficulty
from coc_runner.domain.dice import evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest, InvestigatorLuckSpendRequest,
    KeeperCheckPromptRequest, KeeperCheckPromptCancelRequest,
    AuthoritativeAction, InvestigatorSkillCheckResponse, InvestigatorPushCheckRequest,
    KeeperPushCheckDecisionRequest, InvestigatorPushedCheckExecutionRequest,
    InvestigatorCombinedSkillCheckRequest,
)
from tests.helpers import pushable_rule_check_receipts
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend, _snapshot, _start_session
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action
from tests.test_session_import import KEEPER_ID


def _setup(client: TestClient, total: int = 45, difficulty: str = "hard") -> tuple[str, str, SessionService, RecordingDiceBackend, AuthoritativeAction]:
    session_id = _start_session(client)
    source = _declare_action(client, session_id)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(total)
    service.dice_execution_backend = backend
    prompt = service.request_investigator_check(session_id, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, target_actor_id="investigator-1", source_player_action_id=source,
        check_kind="skill", check_name="侦查", difficulty=difficulty,
        expected_state_version=_snapshot(client, session_id)["state_version"],
    ))
    return session_id, source, service, backend, prompt


def _roll(client: TestClient, session_id: str, source: str, service: SessionService,
          prompt: AuthoritativeAction, **overrides: Any) -> InvestigatorSkillCheckResponse:
    payload = dict(actor_id="investigator-1", skill_name="侦查", source_player_action_id=source,
                   check_prompt_action_id=prompt.action_id,
                   expected_state_version=_snapshot(client, session_id)["state_version"])
    payload.update(overrides)
    return service.perform_investigator_skill_check(session_id, InvestigatorSkillCheckRequest(**payload))


@pytest.mark.parametrize("score,total,difficulty,threshold,success,outcome", [
    (60, 45, "hard", 30, False, "success"), (60, 30, "hard", 30, True, "hard_success"),
    (60, 13, "extreme", 12, False, "hard_success"), (60, 12, "extreme", 12, True, "extreme_success"),
    (60, 96, "hard", 30, False, "failure"), (40, 96, "hard", 20, False, "fumble"),
    (60, 100, "regular", 60, False, "fumble"), (1, 1, "extreme", 1, True, "critical_success"),
])
def test_difficulty_does_not_regrade_roll(score: int, total: int, difficulty: str, threshold: int, success: bool, outcome: str) -> None:
    assert difficulty_target(score, difficulty) == threshold
    roll_outcome = evaluate_d100_roll(total, score)
    assert roll_outcome.value == outcome
    assert meets_difficulty(roll_outcome, difficulty) is success


def test_hard_task_failure_keeps_roll_and_allows_luck_to_required_threshold(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    before = _snapshot(client, sid)
    result = _roll(client, sid, source, service, prompt)
    receipt = result.authoritative_action
    assert result.roll.target == 60 and result.roll.total == 45
    assert result.roll.outcome.value == "success"
    assert not result.success and not result.development_mark_added
    assert receipt.structured_action["required_target"] == 30
    assert receipt.structured_action["fail_forward_required"] is True
    assert "侦查检定" in receipt.text
    state = service.repository.get(sid)
    assert not pending_check_prompts(state)
    assert pushable_rule_check_receipts(state.authoritative_actions) == (receipt,)
    assert luck_spend_opportunities(state.authoritative_actions)[0].luck_cost == 15
    luck = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
        actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
        expected_state_version=state.state_version,
    ))
    payload = luck.authoritative_action.structured_action
    assert payload["effective_roll_total"] == 30
    assert payload["effective_outcome"] == "hard_success"
    assert payload["difficulty"] == "hard" and payload["target_value"] == 60
    assert payload["luck_spent"] == 15 and payload["success"] is True
    assert "困难成功" in luck.authoritative_action.text
    assert len(backend.requests) == 1
    assert _snapshot(client, sid)["scenario"] == before["scenario"]


@pytest.mark.parametrize("override", [{"check_prompt_action_id": None}, {"skill_name": "心理学"},
    {"bonus_dice": 1}, {"actor_id": "investigator-2"}, {"pushed": True}, {"source_player_action_id": None}])
def test_locked_request_cannot_be_bypassed(client: TestClient, override: dict[str, Any]) -> None:
    sid, source, service, backend, prompt = _setup(client)
    before = _snapshot(client, sid)
    with pytest.raises((ValueError, ConflictError, PermissionError)):
        _roll(client, sid, source, service, prompt, **override)
    assert not backend.requests
    assert _snapshot(client, sid) == before


def test_request_web_execute_once_and_cancel_privacy(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    own = f"/app/sessions/{sid}/investigator/investigator-1"
    page = client.get(own)
    assert prompt.action_id not in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text
    state = _snapshot(client, sid)
    response = client.post(own + "/requested-check", data={
        "check_prompt_action_id": prompt.action_id, "expected_state_version": state["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    assert len(backend.requests) == 1
    with pytest.raises((ValueError, ConflictError)):
        _roll(client, sid, source, service, prompt)
    assert len(backend.requests) == 1


def test_keeper_cancel_does_not_resolve_declaration(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client, sid)["state_version"]))
    assert not pending_check_prompts(service.repository.get(sid))
    assert source in client.get(f"/app/sessions/{sid}/keeper").text
    with pytest.raises((ValueError, ConflictError)):
        _roll(client, sid, source, service, prompt)
    assert not backend.requests


@pytest.mark.parametrize("total,success", [(31, False), (30, True)])
def test_pushed_check_inherits_difficulty_without_reroll_or_luck(client: TestClient, total: int, success: bool) -> None:
    sid, source, service, _, prompt = _setup(client)
    backend = RecordingDiceBackend(45, total)
    service.dice_execution_backend = backend
    first = _roll(client, sid, source, service, prompt)
    requested = service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
        actor_id="investigator-1", rule_check_receipt_action_id=first.authoritative_action.action_id,
        justification="我用斜光逐页检查墨痕，花更多时间确认。",
        expected_state_version=_snapshot(client, sid)["state_version"]))
    authorized = service.decide_investigator_pushed_check(sid, KeeperPushCheckDecisionRequest(
        operator_id=KEEPER_ID, decision="approve", failure_consequence="巡夜员注意到翻阅，必须解释来意。",
        expected_state_version=_snapshot(client, sid)["state_version"]),
        push_request_action_id=requested.push_request_action_id)
    result = service.perform_investigator_pushed_check(sid, InvestigatorPushedCheckExecutionRequest(
        actor_id="investigator-1", push_authorization_action_id=authorized.authoritative_action.action_id,
        expected_state_version=_snapshot(client, sid)["state_version"]))
    payload = result.authoritative_action.structured_action
    assert payload["difficulty"] == "hard" and payload["required_target"] == 30
    assert payload["success"] is success
    assert [r.target_value for r in backend.requests] == [60, 60]
    assert backend.requests[-1].pushed is True
    state = service.repository.get(sid)
    assert not luck_spend_opportunities(state.authoritative_actions)
    assert not pushable_rule_check_receipts(state.authoritative_actions)


def test_attribute_prompt_web_creation_and_execution(client: TestClient) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(25)
    service.dice_execution_backend = backend
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        "operator_id": KEEPER_ID, "target_actor_id": "investigator-1",
        "source_player_action_id": source, "check_selection": "attribute:strength",
        "difficulty": "hard", "dice_modifier": "bonus_1",
        "expected_state_version": _snapshot(client, sid)["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    prompt = pending_check_prompts(service.repository.get(sid))[0]
    with pytest.raises((ValueError, ConflictError)):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id="investigator-1", skill_name="侦查", source_player_action_id=source,
            check_prompt_action_id=prompt.action_id, expected_state_version=_snapshot(client, sid)["state_version"]))
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/requested-check", data={
        "check_prompt_action_id": prompt.action_id, "expected_state_version": _snapshot(client, sid)["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    assert len(backend.requests) == 1
    assert backend.requests[0].bonus_dice == 1 and backend.requests[0].label == "力量"
    receipt = _snapshot(client, sid)["authoritative_actions"][-1]["structured_action"]
    assert receipt["required_target"] == receipt["target_value"] // 2


def test_competing_direct_combined_check_is_blocked(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    before = _snapshot(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        service.perform_investigator_combined_skill_check(sid, InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1", skill_names=["侦查", "心理学"], resolution_mode="all_succeed",
            keeper_instruction_confirmed=True, source_player_action_id=source,
            expected_state_version=before["state_version"]))
    assert not backend.requests and _snapshot(client, sid) == before


def test_a_foreign_seat_cannot_roll_and_an_older_page_still_can_exactly_once(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    before = _snapshot(client, sid)
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/requested-check", data={
        "check_prompt_action_id": prompt.action_id, "expected_state_version": before["state_version"],
    }, follow_redirects=False)
    assert response.status_code in {400, 403, 409}
    with pytest.raises(PermissionError):
        service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
            operator_id="investigator-1", expected_state_version=before["state_version"]))
    assert not backend.requests and _snapshot(client, sid) == before
    # The request locks its own terms, so a page opened before a teammate acted can still roll it.
    own = f"/app/sessions/{sid}/investigator/investigator-1/requested-check"
    data = {"check_prompt_action_id": prompt.action_id, "expected_state_version": before["state_version"] - 1}
    assert client.post(own, data=data, follow_redirects=False).status_code == 303
    after = _snapshot(client, sid)
    assert client.post(own, data=data, follow_redirects=False).status_code == 409
    assert len(backend.requests) == 1 and _snapshot(client, sid) == after


@pytest.mark.parametrize("total,difficulty,cost", [(95, "hard", 65), (13, "extreme", 1)])
def test_luck_opportunity_uses_task_threshold_not_roll_grade(client: TestClient, total: int, difficulty: str, cost: int) -> None:
    sid, source, service, _, prompt = _setup(client, total, difficulty)
    result = _roll(client, sid, source, service, prompt)
    assert not result.success
    opportunities = luck_spend_opportunities(service.repository.get(sid).authoritative_actions)
    assert opportunities[0].luck_cost == cost


@pytest.mark.parametrize("total,difficulty", [(100, "regular"), (96, "hard"), (97, "extreme")])
def test_fumble_never_becomes_luck_opportunity(client: TestClient, total: int, difficulty: str) -> None:
    sid, source, service, _, prompt = _setup(client, total, difficulty)
    result = _roll(client, sid, source, service, prompt)
    assert result.roll.outcome.value == "fumble"
    assert not luck_spend_opportunities(service.repository.get(sid).authoritative_actions)


@pytest.mark.parametrize("total,difficulty,cost,threshold", [(45, "hard", 15, 30), (13, "extreme", 1, 12)])
def test_task_failure_luck_web_entry_executes_once(
    client: TestClient, total: int, difficulty: str, cost: int, threshold: int,
) -> None:
    sid, source, service, backend, prompt = _setup(client, total, difficulty)
    result = _roll(client, sid, source, service, prompt)
    own = f"/app/sessions/{sid}/investigator/investigator-1"
    page = client.get(own).text
    before = _snapshot(client, sid)
    data = {
        "rule_check_receipt_action_id": result.authoritative_action.action_id,
        "expected_state_version": before["state_version"],
    }
    response = client.post(own + "/luck-spends", data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = _snapshot(client, sid)
    receipt = after["authoritative_actions"][-1]["structured_action"]
    assert receipt["luck_spent"] == cost and receipt["effective_roll_total"] == threshold
    assert f"确认消耗 {cost} 点幸运" not in client.get(own).text
    client.post(own + "/luck-spends", data=data, follow_redirects=False)
    assert _snapshot(client, sid) == after
    assert len(backend.requests) == 1
