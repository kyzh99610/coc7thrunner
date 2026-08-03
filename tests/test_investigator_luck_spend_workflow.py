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
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import (
    ActionEffects,
    CharacterStatEffect,
    DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    InvestigatorLuckSpendRequest,
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    PlayerActionRequest,
    SessionState,
)


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _session(client: TestClient, session_id: str) -> SessionState:
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    return session


def _create_active_session(
    client: TestClient,
    *,
    luck_values: tuple[int, ...] = (50,),
) -> tuple[str, str, list[str]]:
    data: dict[str, str] = {
        "keeper_name": "幸运检定 Keeper",
        "playtest_group": "deterministic-luck-spend",
        "scenario_template": "fog_harbor_bells",
    }
    for index, luck in enumerate(luck_values, start=1):
        data[f"investigator_{index}_name"] = f"调查员{index}"
        data[f"investigator_{index}_luck"] = str(luck)
    created = client.post("/app/setup", data=data, follow_redirects=False)
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    initial = _snapshot(client, session_id)
    keeper_id = str(initial["keeper_id"])
    actor_ids = [str(item["actor_id"]) for item in initial["participants"]]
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


def _use_rolls(client: TestClient, totals: Iterable[int]) -> None:
    remaining = list(totals)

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


def _skill_name(session: SessionState, actor_id: str) -> str:
    participant = next(
        item for item in session.participants if item.actor_id == actor_id
    )
    return next(iter(participant.character.skills))


def _record_failed_check(
    client: TestClient,
    session_id: str,
    actor_id: str,
    *,
    source_player_action_id: str | None = None,
) -> dict[str, Any]:
    session = _session(client, session_id)
    response = client.app.state.session_service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id=actor_id,
            skill_name=_skill_name(session, actor_id),
            expected_state_version=session.state_version,
            source_player_action_id=source_player_action_id,
        ),
    )
    assert response.success is False
    return response.authoritative_action.model_dump(mode="json")


def _spend_luck(
    client: TestClient,
    session_id: str,
    actor_id: str,
    receipt_id: str,
    *,
    expected_state_version: int | None = None,
) -> Any:
    version = expected_state_version or int(_snapshot(client, session_id)["state_version"])
    return client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/luck-spends",
        data={
            "rule_check_receipt_action_id": receipt_id,
            "expected_state_version": version,
        },
        follow_redirects=False,
    )


def test_setup_initializes_independent_luck_balances_for_four_investigators(
    client: TestClient,
) -> None:
    setup_html = client.get("/app/setup").text
    assert 'name="investigator_1_luck"' in setup_html
    assert 'min="0"' in setup_html
    assert 'max="99"' in setup_html

    session_id, _, actor_ids = _create_active_session(
        client,
        luck_values=(7, 18, 29, 40),
    )
    snapshot = _snapshot(client, session_id)
    assert [
        snapshot["character_states"][actor_id]["current_luck"]
        for actor_id in actor_ids
    ] == [7, 18, 29, 40]
    assert [
        item["character"]["starting_luck"]
        for item in snapshot["participants"]
    ] == [7, 18, 29, 40]


def test_exact_luck_spend_is_atomic_private_and_idempotent(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(
        client,
        luck_values=(12, 33),
    )
    actor_id, peer_id = actor_ids
    _use_rolls(client, [75])
    receipt = _record_failed_check(client, session_id, actor_id)

    actor_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert "幸运消费" in actor_html
    assert "需要 5 / 当前 12" in actor_html
    assert "确认消耗 5 点幸运" in actor_html
    assert 'name="luck_cost"' not in actor_html

    spent = _spend_luck(client, session_id, actor_id, receipt["action_id"])
    assert "demo_result=luck-spent" in spent.headers["location"]
    after = _snapshot(client, session_id)
    assert after["character_states"][actor_id]["current_luck"] == 7
    assert after["character_states"][peer_id]["current_luck"] == 33
    luck_receipts = [
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
    ]
    assert len(luck_receipts) == 1
    payload = luck_receipts[0]["structured_action"]
    assert payload["rule_check_receipt_action_id"] == receipt["action_id"]
    assert payload["original_roll_total"] == 75
    assert payload["effective_roll_total"] == 70
    assert payload["luck_spent"] == 5
    assert payload["previous_luck"] == 12
    assert payload["current_luck"] == 7
    assert payload["success"] is True
    assert payload["fail_forward_required"] is False
    assert payload["narrative_consequence_applied"] is False
    assert luck_receipts[0]["effects"]["character_stat_effects"][0]["current_luck"] == 7
    assert luck_receipts[0]["applied_effects"][0]["effect_type"] == "character_stats"

    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/{peer_id}"
    ).text
    assert "幸运 12 → 7" not in peer_html
    assert "当前 33" in peer_html
    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "消耗 5 点幸运" in keeper_html

    version_after = int(after["state_version"])
    duplicate = _spend_luck(
        client,
        session_id,
        actor_id,
        receipt["action_id"],
        expected_state_version=version_after,
    )
    assert "demo_error=luck-spend-already-resolved" in duplicate.headers["location"]
    duplicate_snapshot = _snapshot(client, session_id)
    assert duplicate_snapshot["state_version"] == version_after
    assert duplicate_snapshot["character_states"][actor_id]["current_luck"] == 7


def test_luck_spend_rejects_insufficient_balance_and_fumble(
    client: TestClient,
) -> None:
    session_id, _, (actor_id,) = _create_active_session(
        client,
        luck_values=(3,),
    )
    _use_rolls(client, [75, 100])
    expensive_receipt = _record_failed_check(client, session_id, actor_id)
    before = _snapshot(client, session_id)
    html = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}").text
    assert "当前幸运不足" in html
    assert "确认消耗 5 点幸运" not in html
    rejected = _spend_luck(client, session_id, actor_id, expensive_receipt["action_id"])
    assert "demo_error=luck-spend-insufficient" in rejected.headers["location"]
    assert _snapshot(client, session_id)["state_version"] == before["state_version"]

    fumble_receipt = _record_failed_check(client, session_id, actor_id)
    rejected_fumble = _spend_luck(
        client,
        session_id,
        actor_id,
        fumble_receipt["action_id"],
    )
    assert "demo_error=luck-spend-not-eligible" in rejected_fumble.headers["location"]
    assert _snapshot(client, session_id)["character_states"][actor_id]["current_luck"] == 3


def test_luck_and_pushed_check_are_mutually_exclusive(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(
        client,
        luck_values=(50, 50),
    )
    first_actor, second_actor = actor_ids
    _use_rolls(client, [75, 76])
    first_receipt = _record_failed_check(client, session_id, first_actor)
    second_receipt = _record_failed_check(client, session_id, second_actor)

    session = _session(client, session_id)
    client.app.state.session_service.request_investigator_pushed_check(
        session_id,
        InvestigatorPushCheckRequest(
            actor_id=first_actor,
            rule_check_receipt_action_id=first_receipt["action_id"],
            justification="我改变路径，冒险从湿滑外墙贴近检查。",
            expected_state_version=session.state_version,
        ),
    )
    after_request = _snapshot(client, session_id)
    blocked_luck = _spend_luck(
        client,
        session_id,
        first_actor,
        first_receipt["action_id"],
        expected_state_version=int(after_request["state_version"]),
    )
    assert "demo_error=luck-spend-already-resolved" in blocked_luck.headers["location"]

    spent = _spend_luck(client, session_id, second_actor, second_receipt["action_id"])
    assert "demo_result=luck-spent" in spent.headers["location"]
    current = _session(client, session_id)
    with pytest.raises(ValueError, match="push_check_receipt_not_eligible"):
        client.app.state.session_service.request_investigator_pushed_check(
            session_id,
            InvestigatorPushCheckRequest(
                actor_id=second_actor,
                rule_check_receipt_action_id=second_receipt["action_id"],
                justification="我改用另一条更危险的路线再次尝试。",
                expected_state_version=current.state_version,
            ),
        )
    assert not any(
        item.receipt.action_id == second_receipt["action_id"]
        for item in luck_spend_opportunities(
            current.authoritative_actions,
            actor_id=second_actor,
        )
    )
    assert second_receipt["action_id"] not in {
        item.action_id
        for item in pushable_rule_check_receipts(
            current.authoritative_actions,
            actor_id=second_actor,
        )
    }


def test_stale_peer_submission_cannot_double_spend_or_cross_balances(
    client: TestClient,
) -> None:
    session_id, _, actor_ids = _create_active_session(
        client,
        luck_values=(20, 30),
    )
    first_actor, second_actor = actor_ids
    _use_rolls(client, [75, 76])
    first_receipt = _record_failed_check(client, session_id, first_actor)
    second_receipt = _record_failed_check(client, session_id, second_actor)
    shared_version = int(_snapshot(client, session_id)["state_version"])

    assert "demo_result=luck-spent" in _spend_luck(
        client,
        session_id,
        first_actor,
        first_receipt["action_id"],
        expected_state_version=shared_version,
    ).headers["location"]
    stale = _spend_luck(
        client,
        session_id,
        second_actor,
        second_receipt["action_id"],
        expected_state_version=shared_version,
    )
    assert "demo_error=stale-state" in stale.headers["location"]
    after_stale = _snapshot(client, session_id)
    assert after_stale["character_states"][first_actor]["current_luck"] == 15
    assert after_stale["character_states"][second_actor]["current_luck"] == 30

    retried = _spend_luck(
        client,
        session_id,
        second_actor,
        second_receipt["action_id"],
        expected_state_version=int(after_stale["state_version"]),
    )
    assert "demo_result=luck-spent" in retried.headers["location"]
    final = _snapshot(client, session_id)
    assert final["character_states"][second_actor]["current_luck"] == 24


def test_luck_adjusted_receipt_replaces_failure_in_fog_turn_draft(
    client: TestClient,
) -> None:
    session_id, _, (actor_id,) = _create_active_session(
        client,
        luck_values=(10,),
    )
    before_action = _session(client, session_id)
    submitted = client.app.state.session_service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id=actor_id,
            action_text="我检查码头石阶上的潮湿脚印。",
            expected_state_version=before_action.state_version,
        ),
    )
    assert submitted.authoritative_action is not None
    _use_rolls(client, [75])
    receipt = _record_failed_check(
        client,
        session_id,
        actor_id,
        source_player_action_id=submitted.authoritative_action.action_id,
    )
    token_before = build_fog_harbor_demo_round_token(_session(client, session_id))
    response = client.app.state.session_service.spend_investigator_luck(
        session_id,
        InvestigatorLuckSpendRequest(
            actor_id=actor_id,
            rule_check_receipt_action_id=receipt["action_id"],
            expected_state_version=_session(client, session_id).state_version,
        ),
    )
    assert response.luck_spent == 5
    assert response.current_luck == 5
    session = _session(client, session_id)
    assert build_fog_harbor_demo_round_token(session) == token_before
    plan = build_fog_harbor_demo_turn_draft(session)
    structured = plan.request.structured_action
    assert structured["failed_rule_check_count"] == 0
    assert structured["fail_forward_required"] is False
    assert structured["rule_check_receipts"][0]["success"] is True
    assert structured["rule_check_receipts"][0]["luck_spent"] == 5
    assert structured["rule_check_receipts"][0]["roll_total"] == 70


def test_generic_player_action_cannot_forge_luck_receipt(
    client: TestClient,
) -> None:
    session_id, _, (actor_id,) = _create_active_session(client)
    before = _session(client, session_id)
    with pytest.raises(ValueError, match="player_action_invalid"):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=actor_id,
                action_text="伪造幸运消费",
                expected_state_version=before.state_version,
                structured_action={
                    "type": DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
                    "luck_spent": 1,
                },
            ),
        )
    after = _snapshot(client, session_id)
    assert after["state_version"] == before.state_version
    assert after["character_states"][actor_id]["current_luck"] == 50
    assert not any(
        action["structured_action"].get("type")
        == DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
        for action in after["authoritative_actions"]
    )

    with pytest.raises(ValueError, match="luck_state_mutation_requires_deterministic_receipt"):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id=actor_id,
                action_text="试图通过通用 effect 回填幸运",
                expected_state_version=before.state_version,
                effects=ActionEffects(
                    character_stat_effects=[
                        CharacterStatEffect(
                            actor_id=actor_id,
                            current_luck=99,
                        )
                    ]
                ),
            ),
        )
    assert _snapshot(client, session_id)["character_states"][actor_id]["current_luck"] == 50


def test_missing_page_version_fails_closed_without_spending_luck(
    client: TestClient,
) -> None:
    session_id, _, (actor_id,) = _create_active_session(client)
    _use_rolls(client, [75])
    receipt = _record_failed_check(client, session_id, actor_id)
    before = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/luck-spends",
        data={"rule_check_receipt_action_id": receipt["action_id"]},
        follow_redirects=False,
    )
    assert "demo_error=stale-state" in response.headers["location"]
    after = _snapshot(client, session_id)
    assert after["state_version"] == before["state_version"]
    assert after["character_states"][actor_id]["current_luck"] == 50
