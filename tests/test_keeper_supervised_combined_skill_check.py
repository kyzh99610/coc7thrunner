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
from coc_runner.application.demo_play_loop import build_fog_harbor_demo_round_token
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.combined_skill_check import (
    COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE,
    COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE,
    COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE,
    CombinedSkillCheckResolutionMode,
)
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorCombinedSkillCheckRequest,
    InvestigatorLuckSpendRequest,
    InvestigatorPushCheckRequest,
    KeeperCombinedSkillCheckPromptRequest,
    PlayerActionRequest,
    RollbackRequest,
    ViewerRole,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID


class RecordingDiceBackend:
    backend_name = "recording"

    def __init__(self, *totals: int) -> None:
        self._totals = deque(totals)
        self.requests: list[DiceExecutionRequest] = []

    def execute_check(self, request: DiceExecutionRequest) -> DiceExecutionResult:
        self.requests.append(request)
        if not self._totals:
            raise AssertionError("combined skill check attempted an unexpected reroll")
        total = self._totals.popleft()
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return DiceExecutionResult(
            backend_name=self.backend_name,
            roll=D100Roll(
                unit_die=unit_die,
                tens_dice=[selected_tens],
                selected_tens=selected_tens,
                total=total,
                target=request.target_value,
                bonus_dice=request.bonus_dice,
                penalty_dice=request.penalty_dice,
                outcome=evaluate_d100_roll(total, request.target_value),
            ),
            success=False,
            pushed=False,
        )


def _scenario() -> dict[str, Any]:
    return make_scenario(
        start_scene_id="scene.archive",
        scenes=[
            {
                "scene_id": "scene.archive",
                "title": "档案室",
                "summary": "旧卷宗按年份塞满木柜。",
                "phase": "investigation",
                "revealed": True,
                "linked_clue_ids": ["clue.erased-entry"],
            }
        ],
        clues=[
            {
                "clue_id": "clue.erased-entry",
                "title": "被擦除的登记",
                "text": "一行来访记录被新墨覆盖。",
                "visibility_scope": "kp_only",
                "core_clue_flag": True,
                "alternate_paths": ["询问夜班柜员"],
                "fail_forward_text": "失败仍能确认覆盖墨迹很新。",
            }
        ],
    )


def _start_session(client: TestClient, *, participants: int = 2) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [
                make_participant(f"investigator-{index}", f"调查员{index}")
                for index in range(1, participants + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    return session_id


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _declare_public_action(client: TestClient, session_id: str) -> str:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    action = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id="investigator-1",
            action_text="我同时观察覆盖墨迹，并判断记录者是否刻意误导。",
            visibility_scope="public",
            expected_state_version=session.state_version,
        ),
    ).authoritative_action
    assert action is not None
    return action.action_id


def _perform(
    client: TestClient,
    session_id: str,
    *,
    mode: CombinedSkillCheckResolutionMode,
    source_player_action_id: str | None = None,
    bonus_dice: int = 0,
) -> object:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    return service.perform_investigator_combined_skill_check(
        session_id,
        InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1",
            skill_names=["侦查", "心理学"],
            resolution_mode=mode,
            keeper_instruction_confirmed=True,
            bonus_dice=bonus_dice,
            expected_state_version=session.state_version,
            source_player_action_id=source_player_action_id,
        ),
    )


def test_combined_skill_check_uses_exactly_one_roll_and_records_per_skill_results(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    backend = RecordingDiceBackend(55)
    client.app.state.session_service.dice_execution_backend = backend

    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
    )

    assert len(backend.requests) == 1
    request = backend.requests[0]
    assert request.check_kind == DiceCheckKind.COMBINED_SKILL
    assert request.target_value == 60
    assert response.roll.total == 55
    assert response.roll_count == 1
    assert response.success is True
    assert [(item.skill_name, item.skill_value, item.success) for item in response.skill_results] == [
        ("侦查", 60, True),
        ("心理学", 50, False),
    ]
    structured = response.authoritative_action.structured_action
    assert structured["single_roll_reused"] is True
    assert structured["roll_count"] == 1
    assert structured["resolution_mode"] == "any_success"
    assert structured["aggregate_target"] == 60
    assert structured["aggregate_success"] is True
    assert structured["luck_spend_supported"] is False
    assert structured["pushed_check_supported"] is False
    assert structured["rule_references"] == [
        COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE,
        COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE,
        COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE,
    ]
    assert "一次掷骰 55" in response.authoritative_action.text
    assert "侦查 60：成功" in response.authoritative_action.text
    assert "心理学 50：失败" in response.authoritative_action.text


def test_all_succeed_uses_lowest_target_and_marks_only_individually_successful_skill(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    backend = RecordingDiceBackend(55)
    client.app.state.session_service.dice_execution_backend = backend

    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
    )

    assert backend.requests[0].target_value == 50
    assert response.success is False
    marks = {item.skill_name: item for item in response.development_mark_results}
    assert marks["侦查"].development_mark_added is True
    assert marks["心理学"].development_mark_added is False
    assert marks["心理学"].development_mark_reason == "check_failed"
    character_state = _snapshot(client, session_id)["character_states"]["investigator-1"]
    assert [item["skill_name"] for item in character_state["skill_development_marks"]] == [
        "侦查"
    ]


def test_bonus_die_combined_check_does_not_add_development_marks(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)

    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
        bonus_dice=1,
    )

    assert response.success is True
    assert all(
        item.development_mark_reason == "bonus_dice_used"
        for item in response.development_mark_results
    )
    assert (
        _snapshot(client, session_id)["character_states"]["investigator-1"]
        ["skill_development_marks"]
        == []
    )


def test_invalid_combined_check_fails_before_dice_or_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    backend = RecordingDiceBackend(20)
    service = client.app.state.session_service
    service.dice_execution_backend = backend
    before = _snapshot(client, session_id)

    with pytest.raises(ValueError, match="Keeper"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                skill_names=["侦查", "心理学"],
                resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
                keeper_instruction_confirmed=False,
                expected_state_version=before["state_version"],
            ),
        )
    with pytest.raises(ValueError, match="不存在"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                skill_names=["侦查", "不存在"],
                resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
                keeper_instruction_confirmed=True,
                expected_state_version=before["state_version"],
            ),
        )
    with pytest.raises(ValidationError, match="unique"):
        InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1",
            skill_names=["侦查", "侦查"],
            resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
            keeper_instruction_confirmed=True,
        )

    assert backend.requests == []
    assert _snapshot(client, session_id) == before


def test_zero_value_combined_skill_fails_before_dice_or_state_mutation(
    client: TestClient,
) -> None:
    participant = make_participant("investigator-1", "林舟")
    participant["character"]["skills"]["克苏鲁神话"] = 0
    created = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [participant],
        },
    )
    assert created.status_code == 201, created.text
    session_id = created.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    before = _snapshot(client, session_id)

    with pytest.raises(ValueError, match="大于 0"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                skill_names=["侦查", "克苏鲁神话"],
                resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
                keeper_instruction_confirmed=True,
                expected_state_version=before["state_version"],
            ),
        )

    assert backend.requests == []
    assert _snapshot(client, session_id) == before


def test_combined_receipt_preserves_source_visibility_and_is_not_push_luck_or_group_eligible(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_public_action(client, session_id)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(90)
    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
        source_player_action_id=source_action_id,
    )
    receipt = response.authoritative_action

    assert receipt.visibility_scope.value == "public"
    assert receipt.visible_to == []
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    batch = inspect_player_turn(session)
    assert [item.action_id for item in batch.rule_check_receipts] == [receipt.action_id]
    with pytest.raises(ValueError, match="不支持|eligible|push|孤注"):
        client.app.state.session_service.request_investigator_pushed_check(
            session_id,
            InvestigatorPushCheckRequest(
                actor_id="investigator-1",
                rule_check_receipt_action_id=receipt.action_id,
                justification="我想换个方式再试。",
                expected_state_version=response.state_version,
            ),
        )
    with pytest.raises((ValueError, ConflictError), match="Luck|幸运|eligible|不支持"):
        client.app.state.session_service.spend_investigator_luck(
            session_id,
            InvestigatorLuckSpendRequest(
                actor_id="investigator-1",
                rule_check_receipt_action_id=receipt.action_id,
                expected_state_version=response.state_version,
            ),
        )

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "组合技能 · 一次掷骰 90" in keeper_page
    assert "当前没有与公开或同地点调查员声明关联的最终技能回执" in keeper_page


def test_standalone_combined_receipt_is_private_to_actor_and_keeper(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(45)
    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
    )
    service = client.app.state.session_service

    own_view = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    _, keeper_view, _, _ = service.get_keeper_workspace(session_id)

    assert response.authoritative_action.visibility_scope.value == (
        "investigator_private"
    )
    assert [item.action_id for item in own_view.visible_authoritative_actions] == [
        response.authoritative_action.action_id
    ]
    assert peer_view.visible_authoritative_actions == []
    assert [item.action_id for item in keeper_view.visible_authoritative_actions] == [
        response.authoritative_action.action_id
    ]
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    ).text
    assert "组合技能检定（Keeper 指定" not in peer_page


def test_keeper_can_use_combined_receipt_for_fail_forward_clue_resolution(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_public_action(client, session_id)
    service = client.app.state.session_service
    before_prompt = service.repository.get(session_id)
    assert before_prompt is not None
    prompt = service.request_investigator_combined_skill_check(
        session_id,
        KeeperCombinedSkillCheckPromptRequest(
            operator_id=KEEPER_ID,
            target_actor_id="investigator-1",
            source_player_action_id=source_action_id,
            skill_names=["侦查", "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
            expected_state_version=before_prompt.state_version,
        ),
    )
    service.dice_execution_backend = RecordingDiceBackend(90)
    check = service.perform_investigator_combined_skill_check(
        session_id,
        InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1",
            combined_skill_prompt_action_id=(
                prompt.combined_skill_prompt_action_id
            ),
            expected_state_version=prompt.state_version,
        ),
    )

    response = client.post(
        f"/sessions/{session_id}/keeper/clues/clue.erased-entry/discovery-resolution",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": check.state_version,
            "source_player_action_id": source_action_id,
            "rule_check_receipt_action_id": check.authoritative_action.action_id,
            "outcome": "partial_fail_forward",
            "result_narration": "虽然字迹无法复原，但覆盖墨迹仍未干透。",
            "resolution_confirmed": True,
        },
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["check_kind"] == "combined_skill"
    assert payload["success"] is False
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    resolution = session.authoritative_actions[-1].structured_action
    assert resolution["resolution_mode"] == "all_succeed"
    assert resolution["single_roll_reused"] is True
    assert len(resolution["skill_results"]) == 2
    assert inspect_player_turn(session).source_actions == ()
    clue = next(
        item
        for item in _snapshot(client, session_id)["scenario"]["clues"]
        if item["clue_id"] == "clue.erased-entry"
    )
    assert clue["status"] == "partially_understood"


def test_investigator_workspace_renders_and_submits_keeper_confirmed_combined_check(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(45)
    page = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")

    assert page.status_code == 200
    assert "组合技能检定" in page.text
    assert "当前没有 Keeper 发起的组合技能检定" in page.text
    assert 'name="skill_name_1"' not in page.text
    assert 'name="resolution_mode"' not in page.text

    source_action_id = _declare_public_action(client, session_id)
    before_prompt = _snapshot(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "发起组合技能检定" in keeper_page.text
    assert "第一项技能" in keeper_page.text
    assert '<option value="" selected disabled>请明确选择技能</option>' in keeper_page.text
    assert "第四项技能（可选）" in keeper_page.text
    prompted = client.post(
        f"/app/sessions/{session_id}/keeper/combined-skill-check-prompts",
        data={
            "operator_id": KEEPER_ID,
            "target_actor_id": "investigator-1",
            "source_player_action_id": source_action_id,
            "expected_state_version": before_prompt["state_version"],
            "skill_name_1": "侦查",
            "skill_name_2": "心理学",
            "resolution_mode": "any_success",
            "dice_modifier": "normal",
        },
        follow_redirects=False,
    )
    assert prompted.status_code == 303
    assert "demo_result=combined-skill-check-requested" in prompted.headers[
        "location"
    ]
    prompt = next(
        action
        for action in reversed(_snapshot(client, session_id)["authoritative_actions"])
        if action["structured_action"].get("type")
        == "keeper_combined_skill_check_prompt"
    )

    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "Keeper 锁定技能" in player_page.text
    assert "侦查 60" in player_page.text
    assert "心理学 50" in player_page.text
    assert 'name="skill_name_1"' not in player_page.text
    assert 'name="resolution_mode"' not in player_page.text
    assert COC7_COMBINED_SKILL_CHECK_RULE_REFERENCE in player_page.text
    assert COC7_COMBINED_SKILL_CHECK_SHEET_REFERENCE in player_page.text
    assert COMBINED_SKILL_CHECK_HOUSE_RULE_REFERENCE in player_page.text
    current = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/combined-skill-check",
        data={
            "expected_state_version": current["state_version"],
            "combined_skill_prompt_action_id": prompt["action_id"],
        },
    )
    assert response.status_code == 200, response.text
    assert "最近一次组合技能检定" in response.text
    assert "一次掷骰：45" in response.text
    assert "侦查：60 / 成功" in response.text
    assert "心理学：50 / 成功" in response.text
    assert "叙事与线索后果仍待 Keeper 审查" in response.text


def test_combined_skill_labels_are_html_escaped_in_form_and_result(
    client: TestClient,
) -> None:
    unsafe_skill_name = "<script>alert(1)</script>"
    participant = make_participant("investigator-1", "林舟")
    participant["character"]["skills"][unsafe_skill_name] = 65
    created = client.post(
        "/sessions/start",
        json={
            "keeper_name": "测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [participant],
        },
    )
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(20)

    page = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    assert unsafe_skill_name not in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    source_action_id = _declare_public_action(client, session_id)
    service = client.app.state.session_service
    before_prompt = service.repository.get(session_id)
    assert before_prompt is not None
    prompt = service.request_investigator_combined_skill_check(
        session_id,
        KeeperCombinedSkillCheckPromptRequest(
            operator_id=KEEPER_ID,
            target_actor_id="investigator-1",
            source_player_action_id=source_action_id,
            skill_names=[unsafe_skill_name, "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
            expected_state_version=before_prompt.state_version,
        ),
    )
    locked_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert unsafe_skill_name not in locked_page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in locked_page.text
    response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/combined-skill-check",
        data={
            "expected_state_version": prompt.state_version,
            "combined_skill_prompt_action_id": (
                prompt.combined_skill_prompt_action_id
            ),
        },
    )

    assert response.status_code == 200
    assert unsafe_skill_name not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text


def test_combined_receipt_survives_restart_and_rolls_back_with_development_marks(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _snapshot(client, session_id)
    client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(40)
    response = _perform(
        client,
        session_id,
        mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
    )
    db_url = client.app.state.settings.db_url

    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = restarted.app.state.session_service.snapshot_session(session_id)
        assert restarted_snapshot["authoritative_actions"][-1]["action_id"] == (
            response.authoritative_action.action_id
        )
        assert restarted_snapshot["authoritative_actions"][-1]["structured_action"][
            "combined_skill_check"
        ] is True
        assert len(
            restarted_snapshot["character_states"]["investigator-1"]
            ["skill_development_marks"]
        ) == 2

    rolled_back = client.app.state.session_service.rollback_session(
        session_id,
        RollbackRequest(target_version=before["state_version"]),
    )
    assert rolled_back.state_version > response.state_version
    after = _snapshot(client, session_id)
    assert all(
        action["action_id"] != response.authoritative_action.action_id
        for action in after["authoritative_actions"]
    )
    assert after["character_states"]["investigator-1"]["skill_development_marks"] == []


def test_fog_harbor_draft_keeps_combined_semantics_and_safely_rebases_peer_page(
    client: TestClient,
) -> None:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "测试 Keeper",
            "playtest_group": "combined-skill-check",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    snapshot = _snapshot(client, session_id)
    actor_ids = [item["actor_id"] for item in snapshot["participants"]]
    keeper_id = snapshot["keeper_id"]
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": keeper_id,
            "target_status": "active",
            "expected_state_version": snapshot["state_version"],
        },
        follow_redirects=False,
    )
    assert started.status_code == 303
    for actor_id in actor_ids:
        current = _snapshot(client, session_id)
        current_session = client.app.state.session_service.repository.get(session_id)
        assert current_session is not None
        declared = client.post(
            f"/app/sessions/{session_id}/investigator/{actor_id}/action",
            data={
                "action_text": "我同时观察雾痕并判断证词是否可信。",
                "expected_state_version": current["state_version"],
                "expected_demo_round_token": build_fog_harbor_demo_round_token(
                    current_session
                ),
            },
            follow_redirects=False,
        )
        assert declared.status_code == 303

    service = client.app.state.session_service
    before_check = service.repository.get(session_id)
    assert before_check is not None
    source_action_ids = {
        action.actor_id: action.action_id
        for action in inspect_player_turn(before_check).source_actions
    }
    stale_round_token = build_fog_harbor_demo_round_token(before_check)
    first_prompt = service.request_investigator_combined_skill_check(
        session_id,
        KeeperCombinedSkillCheckPromptRequest(
            operator_id=keeper_id,
            target_actor_id=actor_ids[0],
            source_player_action_id=source_action_ids[actor_ids[0]],
            skill_names=["侦查", "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED,
            expected_state_version=before_check.state_version,
        ),
    )
    second_prompt = service.request_investigator_combined_skill_check(
        session_id,
        KeeperCombinedSkillCheckPromptRequest(
            operator_id=keeper_id,
            target_actor_id=actor_ids[1],
            source_player_action_id=source_action_ids[actor_ids[1]],
            skill_names=["侦查", "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
            expected_state_version=first_prompt.state_version,
        ),
    )
    after_prompts = service.repository.get(session_id)
    assert after_prompts is not None
    stale_version = after_prompts.state_version
    assert build_fog_harbor_demo_round_token(after_prompts) == stale_round_token
    backend = RecordingDiceBackend(40, 90)
    service.dice_execution_backend = backend
    first_check = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_ids[0]}/combined-skill-check",
        data={
            "expected_state_version": stale_version,
            "expected_demo_round_token": stale_round_token,
            "combined_skill_prompt_action_id": (
                first_prompt.combined_skill_prompt_action_id
            ),
        },
        follow_redirects=False,
    )
    assert first_check.status_code == 303
    assert "demo_result=rule-check-recorded" in first_check.headers["location"]

    after_first_check = client.app.state.session_service.repository.get(session_id)
    assert after_first_check is not None
    assert build_fog_harbor_demo_round_token(after_first_check) == stale_round_token
    stale_peer_check = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_ids[1]}/combined-skill-check",
        data={
            "expected_state_version": stale_version,
            "expected_demo_round_token": stale_round_token,
            "combined_skill_prompt_action_id": (
                second_prompt.combined_skill_prompt_action_id
            ),
        },
        follow_redirects=False,
    )
    assert stale_peer_check.status_code == 303
    assert "demo_result=rule-check-recorded" in stale_peer_check.headers["location"]
    assert len(backend.requests) == 2

    current = client.app.state.session_service.repository.get(session_id)
    assert current is not None
    assert build_fog_harbor_demo_round_token(current) == stale_round_token
    duplicate_check = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_ids[1]}/combined-skill-check",
        data={
            "expected_state_version": current.state_version,
            "expected_demo_round_token": stale_round_token,
            "combined_skill_prompt_action_id": (
                second_prompt.combined_skill_prompt_action_id
            ),
        },
        follow_redirects=False,
    )
    assert duplicate_check.status_code == 303
    assert "demo_error=rule-check-already-recorded" in duplicate_check.headers[
        "location"
    ]
    assert len(backend.requests) == 2

    final_session = client.app.state.session_service.repository.get(session_id)
    assert final_session is not None
    prepared = client.post(
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        data={"expected_state_version": final_session.state_version},
        follow_redirects=False,
    )
    assert prepared.status_code == 303
    pending_draft = next(
        draft
        for draft in _snapshot(client, session_id)["draft_actions"]
        if draft["review_status"] == "pending"
    )
    summaries = pending_draft["structured_action"]["rule_check_receipts"]
    assert summaries[0]["combined_skill_check"] is True
    assert summaries[0]["resolution_mode"] == "all_succeed"
    assert summaries[0]["roll_count"] == 1
    assert [item["skill_name"] for item in summaries[0]["skill_results"]] == [
        "侦查",
        "心理学",
    ]
