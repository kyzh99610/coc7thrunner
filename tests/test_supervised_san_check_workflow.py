from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import (
    DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE,
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE,
    SessionState,
    ViewerRole,
)
from tests.helpers import opened_session


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _session(client: TestClient, session_id: str) -> SessionState:
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    return session


def _create_active_session(
    client: TestClient,
    party_size: int = 2,
    *,
    scenario_template: str = "fog_harbor_bells",
) -> tuple[str, str, list[str]]:
    payload = {
        "keeper_name": "理智检定主持人",
        "playtest_group": "supervised-san-check",
        "scenario_template": scenario_template,
    }
    payload.update(
        {
            f"investigator_{index}_name": f"调查员{index}"
            for index in range(1, party_size + 1)
        }
    )
    created = client.post("/app/setup", data=payload, follow_redirects=False)
    assert created.status_code == 303
    session_id = opened_session(created)
    initial = _snapshot(client, session_id)
    keeper_id = str(initial["keeper_id"])
    actor_ids = [
        str(participant["actor_id"]) for participant in initial["participants"]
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
    if scenario_template == "fog_harbor_bells":
        assert started.status_code == 303
        assert "done=keeper-lifecycle-updated" in started.headers["location"]
    else:
        assert started.status_code == 303
        assert "done=keeper-lifecycle-updated" in started.headers["location"]
        assert "receipt_event_id=" in started.headers["location"]
    return session_id, keeper_id, actor_ids


def _request_san_check(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    actor_id: str,
    *,
    source_label: str = "雾中失踪者的声音",
    success_loss: str = "0",
    failure_loss: str = "1d6",
) -> dict[str, Any]:
    before = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts",
        data={
            "operator_id": keeper_id,
            f"san_target__{actor_id}": "true",
            "source_label": source_label,
            "success_loss": success_loss,
            "failure_loss": failure_loss,
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "done=san-check-requested" in response.headers["location"]
    return next(
        action
        for action in reversed(
            _snapshot(client, session_id)["authoritative_actions"]
        )
        if action["structured_action"].get("type")
        == KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE
        and action["structured_action"].get("target_actor_id") == actor_id
    )


def _use_fixed_san_roll(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    *,
    total: int,
    loss: int,
) -> list[int]:
    roll_calls: list[int] = []

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        roll_calls.append(target)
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

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=roller
    )
    monkeypatch.setattr(session_service_module, "_roll_san_loss_value", lambda _: loss)
    return roll_calls


def _perform_prompt(
    client: TestClient,
    session_id: str,
    actor_id: str,
    prompt: dict[str, Any],
    *,
    expected_state_version: int | None = None,
) -> Any:
    return client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/san-check",
        data={
            "san_check_prompt_action_id": prompt["action_id"],
            "expected_state_version": (
                _snapshot(client, session_id)["state_version"]
                if expected_state_version is None
                else expected_state_version
            ),
        },
        follow_redirects=False,
    )


def test_main_ui_requires_keeper_prompt_and_locks_player_parameters(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    actor_id = actor_ids[0]

    initial_player_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert 'name="source_label"' not in initial_player_html
    assert 'name="success_loss"' not in initial_player_html
    assert 'name="failure_loss"' not in initial_player_html

    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert f'name="san_target__{actor_id}" value="true" checked' in keeper_html
    assert 'name="success_loss"' in keeper_html

    prompt = _request_san_check(client, session_id, keeper_id, actor_id)
    player_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert "雾中失踪者的声音" in player_html
    assert f'value="{prompt["action_id"]}"' in player_html
    assert 'name="source_label"' not in player_html
    assert 'name="success_loss"' not in player_html
    assert 'name="failure_loss"' not in player_html


def test_keeper_prompt_is_private_persistent_and_has_no_state_effect(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    target_actor, peer_actor = actor_ids
    before = _snapshot(client, session_id)
    previous_sanity = before["character_states"][target_actor]["current_sanity"]

    prompt = _request_san_check(client, session_id, keeper_id, target_actor)
    after = _snapshot(client, session_id)

    assert after["character_states"][target_actor]["current_sanity"] == previous_sanity
    assert prompt["source_type"] == "manual_operator"
    assert prompt["actor_type"] == "keeper"
    assert prompt["visibility_scope"] == "investigator_private"
    assert prompt["visible_to"] == [target_actor]
    assert prompt["structured_action"]["keeper_authorized"] is True
    assert prompt["structured_action"]["player_parameters_locked"] is True
    assert prompt["effects"]["character_stat_effects"] == []
    assert prompt["applied_effects"] == []
    assert after["audit_log"][-1]["details"]["control_type"] == (
        "san_check_prompt_created"
    )

    service = client.app.state.session_service
    target_view = service.get_session_view(
        session_id,
        viewer_id=target_actor,
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id=peer_actor,
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    keeper_view = service.get_session_view(
        session_id,
        viewer_id=keeper_id,
        viewer_role=ViewerRole.KEEPER,
    )
    assert prompt["action_id"] in {
        action.action_id for action in target_view.visible_authoritative_actions
    }
    assert prompt["action_id"] not in {
        action.action_id for action in peer_view.visible_authoritative_actions
    }
    assert prompt["action_id"] in {
        action.action_id for action in keeper_view.visible_authoritative_actions
    }


def test_non_keeper_and_non_active_session_cannot_create_prompt(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(
        client,
        scenario_template="whispering_guesthouse",
    )
    before = _snapshot(client, session_id)
    unauthorized = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts",
        data={
            "operator_id": actor_ids[0],
            f"san_target__{actor_ids[0]}": "true",
            "source_label": "越权请求",
            "success_loss": "0",
            "failure_loss": "1",
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert unauthorized.status_code in {400, 403, 409}
    assert _snapshot(client, session_id)["state_version"] == before["state_version"]

    completed = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": keeper_id,
            "conclusion_id": "conclusion.guesthouse_withdrawal",
            "public_epilogue": "调查员主动结束本次委托，未核实的旅店疑点仍保留。",
            "resolution_confirmed": True,
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert completed.status_code == 201
    completed_snapshot = _snapshot(client, session_id)
    assert completed_snapshot["status"] == "completed"
    assert completed_snapshot["scenario_resolution"]["outcome"] == "abandoned"
    rejected = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts",
        data={
            "operator_id": keeper_id,
            f"san_target__{actor_ids[0]}": "true",
            "source_label": "结束后请求",
            "success_loss": "0",
            "failure_loss": "1",
            "expected_state_version": completed_snapshot["state_version"],
        },
        follow_redirects=False,
    )
    assert rejected.status_code in {400, 403, 409}
    assert _snapshot(client, session_id)["state_version"] == (
        completed_snapshot["state_version"]
    )


def test_prompt_resolution_records_one_effect_receipt_and_keeper_aftermath_only(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    target_actor, peer_actor = actor_ids
    prompt = _request_san_check(client, session_id, keeper_id, target_actor)
    before = _snapshot(client, session_id)
    previous_sanity = before["character_states"][target_actor]["current_sanity"]
    roll_calls = _use_fixed_san_roll(client, monkeypatch, total=90, loss=5)

    response = _perform_prompt(client, session_id, target_actor, prompt)
    assert response.status_code == 303
    assert "done=san-check-resolved" in response.headers["location"]
    after = _snapshot(client, session_id)
    assert roll_calls == [previous_sanity]
    assert after["character_states"][target_actor]["current_sanity"] == (
        previous_sanity - 5
    )

    receipt = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == DETERMINISTIC_SAN_CHECK_RECEIPT_ACTION_TYPE
    )
    structured = receipt["structured_action"]
    assert structured["san_check_prompt_action_id"] == prompt["action_id"]
    assert structured["keeper_authorized"] is True
    assert structured["deterministic_rule_receipt"] is True
    assert structured["deterministic_state_change_applied"] is True
    assert structured["resolved_sanity_loss"] == 5
    assert structured["applied_sanity_loss"] == 5
    assert structured["temporary_insanity_review_suggested"] is True
    assert structured["narrative_consequence_applied"] is False
    assert receipt["effects"]["character_stat_effects"] == [
        {"actor_id": target_actor, "current_sanity": previous_sanity - 5,
             "current_hit_points": None, "current_magic_points": None,
             "current_luck": None, "hp_delta": None, "mp_delta": None,
             "san_delta": None, "luck_delta": None}
        ]
    assert len(receipt["applied_effects"]) == 1
    assert receipt["effects"]["status_effects"] == []
    target_state = after["character_states"][target_actor]
    assert target_state["temporary_conditions"] == []
    assert target_state["private_notes"] == []
    aftermath = [
        item
        for item in after["progress_state"]["queued_kp_prompts"]
        if item["category"] == "san_aftermath"
    ]
    assert len(aftermath) == 1
    assert aftermath[0]["san_loss_applied"] == 5
    assert pending_san_check_prompts(_session(client, session_id).authoritative_actions) == ()

    service = client.app.state.session_service
    peer_view = service.get_session_view(
        session_id,
        viewer_id=peer_actor,
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert receipt["action_id"] not in {
        action.action_id for action in peer_view.visible_authoritative_actions
    }

    version_after = after["state_version"]
    duplicate = _perform_prompt(client, session_id, target_actor, prompt)
    assert duplicate.status_code in {400, 403, 409}
    assert roll_calls == [previous_sanity]
    assert _snapshot(client, session_id)["state_version"] == version_after
    client.get(f"/app/sessions/{session_id}/investigator/{target_actor}")
    client.get(f"/app/sessions/{session_id}/investigator/{target_actor}")
    assert roll_calls == [previous_sanity]


def test_wrong_actor_and_direct_player_parameters_fail_before_roll(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    target_actor, peer_actor = actor_ids
    prompt = _request_san_check(client, session_id, keeper_id, target_actor)
    before = _snapshot(client, session_id)
    roll_calls = _use_fixed_san_roll(client, monkeypatch, total=40, loss=1)

    wrong_actor = _perform_prompt(client, session_id, peer_actor, prompt)
    assert wrong_actor.status_code in {400, 403, 409}
    assert roll_calls == []
    assert _snapshot(client, session_id)["state_version"] == before["state_version"]

    arbitrary = client.post(
        f"/app/sessions/{session_id}/investigator/{target_actor}/san-check",
        data={
            "source_label": "玩家自行输入",
            "success_loss": "0",
            "failure_loss": "99",
            "expected_state_version": before["state_version"],
        },
        follow_redirects=False,
    )
    assert arbitrary.status_code in {400, 403, 409}
    assert roll_calls == []
    assert _snapshot(client, session_id)["state_version"] == before["state_version"]


def test_keeper_can_cancel_and_replace_without_a_roll(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    initial_round_token = build_player_turn_token(
        _session(client, session_id)
    )
    prompt = _request_san_check(client, session_id, keeper_id, actor_id)
    assert build_player_turn_token(
        _session(client, session_id)
    ) == initial_round_token
    roll_calls = _use_fixed_san_roll(client, monkeypatch, total=50, loss=2)

    before_duplicate = _snapshot(client, session_id)
    duplicate_pending = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts",
        data={
            "operator_id": keeper_id,
            f"san_target__{actor_id}": "true",
            "source_label": "不应创建的重复请求",
            "success_loss": "0",
            "failure_loss": "1",
            "expected_state_version": before_duplicate["state_version"],
        },
        follow_redirects=False,
    )
    assert duplicate_pending.status_code in {400, 403, 409}
    assert _snapshot(client, session_id)["state_version"] == (
        before_duplicate["state_version"]
    )
    assert roll_calls == []

    current = _snapshot(client, session_id)
    cancelled = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts/{prompt['action_id']}/cancel",
        data={
            "operator_id": keeper_id,
            "expected_state_version": current["state_version"],
        },
        follow_redirects=False,
    )
    assert "done=san-check-cancelled" in cancelled.headers["location"]
    version_after_cancel = _snapshot(client, session_id)["state_version"]
    assert build_player_turn_token(
        _session(client, session_id)
    ) == initial_round_token

    closed = _perform_prompt(client, session_id, actor_id, prompt)
    assert closed.status_code in {400, 403, 409}
    assert roll_calls == []
    assert _snapshot(client, session_id)["state_version"] == version_after_cancel

    replacement = _request_san_check(
        client,
        session_id,
        keeper_id,
        actor_id,
        source_label="更正后的恐怖来源",
        failure_loss="1d3",
    )
    assert replacement["action_id"] != prompt["action_id"]
    assert len(pending_san_check_prompts(_session(client, session_id).authoritative_actions)) == 1
    assert build_player_turn_token(
        _session(client, session_id)
    ) == initial_round_token


def test_zero_loss_does_not_queue_keeper_aftermath(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=1)
    actor_id = actor_ids[0]
    prompt = _request_san_check(
        client,
        session_id,
        keeper_id,
        actor_id,
        success_loss="0",
        failure_loss="0",
    )
    before = _snapshot(client, session_id)
    _use_fixed_san_roll(client, monkeypatch, total=1, loss=0)

    response = _perform_prompt(client, session_id, actor_id, prompt)
    assert "done=san-check-resolved" in response.headers["location"]
    after = _snapshot(client, session_id)
    assert after["character_states"][actor_id]["current_sanity"] == (
        before["character_states"][actor_id]["current_sanity"]
    )
    assert not any(
        item["category"] == "san_aftermath"
        for item in after["progress_state"]["queued_kp_prompts"]
    )


@pytest.mark.parametrize("party_size", [1, 2, 3, 4])
def test_one_to_four_investigators_keep_san_prompts_private(
    client: TestClient,
    party_size: int,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size)
    prompts = [
        _request_san_check(
            client,
            session_id,
            keeper_id,
            actor_id,
            source_label=f"仅属于调查员 {index} 的恐怖来源",
        )
        for index, actor_id in enumerate(actor_ids, start=1)
    ]
    assert len(pending_san_check_prompts(_session(client, session_id).authoritative_actions)) == party_size

    for actor_id, own_prompt in zip(actor_ids, prompts, strict=True):
        html = client.get(
            f"/app/sessions/{session_id}/investigator/{actor_id}"
        ).text
        assert own_prompt["structured_action"]["source_label"] in html
        for other_prompt in prompts:
            if other_prompt["action_id"] == own_prompt["action_id"]:
                continue
            assert other_prompt["structured_action"]["source_label"] not in html


def test_pending_prompt_rebases_peer_form_but_resolved_san_invalidates_it(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, party_size=3)
    target_actor, peer_actor, stale_actor = actor_ids
    initial = _session(client, session_id)
    initial_version = initial.state_version
    round_token = build_player_turn_token(initial)

    prompt = _request_san_check(client, session_id, keeper_id, target_actor)
    prompt_version = _snapshot(client, session_id)["state_version"]
    assert build_player_turn_token(_session(client, session_id)) == round_token

    peer_action = client.post(
        f"/app/sessions/{session_id}/investigator/{peer_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_player_turn_token": round_token,
            "action_text": "我从旧页面核对旅店访客记录。",
        },
        follow_redirects=False,
    )
    assert "done=action-submitted" in peer_action.headers["location"]
    assert build_player_turn_token(_session(client, session_id)) == round_token

    _use_fixed_san_roll(client, monkeypatch, total=90, loss=1)
    resolved = _perform_prompt(
        client,
        session_id,
        target_actor,
        prompt,
        expected_state_version=prompt_version,
    )
    assert "done=san-check-resolved" in resolved.headers["location"]
    assert build_player_turn_token(_session(client, session_id)) != round_token

    stale_action = client.post(
        f"/app/sessions/{session_id}/investigator/{stale_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_player_turn_token": round_token,
            "action_text": "SAN 已变化后，这个旧页面不应继续提交。",
        },
        follow_redirects=False,
    )
    assert stale_action.status_code in {400, 403, 409}


def test_public_pages_keep_raw_and_private_markers_absent(client: TestClient) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    _request_san_check(client, session_id, keeper_id, actor_ids[0])
    pages = [
        client.get(f"/app/sessions/{session_id}/keeper").text,
        client.get(
            f"/app/sessions/{session_id}/investigator/{actor_ids[0]}"
        ).text,
        client.get(
            f"/app/sessions/{session_id}/investigator/{actor_ids[1]}"
        ).text,
    ]
    forbidden = (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    )
    for html in pages:
        assert not any(marker in html for marker in forbidden)


def _ask_all(client: TestClient, session_id: str, keeper_id: str, actor_ids: list[str], **changes: str) -> Any:
    return client.post(f"/app/sessions/{session_id}/keeper/san-check-prompts", follow_redirects=False, data={
        "operator_id": keeper_id, "source_label": "海里站起来的东西", "success_loss": "1", "failure_loss": "1d6+1",
        "expected_state_version": _snapshot(client, session_id)["state_version"],
        **{f"san_target__{actor_id}": "true" for actor_id in actor_ids}, **changes})


def test_everyone_who_saw_it_can_be_asked_at_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, 4)
    assert _ask_all(client, session_id, keeper_id, actor_ids).status_code == 303
    prompts = pending_san_check_prompts(_session(client, session_id).authoritative_actions)
    assert [prompt.structured_action["target_actor_id"] for prompt in prompts] == actor_ids
    # Four players press at the same moment, each from the page they already had open.
    _use_fixed_san_roll(client, monkeypatch, total=20, loss=1)
    opened_at = _snapshot(client, session_id)["state_version"]
    for actor_id, prompt in zip(actor_ids, prompts, strict=True):
        assert _perform_prompt(client, session_id, actor_id, prompt.model_dump(), expected_state_version=opened_at).status_code == 303
    assert not pending_san_check_prompts(_session(client, session_id).authoritative_actions)


def test_one_person_who_cannot_roll_stops_the_whole_request(client: TestClient) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client, 3)
    _request_san_check(client, session_id, keeper_id, actor_ids[2])
    before = _snapshot(client, session_id)
    refused = _ask_all(client, session_id, keeper_id, actor_ids)
    assert refused.status_code == 409 and "调查员3还没掷上一次" in refused.text
    assert _ask_all(client, session_id, keeper_id, []).status_code == 400
    wrong = _ask_all(client, session_id, keeper_id, actor_ids[:2], failure_loss="很多")
    assert wrong.status_code == 400 and "“很多”不是有效的理智损失" in wrong.text
    assert _snapshot(client, session_id) == before


@pytest.mark.parametrize("failure_loss,most", [("1d6", 6), ("1d6+1", 7), ("2d10", 20), ("3", 3)])
def test_a_fumbled_sanity_roll_loses_the_most_it_could(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, failure_loss: str, most: int,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    before = _snapshot(client, session_id)["character_states"][actor_ids[0]]["current_sanity"]
    prompt = _request_san_check(client, session_id, keeper_id, actor_ids[0], failure_loss=failure_loss)
    _use_fixed_san_roll(client, monkeypatch, total=100, loss=1)
    assert _perform_prompt(client, session_id, actor_ids[0], prompt).status_code == 303
    after = _snapshot(client, session_id)
    assert after["character_states"][actor_ids[0]]["current_sanity"] == before - most
    assert "大失败，扣最大值" in after["authoritative_actions"][-1]["text"]


def test_a_flat_bonus_is_added_to_the_rolled_loss(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_service_module, "randint", lambda low, high: high)
    assert session_service_module._roll_san_loss_value("2d6+1") == 13
    assert session_service_module._roll_san_loss_value("4") == 4
