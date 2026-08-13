from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.combined_skill_check_workflow import (
    pending_combined_skill_check_prompts,
)
from coc_runner.application.demo_play_loop import build_fog_harbor_demo_round_token
from coc_runner.config import Settings
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorCombinedSkillCheckRequest,
    KeeperCombinedSkillCheckPromptCancelRequest,
    KeeperCombinedSkillCheckPromptRequest,
    OpenDevelopmentPhaseRequest,
    PlayerActionRequest,
    RollbackRequest,
    SessionStatus,
    UpdateSessionLifecycleRequest,
    ViewerRole,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_combined_skill_check import (
    RecordingDiceBackend,
    _snapshot,
    _start_session,
)
from tests.test_session_import import KEEPER_ID


def _declare_action(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str = "investigator-1",
    text: str = "我同时观察墨迹，并判断夜班柜员是否刻意误导。",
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
    mode: CombinedSkillCheckResolutionMode = (
        CombinedSkillCheckResolutionMode.ALL_SUCCEED
    ),
    bonus_dice: int = 0,
) -> Any:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    return service.request_investigator_combined_skill_check(
        session_id,
        KeeperCombinedSkillCheckPromptRequest(
            operator_id=KEEPER_ID,
            target_actor_id=actor_id,
            source_player_action_id=source_action_id,
            skill_names=["侦查", "心理学"],
            resolution_mode=mode,
            bonus_dice=bonus_dice,
            expected_state_version=session.state_version,
        ),
    )


def test_keeper_prompt_is_private_persistent_and_has_no_effect(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_action(client, session_id)
    before = _snapshot(client, session_id)

    initial_player_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    assert "当前没有 Keeper 发起的组合技能检定" in initial_player_html
    assert 'name="skill_name_1"' not in initial_player_html
    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "发起组合技能检定" in keeper_html
    assert "我同时观察墨迹" in keeper_html
    assert 'name="skill_name_1"' in keeper_html

    response = _request_prompt(client, session_id, source_action_id)
    prompt = response.authoritative_action
    after = _snapshot(client, session_id)

    assert prompt.visibility_scope.value == "investigator_private"
    assert prompt.visible_to == ["investigator-1"]
    assert prompt.effects.model_dump(mode="json") == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }
    assert prompt.applied_effects == []
    assert after["character_states"] == before["character_states"]
    assert prompt.structured_action["source_player_action_id"] == source_action_id
    assert prompt.structured_action["player_parameters_locked"] is True
    assert prompt.structured_action["single_roll_required"] is True
    assert prompt.structured_action["skill_results"] == [
        {"skill_name": "侦查", "skill_value": 60},
        {"skill_name": "心理学", "skill_value": 50},
    ]
    assert after["audit_log"][-1]["details"]["control_type"] == (
        "combined_skill_prompt_created"
    )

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
        item.action_id for item in target_view.visible_authoritative_actions
    }
    assert prompt.action_id not in {
        item.action_id for item in peer_view.visible_authoritative_actions
    }
    target_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    ).text
    assert "Keeper 锁定技能" in target_html
    assert f'value="{prompt.action_id}"' in target_html
    assert 'name="resolution_mode"' not in target_html
    assert prompt.action_id not in peer_html


def test_prompt_execution_uses_locked_parameters_once_and_rejects_replay(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(
        client,
        session_id,
        source_action_id,
        bonus_dice=1,
    ).authoritative_action
    backend = RecordingDiceBackend(45)
    service = client.app.state.session_service
    service.dice_execution_backend = backend
    current = _snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/combined-skill-check",
        data={
            "combined_skill_prompt_action_id": prompt.action_id,
            "expected_state_version": current["state_version"],
            # These values are malicious noise and must be ignored by the route.
            "skill_name_1": "克苏鲁神话",
            "skill_name_2": "信用评级",
            "resolution_mode": "any_success",
            "dice_modifier": "penalty_2",
            "keeper_instruction_confirmed": "true",
        },
    )

    assert response.status_code == 200, response.text
    assert len(backend.requests) == 1
    assert backend.requests[0].target_value == 50
    assert backend.requests[0].bonus_dice == 1
    assert backend.requests[0].penalty_dice == 0
    snapshot = _snapshot(client, session_id)
    receipt = next(
        action
        for action in snapshot["authoritative_actions"]
        if action["structured_action"].get("combined_skill_prompt_action_id")
        == prompt.action_id
    )
    structured = receipt["structured_action"]
    assert structured["resolution_mode"] == "all_succeed"
    assert structured["keeper_instruction_source"] == "persisted_keeper_prompt"
    assert structured["keeper_mode_reported_by_investigator"] is False
    assert structured["player_parameters_locked"] is True
    assert structured["roll_count"] == 1
    assert [item["skill_name"] for item in structured["skill_results"]] == [
        "侦查",
        "心理学",
    ]
    assert pending_combined_skill_check_prompts(
        service.repository.get(session_id).authoritative_actions
    ) == ()

    with pytest.raises(ConflictError, match="already_closed|已经执行"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                combined_skill_prompt_action_id=prompt.action_id,
                expected_state_version=snapshot["state_version"],
            ),
        )
    assert len(backend.requests) == 1

    with pytest.raises(ValidationError, match="cannot override"):
        InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1",
            combined_skill_prompt_action_id=prompt.action_id,
            skill_names=["侦查", "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
        )


def test_web_route_rejects_direct_parameters_without_keeper_prompt(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    _declare_action(client, session_id)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(35)
    service.dice_execution_backend = backend
    before = _snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/combined-skill-check",
        data={
            "expected_state_version": before["state_version"],
            "skill_name_1": "侦查",
            "skill_name_2": "心理学",
            "resolution_mode": "any_success",
            "dice_modifier": "normal",
            "keeper_instruction_confirmed": "true",
        },
    )

    assert response.status_code == 400
    assert backend.requests == []
    after = _snapshot(client, session_id)
    assert after["state_version"] == before["state_version"]
    assert after["authoritative_actions"] == before["authoritative_actions"]


def test_wrong_actor_cancel_and_duplicate_prompt_fail_before_roll(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id).authoritative_action
    service = client.app.state.session_service
    backend = RecordingDiceBackend(30)
    service.dice_execution_backend = backend
    current = _snapshot(client, session_id)

    with pytest.raises(PermissionError, match="不属于当前调查员"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-2",
                combined_skill_prompt_action_id=prompt.action_id,
                expected_state_version=current["state_version"],
            ),
        )
    with pytest.raises(ConflictError, match="已有一条待执行"):
        _request_prompt(client, session_id, source_action_id)
    assert backend.requests == []

    cancelled = service.cancel_investigator_combined_skill_check(
        session_id,
        prompt.action_id,
        KeeperCombinedSkillCheckPromptCancelRequest(
            operator_id=KEEPER_ID,
            expected_state_version=current["state_version"],
        ),
    )
    assert cancelled.authoritative_action.effects.model_dump(mode="json") == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }
    assert pending_combined_skill_check_prompts(
        service.repository.get(session_id).authoritative_actions
    ) == ()

    after_cancel = _snapshot(client, session_id)
    with pytest.raises(ConflictError, match="already_closed|已经执行"):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                combined_skill_prompt_action_id=prompt.action_id,
                expected_state_version=after_cancel["state_version"],
            ),
        )
    assert backend.requests == []


def test_prompt_survives_restart_and_rolls_back_cleanly(client: TestClient) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    before_prompt = _snapshot(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id).authoritative_action
    db_url = client.app.state.settings.db_url

    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        session = restarted.app.state.session_service.repository.get(session_id)
        assert session is not None
        assert [
            item.action_id
            for item in pending_combined_skill_check_prompts(
                session.authoritative_actions
            )
        ] == [prompt.action_id]
        html = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-1"
        ).text
        assert prompt.action_id in html
        assert "Keeper 锁定技能" in html

    client.app.state.session_service.rollback_session(
        session_id,
        RollbackRequest(target_version=before_prompt["state_version"]),
    )
    rolled_back = client.app.state.session_service.repository.get(session_id)
    assert rolled_back is not None
    assert pending_combined_skill_check_prompts(
        rolled_back.authoritative_actions
    ) == ()
    assert all(
        action.action_id != prompt.action_id
        for action in rolled_back.authoritative_actions
    )


def test_prompt_blocks_development_and_closed_source_does_not_reroll(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id).authoritative_action
    service = client.app.state.session_service
    backend = RecordingDiceBackend(40)
    service.dice_execution_backend = backend
    current = service.repository.get(session_id)
    assert current is not None

    service.perform_investigator_combined_skill_check(
        session_id,
        InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1",
            skill_names=["侦查", "心理学"],
            resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
            keeper_instruction_confirmed=True,
            expected_state_version=current.state_version,
            source_player_action_id=source_action_id,
        ),
    )
    after_receipt = service.repository.get(session_id)
    assert after_receipt is not None
    with pytest.raises(ConflictError):
        service.perform_investigator_combined_skill_check(
            session_id,
            InvestigatorCombinedSkillCheckRequest(
                actor_id="investigator-1",
                combined_skill_prompt_action_id=prompt.action_id,
                expected_state_version=after_receipt.state_version,
            ),
        )
    assert len(backend.requests) == 1

    # Roll back the unrelated receipt so the pending prompt remains, then pause.
    service.rollback_session(
        session_id,
        RollbackRequest(target_version=prompt.structured_action["requested_at_state_version"]),
    )
    paused_source = service.repository.get(session_id)
    assert paused_source is not None
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.PAUSED,
            expected_state_version=paused_source.state_version,
        ),
    )
    paused = service.repository.get(session_id)
    assert paused is not None
    with pytest.raises(ValueError, match="组合技能检定"):
        service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=KEEPER_ID,
                interval_label="章节结束",
                interval_confirmed=True,
                expected_state_version=paused.state_version,
            ),
        )


@pytest.mark.parametrize(
    ("operator_id", "source_action_id"),
    [
        ("not-the-keeper", "valid"),
        (KEEPER_ID, "missing-action"),
    ],
)
def test_invalid_keeper_prompt_requests_are_atomic(
    client: TestClient,
    operator_id: str,
    source_action_id: str,
) -> None:
    session_id = _start_session(client)
    real_source_action_id = _declare_action(client, session_id)
    service = client.app.state.session_service
    before = _snapshot(client, session_id)
    source_id = (
        real_source_action_id if source_action_id == "valid" else source_action_id
    )

    with pytest.raises((PermissionError, ValueError)):
        service.request_investigator_combined_skill_check(
            session_id,
            KeeperCombinedSkillCheckPromptRequest(
                operator_id=operator_id,
                target_actor_id="investigator-1",
                source_player_action_id=source_id,
                skill_names=["侦查", "心理学"],
                resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
                expected_state_version=before["state_version"],
            ),
        )
    after = _snapshot(client, session_id)
    assert after["state_version"] == before["state_version"]
    assert after["authoritative_actions"] == before["authoritative_actions"]


def test_fog_harbor_prompt_lifecycle_rebases_peer_safe_forms(
    client: TestClient,
) -> None:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "组合检定 Keeper",
            "playtest_group": "combined-prompt-rebase",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    service = client.app.state.session_service
    initial = service.repository.get(session_id)
    assert initial is not None
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=initial.keeper_id,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=initial.state_version,
        ),
    )
    actor_ids = [
        participant.actor_id
        for participant in service.repository.get(session_id).participants
    ]
    source_ids = [
        _declare_action(
            client,
            session_id,
            actor_id=actor_id,
            text=f"{actor_id} 同时核对脚印与证词。",
        )
        for actor_id in actor_ids
    ]
    before_prompts = service.repository.get(session_id)
    assert before_prompts is not None
    round_token = build_fog_harbor_demo_round_token(before_prompts)

    first_prompt = _request_prompt(
        client,
        session_id,
        source_ids[0],
        actor_id=actor_ids[0],
    )
    stale_prompt_version = first_prompt.state_version
    second_prompt = _request_prompt(
        client,
        session_id,
        source_ids[1],
        actor_id=actor_ids[1],
        mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
    )
    after_prompts = service.repository.get(session_id)
    assert after_prompts is not None
    assert build_fog_harbor_demo_round_token(after_prompts) == round_token

    backend = RecordingDiceBackend(45)
    service.dice_execution_backend = backend
    result = service.perform_investigator_combined_skill_check(
        session_id,
        InvestigatorCombinedSkillCheckRequest(
            actor_id=actor_ids[0],
            combined_skill_prompt_action_id=(
                first_prompt.combined_skill_prompt_action_id
            ),
            expected_state_version=stale_prompt_version,
        ),
    )
    assert result.player_parameters_locked is True
    assert len(backend.requests) == 1
    after_resolution = service.repository.get(session_id)
    assert after_resolution is not None
    assert build_fog_harbor_demo_round_token(after_resolution) == round_token

    service.cancel_investigator_combined_skill_check(
        session_id,
        second_prompt.combined_skill_prompt_action_id,
        KeeperCombinedSkillCheckPromptCancelRequest(
            operator_id=initial.keeper_id,
            expected_state_version=after_resolution.state_version,
        ),
    )
    after_cancel = service.repository.get(session_id)
    assert after_cancel is not None
    assert build_fog_harbor_demo_round_token(after_cancel) == round_token
