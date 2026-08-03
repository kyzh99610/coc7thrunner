from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import (
    build_fog_harbor_demo_round_token,
    build_fog_harbor_demo_turn_draft,
)
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.push_check_workflow import (
    pending_push_check_authorizations,
    pending_push_check_requests,
    pushable_rule_check_receipts,
)
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
    INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE,
    KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE,
    KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE,
    InvestigatorSkillCheckRequest,
    PlayerActionRequest,
    SessionState,
    ViewerRole,
)


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _session(client: TestClient, session_id: str) -> SessionState:
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    return session


def _create_active_session(
    client: TestClient,
    *,
    party_size: int = 2,
) -> tuple[str, str, list[str]]:
    payload = {
        "keeper_name": "孤注一掷 Keeper",
        "playtest_group": "supervised-pushed-check",
        "scenario_template": "fog_harbor_bells",
    }
    payload.update(
        {
            f"investigator_{index}_name": f"调查员{index}"
            for index in range(1, party_size + 1)
        }
    )
    created = client.post("/app/setup", data=payload, follow_redirects=False)
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    initial = _snapshot(client, session_id)
    keeper_id = str(initial["keeper_id"])
    actor_ids = [
        str(participant["actor_id"])
        for participant in initial["participants"]
    ]
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": keeper_id,
            "target_status": "active",
            "expected_state_version": initial["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_result=lifecycle-updated" in started.headers["location"]
    return session_id, keeper_id, actor_ids


def _use_rolls(
    client: TestClient,
    totals: Iterable[int],
) -> list[tuple[int, int, int, bool]]:
    remaining = list(totals)
    calls: list[tuple[int, int, int, bool]] = []

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        if not remaining:
            raise AssertionError("unexpected extra d100 roll")
        total = remaining.pop(0)
        calls.append((target, bonus_dice, penalty_dice, seed is not None))
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = (
        LocalDiceExecutionBackend(roller=roller)
    )
    return calls


def _skill_name(session: SessionState, actor_id: str) -> str:
    participant = next(
        participant
        for participant in session.participants
        if participant.actor_id == actor_id
    )
    return next(iter(participant.character.skills))


def _record_failed_skill_check(
    client: TestClient,
    session_id: str,
    actor_id: str,
    *,
    source_player_action_id: str | None = None,
    bonus_dice: int = 0,
) -> dict[str, Any]:
    service = client.app.state.session_service
    session = _session(client, session_id)
    response = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id=actor_id,
            skill_name=_skill_name(session, actor_id),
            bonus_dice=bonus_dice,
            expected_state_version=session.state_version,
            source_player_action_id=source_player_action_id,
        ),
    )
    assert response.success is False
    return response.authoritative_action.model_dump(mode="json")


def _request_push(
    client: TestClient,
    session_id: str,
    actor_id: str,
    receipt: dict[str, Any],
    *,
    justification: str = "我改从外墙翻越，贴近检查被雨水遮住的刻痕。",
) -> dict[str, Any]:
    before = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/push-check-requests",
        data={
            "rule_check_receipt_action_id": receipt["action_id"],
            "justification": justification,
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_result=push-check-requested" in response.headers["location"]
    return next(
        action
        for action in reversed(_snapshot(client, session_id)["authoritative_actions"])
        if action["structured_action"].get("type")
        == INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE
        and action["structured_action"].get("rule_check_receipt_action_id")
        == receipt["action_id"]
    )


def _decide_push(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    push_request: dict[str, Any],
    *,
    decision: str = "approve",
    consequence: str = "惊动巡夜守卫，并永久失去从外墙潜入的路径。",
) -> Any:
    before = _snapshot(client, session_id)
    return client.post(
        f"/app/sessions/{session_id}/keeper/push-check-requests/{push_request['action_id']}/decision",
        data={
            "operator_id": keeper_id,
            "decision": decision,
            "failure_consequence": consequence,
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )


def _authorization(
    client: TestClient,
    session_id: str,
    push_request: dict[str, Any],
) -> dict[str, Any]:
    return next(
        action
        for action in reversed(_snapshot(client, session_id)["authoritative_actions"])
        if action["structured_action"].get("type")
        == KEEPER_PUSH_CHECK_AUTHORIZATION_ACTION_TYPE
        and action["structured_action"].get("push_request_action_id")
        == push_request["action_id"]
    )


def _execute_push(
    client: TestClient,
    session_id: str,
    actor_id: str,
    authorization: dict[str, Any],
) -> Any:
    current = _snapshot(client, session_id)
    return client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/push-check-authorizations/{authorization['action_id']}/execute",
        data={"expected_state_version": current["state_version"]},
        follow_redirects=False,
    )


def _cancel_push(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    authorization: dict[str, Any],
) -> Any:
    current = _snapshot(client, session_id)
    return client.post(
        f"/app/sessions/{session_id}/keeper/push-check-authorizations/{authorization['action_id']}/cancel",
        data={
            "operator_id": keeper_id,
            "expected_state_version": current["state_version"],
        },
        follow_redirects=False,
    )


def test_main_ui_replaces_arbitrary_pushed_checkbox_with_failed_receipt_flow(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(client)
    actor_id = actor_ids[0]
    initial_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert 'name="pushed"' not in initial_html
    assert "只有失败的技能或属性检定可请求一次" in initial_html
    assert "Keeper 批准并锁定再次失败的后果后才会重掷" in initial_html
    assert "当前没有可请求或待执行的孤注一掷" in initial_html

    _use_rolls(client, [99])
    receipt = _record_failed_skill_check(client, session_id, actor_id)
    failed_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert "请求孤注一掷" in failed_html
    assert receipt["structured_action"]["check_label"] in failed_html
    assert f'value="{receipt["action_id"]}"' in failed_html


def test_approved_push_is_private_locked_and_executes_once(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    actor_id, peer_id = actor_ids
    calls = _use_rolls(client, [99, 20])
    receipt = _record_failed_skill_check(
        client,
        session_id,
        actor_id,
        bonus_dice=1,
    )
    push_request = _request_push(client, session_id, actor_id, receipt)
    request_action = next(
        action
        for action in _session(client, session_id).authoritative_actions
        if action.action_id == push_request["action_id"]
    )
    assert request_action.visibility_scope.value == "investigator_private"
    assert request_action.visible_to == [actor_id]
    assert request_action.effects.model_dump(mode="json")["character_stat_effects"] == []
    assert len(pending_push_check_requests(_session(client, session_id).authoritative_actions)) == 1

    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/{peer_id}"
    ).text
    assert push_request["structured_action"]["justification"] not in peer_html
    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert push_request["structured_action"]["justification"] in keeper_html
    assert "批准并锁定后果" in keeper_html

    approved = _decide_push(client, session_id, keeper_id, push_request)
    assert "demo_result=push-check-authorized" in approved.headers["location"]
    authorization = _authorization(client, session_id, push_request)
    auth_payload = authorization["structured_action"]
    assert auth_payload["target_value"] == receipt["structured_action"]["target_value"]
    assert auth_payload["bonus_dice"] == 1
    assert auth_payload["player_parameters_locked"] is True
    assert len(pending_push_check_authorizations(_session(client, session_id).authoritative_actions)) == 1

    target_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert auth_payload["failure_consequence"] in target_html
    assert "执行一次孤注一掷" in target_html
    assert auth_payload["failure_consequence"] not in client.get(
        f"/app/sessions/{session_id}/investigator/{peer_id}"
    ).text

    executed = _execute_push(client, session_id, actor_id, authorization)
    assert "demo_result=push-check-resolved" in executed.headers["location"]
    after = _snapshot(client, session_id)
    pushed_receipt = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
    )
    payload = pushed_receipt["structured_action"]
    assert payload["pushed"] is True
    assert payload["success"] is True
    assert payload["rule_check_receipt_action_id"] == receipt["action_id"]
    assert payload["push_request_action_id"] == push_request["action_id"]
    assert payload["push_authorization_action_id"] == authorization["action_id"]
    assert payload["push_failure_consequence"] == auth_payload["failure_consequence"]
    assert calls == [
        (receipt["structured_action"]["target_value"], 1, 0, False),
        (receipt["structured_action"]["target_value"], 1, 0, False),
    ]
    assert not any(
        item["category"] == "pushed_check_consequence"
        for item in after["progress_state"]["queued_kp_prompts"]
    )

    version_after = after["state_version"]
    duplicate = _execute_push(client, session_id, actor_id, authorization)
    assert "demo_error=push-check-already-consumed" in duplicate.headers["location"]
    assert _snapshot(client, session_id)["state_version"] == version_after
    assert len(calls) == 2
    client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
    assert len(calls) == 2


def test_failed_push_queues_keeper_consequence_without_automatic_effect(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    _use_rolls(client, [99, 98])
    receipt = _record_failed_skill_check(client, session_id, actor_id)
    push_request = _request_push(client, session_id, actor_id, receipt)
    consequence = "书架倒塌封死退路，并让值班员立刻赶到现场。"
    approved = _decide_push(
        client,
        session_id,
        keeper_id,
        push_request,
        consequence=consequence,
    )
    assert "demo_result=push-check-authorized" in approved.headers["location"]
    authorization = _authorization(client, session_id, push_request)
    executed = _execute_push(client, session_id, actor_id, authorization)
    assert "demo_result=push-check-resolved" in executed.headers["location"]

    after = _snapshot(client, session_id)
    pushed_receipt = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == DETERMINISTIC_PUSHED_RULE_CHECK_RECEIPT_ACTION_TYPE
    )
    assert pushed_receipt["structured_action"]["success"] is False
    assert pushed_receipt["effects"]["character_stat_effects"] == []
    assert pushed_receipt["effects"]["status_effects"] == []
    prompts = [
        item
        for item in after["progress_state"]["queued_kp_prompts"]
        if item["category"] == "pushed_check_consequence"
    ]
    assert len(prompts) == 1
    assert prompts[0]["notes"] == [consequence]
    assert prompts[0]["priority"] == "high"
    assert after["character_states"][actor_id]["temporary_conditions"] == []
    assert consequence in client.get(f"/app/sessions/{session_id}/keeper").text


def test_keeper_rejection_closes_request_without_roll_or_second_request(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    calls = _use_rolls(client, [99])
    receipt = _record_failed_skill_check(client, session_id, actor_id)
    push_request = _request_push(client, session_id, actor_id, receipt)
    rejected = _decide_push(
        client,
        session_id,
        keeper_id,
        push_request,
        decision="reject",
        consequence="",
    )
    assert "demo_result=push-check-rejected" in rejected.headers["location"]
    after = _snapshot(client, session_id)
    rejection = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == KEEPER_PUSH_CHECK_REJECTION_ACTION_TYPE
    )
    assert rejection["effects"]["character_stat_effects"] == []
    assert pending_push_check_requests(_session(client, session_id).authoritative_actions) == ()
    assert pending_push_check_authorizations(_session(client, session_id).authoritative_actions) == ()
    assert calls == [(receipt["structured_action"]["target_value"], 0, 0, False)]

    duplicate = _request_push_response(client, session_id, actor_id, receipt)
    assert "demo_error=push-check-already-requested" in duplicate.headers["location"]
    assert len(calls) == 1


def test_keeper_can_withdraw_approved_push_before_investigator_rolls(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    actor_id = actor_ids[0]
    calls = _use_rolls(client, [99])
    receipt = _record_failed_skill_check(client, session_id, actor_id)
    round_token = build_fog_harbor_demo_round_token(
        _session(client, session_id)
    )
    push_request = _request_push(client, session_id, actor_id, receipt)
    _decide_push(client, session_id, keeper_id, push_request)
    authorization = _authorization(client, session_id, push_request)

    cancelled = _cancel_push(
        client,
        session_id,
        keeper_id,
        authorization,
    )
    assert "demo_result=push-check-cancelled" in cancelled.headers["location"]
    current = _session(client, session_id)
    assert pending_push_check_authorizations(current.authoritative_actions) == ()
    assert build_fog_harbor_demo_round_token(current) == round_token
    cancellation = next(
        action
        for action in current.authoritative_actions
        if action.structured_action.get("type")
        == KEEPER_PUSH_CHECK_AUTHORIZATION_CANCEL_ACTION_TYPE
    )
    assert cancellation.structured_action["reroll_performed"] is False
    assert cancellation.structured_action["failure_consequence_applied"] is False
    assert cancellation.effects.model_dump(exclude_none=True) == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }

    duplicate = _execute_push(client, session_id, actor_id, authorization)
    assert "demo_error=push-check-already-consumed" in duplicate.headers["location"]
    assert len(calls) == 1


def _request_push_response(
    client: TestClient,
    session_id: str,
    actor_id: str,
    receipt: dict[str, Any],
) -> Any:
    before = _snapshot(client, session_id)
    return client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/push-check-requests",
        data={
            "rule_check_receipt_action_id": receipt["action_id"],
            "justification": "我尝试另一种更冒险的方法。",
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )


def test_wrong_actor_success_receipt_and_missing_keeper_stakes_fail_closed(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    target_actor, peer_actor = actor_ids
    calls = _use_rolls(client, [99])
    failed_receipt = _record_failed_skill_check(client, session_id, target_actor)

    wrong_actor = _request_push_response(
        client,
        session_id,
        peer_actor,
        failed_receipt,
    )
    assert "demo_error=push-check-wrong-actor" in wrong_actor.headers["location"]
    assert len(calls) == 1

    push_request = _request_push(client, session_id, target_actor, failed_receipt)
    missing_stakes = _decide_push(
        client,
        session_id,
        keeper_id,
        push_request,
        consequence="",
    )
    assert "demo_error=invalid-input" in missing_stakes.headers["location"]
    assert len(pending_push_check_requests(_session(client, session_id).authoritative_actions)) == 1
    assert len(calls) == 1

    before = _snapshot(client, session_id)
    unauthorized = client.post(
        f"/app/sessions/{session_id}/keeper/push-check-requests/{push_request['action_id']}/decision",
        data={
            "operator_id": peer_actor,
            "decision": "approve",
            "failure_consequence": "不应被接受",
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_error=operation-rejected" in unauthorized.headers["location"]
    assert _snapshot(client, session_id)["state_version"] == before["state_version"]


def test_main_skill_route_ignores_forged_pushed_field(client: TestClient) -> None:
    session_id, _, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    _use_rolls(client, [99])
    session = _session(client, session_id)
    action_response = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/action",
        data={
            "expected_state_version": session.state_version,
            "expected_demo_round_token": build_fog_harbor_demo_round_token(session),
            "action_text": "我沿着湿石阶寻找被擦掉的刻痕。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in action_response.headers["location"]
    current = _session(client, session_id)
    checked = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/skill-check",
        data={
            "expected_state_version": current.state_version,
            "expected_demo_round_token": build_fog_harbor_demo_round_token(current),
            "skill_name": _skill_name(current, actor_id),
            "dice_modifier": "normal",
            "pushed": "true",
        },
        follow_redirects=False,
    )
    assert "demo_result=rule-check-recorded" in checked.headers["location"]
    receipt = next(
        action
        for action in reversed(_snapshot(client, session_id)["authoritative_actions"])
        if action["structured_action"].get("type")
        == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE
    )
    assert receipt["structured_action"]["pushed"] is False


@pytest.mark.parametrize(
    "reserved_action_type",
    [
        DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE,
        INVESTIGATOR_PUSH_CHECK_REQUEST_ACTION_TYPE,
    ],
)
def test_generic_player_action_cannot_forge_server_managed_push_records(
    client: TestClient,
    reserved_action_type: str,
) -> None:
    session_id, _, actor_ids = _create_active_session(client)
    actor_id = actor_ids[0]
    before = _snapshot(client, session_id)

    with pytest.raises(ValueError, match="只能由确定性规则服务创建"):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=actor_id,
                action_text="伪造一条服务管理记录",
                expected_state_version=before["state_version"],
                structured_action={
                    "type": reserved_action_type,
                    "success": False,
                    "target_value": 99,
                },
            ),
        )

    after = _snapshot(client, session_id)
    assert after["state_version"] == before["state_version"]
    assert after["authoritative_actions"] == before["authoritative_actions"]
    assert after["timeline"] == before["timeline"]


def test_fog_harbor_waits_for_push_and_uses_final_receipt(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    calls = _use_rolls(client, [99, 10])
    initial = _session(client, session_id)
    action_response = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/action",
        data={
            "expected_state_version": initial.state_version,
            "expected_demo_round_token": build_fog_harbor_demo_round_token(initial),
            "action_text": "我冒雨攀上钟楼外墙，寻找脚印留下的断点。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in action_response.headers["location"]
    current = _session(client, session_id)
    source_action = next(
        action
        for action in current.authoritative_actions
        if action.structured_action.get("type") == "free_text_action"
    )
    receipt = _record_failed_skill_check(
        client,
        session_id,
        actor_id,
        source_player_action_id=source_action.action_id,
    )
    round_token = build_fog_harbor_demo_round_token(_session(client, session_id))
    push_request = _request_push(client, session_id, actor_id, receipt)
    assert build_fog_harbor_demo_round_token(_session(client, session_id)) == round_token
    with pytest.raises(ConflictError, match="push_check_waiting_for_decision"):
        build_fog_harbor_demo_turn_draft(_session(client, session_id))

    approved = _decide_push(client, session_id, keeper_id, push_request)
    assert "demo_result=push-check-authorized" in approved.headers["location"]
    assert build_fog_harbor_demo_round_token(_session(client, session_id)) == round_token
    with pytest.raises(ConflictError, match="push_check_waiting_for_decision"):
        build_fog_harbor_demo_turn_draft(_session(client, session_id))

    authorization = _authorization(client, session_id, push_request)
    executed = _execute_push(client, session_id, actor_id, authorization)
    assert "demo_result=push-check-resolved" in executed.headers["location"]
    assert build_fog_harbor_demo_round_token(_session(client, session_id)) == round_token
    plan = build_fog_harbor_demo_turn_draft(_session(client, session_id))
    summaries = plan.request.structured_action["rule_check_receipts"]
    assert len(summaries) == 1
    assert summaries[0]["pushed"] is True
    assert summaries[0]["success"] is True
    assert summaries[0]["roll_total"] == 10
    assert plan.request.structured_action["failed_rule_check_count"] == 0
    assert len(calls) == 2


def test_public_and_peer_views_do_not_leak_private_push_workflow(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(client)
    target_actor, peer_actor = actor_ids
    _use_rolls(client, [99])
    receipt = _record_failed_skill_check(client, session_id, target_actor)
    secret_justification = "仅目标与 Keeper 可见的危险攀爬方案"
    _request_push(
        client,
        session_id,
        target_actor,
        receipt,
        justification=secret_justification,
    )
    service = client.app.state.session_service
    peer_view = service.get_session_view(
        session_id,
        viewer_id=peer_actor,
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert secret_justification not in peer_view.model_dump_json()
    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/{peer_actor}"
    ).text
    assert secret_justification not in peer_html
    public_html = client.get(f"/app/sessions/{session_id}").text
    assert secret_justification not in public_html
    forbidden = (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    )
    for html in (peer_html, public_html):
        assert not any(marker in html for marker in forbidden)


def test_pushable_helper_supports_one_to_four_independent_investigators(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(client, party_size=4)
    _use_rolls(client, [99, 99, 99, 99])
    receipts = [
        _record_failed_skill_check(client, session_id, actor_id)
        for actor_id in actor_ids
    ]
    pushable = pushable_rule_check_receipts(
        _session(client, session_id).authoritative_actions
    )
    assert {receipt.action_id for receipt in pushable} == {
        receipt["action_id"] for receipt in receipts
    }
