from __future__ import annotations

from collections import deque
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.dice_execution import (
    DiceCheckKind,
    DiceExecutionRequest,
    DiceExecutionResult,
)
from coc_runner.domain.dice import (
    D100Roll,
    OpposedCheckResolution,
    evaluate_d100_roll,
    evaluate_opposed_rolls,
)
from coc_runner.domain.models import (
    InvestigatorOpposedCheckRequest,
    InvestigatorPromptedOpposedCheckRequest,
    InvestigatorLuckSpendRequest,
    InvestigatorPushCheckRequest,
    KeeperOpposedCheckPromptRequest,
    PlayerActionRequest,
    ViewerRole,
)
from coc_runner.domain.opposed_check import (
    COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE,
    COC7_OPPOSED_CHECK_RULE_REFERENCE,
    COC7_OPPOSED_CHECK_SHEET_REFERENCE,
    OPPOSED_CHECK_HOUSE_RULE_REFERENCE,
    OpposedCheckReferenceKind,
)
from tests.test_keeper_supervised_combined_skill_check import (
    _snapshot,
    _start_session,
)
from tests.test_session_import import KEEPER_ID


class RecordingOpposedDiceBackend:
    backend_name = "recording-opposed"

    def __init__(self, *roll_pairs: tuple[int, int]) -> None:
        self._roll_pairs = deque(roll_pairs)
        self.requests: list[DiceExecutionRequest] = []

    def execute_check(self, request: DiceExecutionRequest) -> DiceExecutionResult:
        self.requests.append(request)
        if request.check_kind not in {
            DiceCheckKind.OPPOSED,
            DiceCheckKind.ATTACK_MELEE,
        }:
            raise AssertionError("unexpected non-opposed dice request")
        if not self._roll_pairs:
            raise AssertionError("opposed check attempted an unexpected reroll")
        if request.opposed_target_value is None or request.opposed_label is None:
            raise AssertionError("opposed request omitted its second side")
        actor_total, opponent_total = self._roll_pairs.popleft()
        actor_roll = _roll(
            actor_total,
            target=request.target_value,
            bonus_dice=request.bonus_dice,
            penalty_dice=request.penalty_dice,
        )
        opponent_roll = _roll(
            opponent_total,
            target=request.opposed_target_value,
            bonus_dice=request.opposed_bonus_dice,
            penalty_dice=request.opposed_penalty_dice,
        )
        resolution = evaluate_opposed_rolls(actor_roll, opponent_roll)
        return DiceExecutionResult(
            backend_name=self.backend_name,
            roll=actor_roll,
            success=resolution == OpposedCheckResolution.ACTOR_WIN,
            pushed=False,
            opposed_roll=opponent_roll,
            opposed_label=request.opposed_label,
            opposed_resolution=resolution,
        )


def _roll(
    total: int,
    *,
    target: int,
    bonus_dice: int = 0,
    penalty_dice: int = 0,
) -> D100Roll:
    selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
    return D100Roll(
        unit_die=unit_die,
        tens_dice=[selected_tens],
        selected_tens=selected_tens,
        total=total,
        target=target,
        bonus_dice=bonus_dice,
        penalty_dice=penalty_dice,
        outcome=evaluate_d100_roll(total, target),
    )


def _declare_action(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str = "investigator-1",
    text: str = "我试图说服守卫让我进入档案室。",
) -> str:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    action = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id=actor_id,
            action_text=text,
            visibility_scope="public",
            expected_state_version=session.state_version,
        ),
    ).authoritative_action
    assert action is not None
    return action.action_id


def _request_prompt(
    client: TestClient,
    session_id: str,
    source_action_id: str,
    *,
    actor_id: str = "investigator-1",
    actor_check_kind: OpposedCheckReferenceKind = OpposedCheckReferenceKind.SKILL,
    actor_check_name: str = "心理学",
    opponent_label: str = "守卫的意志",
    opponent_goal: str = "阻止调查员进入档案室",
    opponent_target_value: int = 80,
    actor_bonus_dice: int = 0,
    opponent_penalty_dice: int = 0,
) -> Any:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    return service.request_investigator_opposed_check_prompt(
        session_id,
        KeeperOpposedCheckPromptRequest(
            operator_id=KEEPER_ID,
            target_actor_id=actor_id,
            source_player_action_id=source_action_id,
            actor_check_kind=actor_check_kind,
            actor_check_name=actor_check_name,
            opponent_label=opponent_label,
            opponent_goal=opponent_goal,
            opponent_target_value=opponent_target_value,
            actor_bonus_dice=actor_bonus_dice,
            opponent_penalty_dice=opponent_penalty_dice,
            expected_state_version=session.state_version,
        ),
    )


def test_keeper_prompt_locks_current_values_and_route_records_public_safe_receipt(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_action(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert '<option value="" selected disabled>请明确选择技能或属性</option>' in keeper_page.text
    before = _snapshot(client, session_id)
    prompt_response = _request_prompt(
        client,
        session_id,
        source_action_id,
        actor_bonus_dice=1,
        opponent_penalty_dice=1,
    )
    prompt = prompt_response.authoritative_action

    assert prompt.visibility_scope.value == "investigator_private"
    assert prompt.visible_to == ["investigator-1"]
    assert prompt.structured_action["actor_target_value"] == 50
    assert prompt.structured_action["actor_check_kind"] == "skill"
    assert prompt.structured_action["actor_goal"] == (
        "我试图说服守卫让我进入档案室。"
    )
    assert prompt.structured_action["opponent_goal"] == "阻止调查员进入档案室"
    assert prompt.structured_action["player_parameters_locked"] is True
    assert prompt.structured_action["two_rolls_required"] is True
    assert prompt.structured_action["pushed_check_supported"] is False
    assert prompt.structured_action["rule_references"] == [
        COC7_OPPOSED_CHECK_RULE_REFERENCE,
        COC7_OPPOSED_CHECK_MODIFIER_RULE_REFERENCE,
        COC7_OPPOSED_CHECK_SHEET_REFERENCE,
        OPPOSED_CHECK_HOUSE_RULE_REFERENCE,
    ]
    assert prompt.effects.model_dump(mode="json") == before[
        "authoritative_actions"
    ][-1]["effects"]
    assert _snapshot(client, session_id)["character_states"] == before[
        "character_states"
    ]

    service = client.app.state.session_service
    target_view = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert prompt.action_id in {
        action.action_id for action in target_view.visible_authoritative_actions
    }
    assert prompt.action_id not in {
        action.action_id for action in peer_view.visible_authoritative_actions
    }
    target_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    ).text
    assert "Keeper 锁定对抗" in target_html
    assert "守卫的意志 80" in target_html
    assert 'name="actor_check_ref"' not in target_html
    assert prompt.action_id not in peer_html

    backend = RecordingOpposedDiceBackend((20, 30))
    service.dice_execution_backend = backend
    current = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/opposed-check",
        data={
            "opposed_check_prompt_action_id": prompt.action_id,
            "expected_state_version": current["state_version"],
            # Malicious noise is ignored; only the persisted prompt is trusted.
            "actor_check_ref": "attribute:strength",
            "actor_target_value": "999",
            "opponent_label": "伪造对手",
            "opponent_target_value": "1",
            "actor_dice_modifier": "penalty_2",
        },
    )

    assert response.status_code == 200, response.text
    assert "最近一次对抗检定" in response.text
    assert "对手胜出" in response.text
    assert len(backend.requests) == 1
    request = backend.requests[0]
    assert request.check_kind == DiceCheckKind.OPPOSED
    assert request.label == "心理学"
    assert request.target_value == 50
    assert request.bonus_dice == 1
    assert request.penalty_dice == 0
    assert request.opposed_label == "守卫的意志"
    assert request.opposed_target_value == 80
    assert request.opposed_penalty_dice == 1

    after = _snapshot(client, session_id)
    receipt = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("opposed_check_prompt_action_id")
        == prompt.action_id
        and action["structured_action"].get("type")
        == "deterministic_rule_check_receipt"
    )
    structured = receipt["structured_action"]
    assert structured["source_player_action_id"] == source_action_id
    assert structured["resolution"] == "opponent_win"
    assert structured["target_value_tie_break_used"] is True
    assert structured["roll_count"] == 2
    assert structured["player_parameters_locked"] is True
    assert structured["luck_spend_supported"] is False
    assert structured["pushed_check_supported"] is False
    assert structured["automatic_consequence_applied"] is False
    assert structured["development_mark_added"] is False
    assert structured["development_mark_reason"] == "check_failed"
    assert receipt["effects"] == before["authoritative_actions"][-1]["effects"]
    assert after["character_states"]["investigator-1"][
        "skill_development_marks"
    ] == []
    with pytest.raises(ValueError, match="eligible|不支持|孤注"):
        service.request_investigator_pushed_check(
            session_id,
            InvestigatorPushCheckRequest(
                actor_id="investigator-1",
                rule_check_receipt_action_id=receipt["action_id"],
                justification="我想重新尝试。",
                expected_state_version=after["state_version"],
            ),
        )
    with pytest.raises(ValueError, match="eligible|不支持|幸运"):
        service.spend_investigator_luck(
            session_id,
            InvestigatorLuckSpendRequest(
                actor_id="investigator-1",
                rule_check_receipt_action_id=receipt["action_id"],
                expected_state_version=after["state_version"],
            ),
        )


def test_equal_target_stalemate_and_attribute_check_have_no_automatic_consequence(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(
        client,
        session_id,
        text="我用力顶住房门，不让守卫把门推开。",
    )
    prompt = _request_prompt(
        client,
        session_id,
        source_action_id,
        actor_check_kind=OpposedCheckReferenceKind.ATTRIBUTE,
        actor_check_name="strength",
        opponent_label="守卫的力量",
        opponent_goal="把调查员推出门外",
        opponent_target_value=50,
    )
    service = client.app.state.session_service
    backend = RecordingOpposedDiceBackend((20, 20))
    service.dice_execution_backend = backend
    response = service.perform_investigator_prompted_opposed_check(
        session_id,
        InvestigatorPromptedOpposedCheckRequest(
            actor_id="investigator-1",
            opposed_check_prompt_action_id=prompt.opposed_check_prompt_action_id,
            expected_state_version=prompt.state_version,
        ),
    )

    assert response.actor_check_kind == OpposedCheckReferenceKind.ATTRIBUTE
    assert response.actor_check_label == "力量"
    assert response.actor_target_value == 50
    assert response.resolution == OpposedCheckResolution.DRAW
    assert response.success is False
    assert response.stalemate_recheck_required is True
    assert response.keeper_follow_up_required is True
    assert response.development_mark_reason is None
    structured = response.authoritative_action.structured_action
    assert structured["target_value_tie_break_used"] is False
    assert structured["stalemate_recheck_required"] is True
    assert structured["keeper_follow_up_required"] is True
    assert response.authoritative_action.effects.model_dump(mode="json") == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }


def test_winning_skill_side_uses_success_level_first_and_adds_one_development_mark(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id)
    service = client.app.state.session_service
    backend = RecordingOpposedDiceBackend((5, 30))
    service.dice_execution_backend = backend

    response = service.perform_investigator_prompted_opposed_check(
        session_id,
        InvestigatorPromptedOpposedCheckRequest(
            actor_id="investigator-1",
            opposed_check_prompt_action_id=prompt.opposed_check_prompt_action_id,
            expected_state_version=prompt.state_version,
        ),
    )

    assert response.resolution == OpposedCheckResolution.ACTOR_WIN
    assert response.success is True
    assert response.development_mark_eligible is True
    assert response.development_mark_added is True
    assert response.development_mark_reason == "mark_added"
    assert response.authoritative_action.structured_action[
        "target_value_tie_break_used"
    ] is False
    marks = _snapshot(client, session_id)["character_states"]["investigator-1"][
        "skill_development_marks"
    ]
    assert [mark["skill_name"] for mark in marks] == ["心理学"]
    assert len(backend.requests) == 1


def test_modern_opposed_route_requires_prompt_and_legacy_service_remains_available(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    _declare_action(client, session_id)
    service = client.app.state.session_service
    backend = RecordingOpposedDiceBackend((15, 70), (15, 70))
    service.dice_execution_backend = backend
    before = _snapshot(client, session_id)

    route_response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/opposed-check",
        data={
            "expected_state_version": before["state_version"],
            "actor_label": "话术",
            "actor_target_value": "99",
            "opponent_label": "守卫",
            "opponent_target_value": "1",
        },
    )
    assert route_response.status_code == 400
    assert backend.requests == []
    assert _snapshot(client, session_id) == before

    with pytest.raises(ValidationError, match="extra"):
        InvestigatorPromptedOpposedCheckRequest.model_validate(
            {
                "actor_id": "investigator-1",
                "opposed_check_prompt_action_id": "prompt-1",
                "expected_state_version": 1,
                "actor_target_value": 99,
            }
        )

    legacy = service.perform_investigator_opposed_check(
        session_id,
        InvestigatorOpposedCheckRequest(
            actor_id="investigator-1",
            actor_label="话术",
            actor_target_value=60,
            opponent_label="守卫意志",
            opponent_target_value=40,
        ),
    )
    assert legacy.resolution == OpposedCheckResolution.ACTOR_WIN
    assert legacy.state_version == before["state_version"]
    assert len(backend.requests) == 1
