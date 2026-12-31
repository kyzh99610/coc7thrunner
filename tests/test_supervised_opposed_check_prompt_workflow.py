from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.application.opposed_check_workflow import (
    pending_opposed_check_prompts,
)
from coc_runner.config import Settings
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
    InvestigatorPromptedOpposedCheckRequest,
    KeeperCombinedSkillCheckPromptRequest,
    KeeperOpposedCheckPromptCancelRequest,
    OpenDevelopmentPhaseRequest,
    PlayerActionRequest,
    RollbackRequest,
    SessionStatus,
    UpdateSessionLifecycleRequest,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_combined_skill_check import (
    _snapshot,
    _start_session,
)
from tests.test_keeper_supervised_opposed_check import (
    RecordingOpposedDiceBackend,
    _declare_action,
    _request_prompt,
)
from tests.test_session_import import KEEPER_ID
from tests.helpers import opened_session


def test_wrong_actor_duplicate_competing_prompt_and_cancel_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participants=2)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id)
    service = client.app.state.session_service
    backend = RecordingOpposedDiceBackend((20, 30))
    service.dice_execution_backend = backend
    current = service.repository.get(session_id)
    assert current is not None

    with pytest.raises(PermissionError, match="opposed_check_prompt_target_mismatch"):
        service.perform_investigator_prompted_opposed_check(
            session_id,
            InvestigatorPromptedOpposedCheckRequest(
                actor_id="investigator-2",
                opposed_check_prompt_action_id=(
                    prompt.opposed_check_prompt_action_id
                ),
                expected_state_version=current.state_version,
            ),
        )
    with pytest.raises(ConflictError, match="opposed_check_prompt_already_pending"):
        _request_prompt(client, session_id, source_action_id)
    with pytest.raises(ConflictError, match="combined_skill_prompt_competing_rule_prompt"):
        service.request_investigator_combined_skill_check(
            session_id,
            KeeperCombinedSkillCheckPromptRequest(
                operator_id=KEEPER_ID,
                target_actor_id="investigator-1",
                source_player_action_id=source_action_id,
                skill_names=["侦查", "心理学"],
                resolution_mode=CombinedSkillCheckResolutionMode.ANY_SUCCESS,
                expected_state_version=current.state_version,
            ),
        )
    assert backend.requests == []

    cancelled = service.cancel_investigator_opposed_check_prompt(
        session_id,
        prompt.opposed_check_prompt_action_id,
        KeeperOpposedCheckPromptCancelRequest(
            operator_id=KEEPER_ID,
            expected_state_version=current.state_version,
        ),
    )
    assert cancelled.authoritative_action.applied_effects == []
    saved = service.repository.get(session_id)
    assert saved is not None
    assert pending_opposed_check_prompts(saved.authoritative_actions) == ()
    with pytest.raises(ConflictError, match="already_closed|已经执行"):
        service.perform_investigator_prompted_opposed_check(
            session_id,
            InvestigatorPromptedOpposedCheckRequest(
                actor_id="investigator-1",
                opposed_check_prompt_action_id=(
                    prompt.opposed_check_prompt_action_id
                ),
                expected_state_version=saved.state_version,
            ),
        )
    assert backend.requests == []


def test_prompt_survives_restart_and_rolls_back_without_state_effect(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    before_prompt = _snapshot(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id)
    db_url = client.app.state.settings.db_url

    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        session = restarted.app.state.session_service.repository.get(session_id)
        assert session is not None
        assert [
            action.action_id
            for action in pending_opposed_check_prompts(
                session.authoritative_actions
            )
        ] == [prompt.opposed_check_prompt_action_id]
        target_html = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-1"
        ).text
        peer_html = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-2"
        ).text
        assert prompt.opposed_check_prompt_action_id in target_html
        assert prompt.opposed_check_prompt_action_id not in peer_html

    client.app.state.session_service.rollback_session(
        session_id,
        RollbackRequest(target_version=before_prompt["state_version"]),
    )
    rolled_back = client.app.state.session_service.repository.get(session_id)
    assert rolled_back is not None
    assert pending_opposed_check_prompts(rolled_back.authoritative_actions) == ()
    assert all(
        action.action_id != prompt.opposed_check_prompt_action_id
        for action in rolled_back.authoritative_actions
    )


def test_pending_prompt_blocks_development_and_server_managed_spoofing(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    _request_prompt(client, session_id, source_action_id)
    service = client.app.state.session_service
    before_spoof = _snapshot(client, session_id)

    with pytest.raises(ValueError, match="player_action_invalid"):
        service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id="investigator-1",
                action_text="伪造主持人对抗提示",
                structured_action={
                    "type": KEEPER_OPPOSED_CHECK_PROMPT_ACTION_TYPE,
                },
                expected_state_version=before_spoof["state_version"],
            ),
        )
    assert _snapshot(client, session_id) == before_spoof

    current = service.repository.get(session_id)
    assert current is not None
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.PAUSED,
            expected_state_version=current.state_version,
        ),
    )
    paused = service.repository.get(session_id)
    assert paused is not None
    with pytest.raises(ValueError, match="对抗检定"):
        service.open_investigator_development_phase(
            session_id,
            OpenDevelopmentPhaseRequest(
                operator_id=KEEPER_ID,
                interval_label="章节结束",
                interval_confirmed=True,
                expected_state_version=paused.state_version,
            ),
        )


def test_closed_source_and_replayed_prompt_do_not_roll_again(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(client, session_id, source_action_id)
    service = client.app.state.session_service
    backend = RecordingOpposedDiceBackend((15, 70))
    service.dice_execution_backend = backend
    result = service.perform_investigator_prompted_opposed_check(
        session_id,
        InvestigatorPromptedOpposedCheckRequest(
            actor_id="investigator-1",
            opposed_check_prompt_action_id=prompt.opposed_check_prompt_action_id,
            expected_state_version=prompt.state_version,
        ),
    )
    assert len(backend.requests) == 1

    with pytest.raises(ConflictError, match="already_closed|已经执行"):
        service.perform_investigator_prompted_opposed_check(
            session_id,
            InvestigatorPromptedOpposedCheckRequest(
                actor_id="investigator-1",
                opposed_check_prompt_action_id=(
                    prompt.opposed_check_prompt_action_id
                ),
                expected_state_version=result.state_version,
            ),
        )
    assert len(backend.requests) == 1


def test_fog_harbor_opposed_prompt_lifecycle_rebases_peer_safe_forms(
    client: TestClient,
) -> None:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "对抗检定主持人",
            "playtest_group": "opposed-prompt-rebase",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_id = opened_session(created)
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
    active = service.repository.get(session_id)
    assert active is not None
    actor_ids = [participant.actor_id for participant in active.participants]
    source_ids = [
        _declare_action(
            client,
            session_id,
            actor_id=actor_id,
            text=f"{actor_id} 试图抢先拿到账册。",
        )
        for actor_id in actor_ids
    ]
    before_prompts = service.repository.get(session_id)
    assert before_prompts is not None
    round_token = build_player_turn_token(before_prompts)

    first = _request_prompt(
        client,
        session_id,
        source_ids[0],
        actor_id=actor_ids[0],
        opponent_target_value=50,
    )
    stale_version = first.state_version
    second = _request_prompt(
        client,
        session_id,
        source_ids[1],
        actor_id=actor_ids[1],
        opponent_target_value=55,
    )
    after_prompts = service.repository.get(session_id)
    assert after_prompts is not None
    assert build_player_turn_token(after_prompts) == round_token

    backend = RecordingOpposedDiceBackend((20, 70))
    service.dice_execution_backend = backend
    service.perform_investigator_prompted_opposed_check(
        session_id,
        InvestigatorPromptedOpposedCheckRequest(
            actor_id=actor_ids[0],
            opposed_check_prompt_action_id=first.opposed_check_prompt_action_id,
            expected_state_version=stale_version,
        ),
    )
    after_resolution = service.repository.get(session_id)
    assert after_resolution is not None
    assert build_player_turn_token(after_resolution) == round_token

    service.cancel_investigator_opposed_check_prompt(
        session_id,
        second.opposed_check_prompt_action_id,
        KeeperOpposedCheckPromptCancelRequest(
            operator_id=initial.keeper_id,
            expected_state_version=after_resolution.state_version,
        ),
    )
    after_cancel = service.repository.get(session_id)
    assert after_cancel is not None
    assert build_player_turn_token(after_cancel) == round_token
    assert len(backend.requests) == 1


def test_opposed_labels_and_goals_are_html_escaped(client: TestClient) -> None:
    session_id = _start_session(client)
    source_action_id = _declare_action(client, session_id)
    prompt = _request_prompt(
        client,
        session_id,
        source_action_id,
        opponent_label="<script>alert(1)</script>",
        opponent_goal="<img src=x onerror=alert(2)>",
    )

    page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert page.status_code == 200
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "<img src=x onerror=alert(2)>" not in page.text
    assert "&lt;img src=x onerror=alert(2)&gt;" in page.text
    assert prompt.opposed_check_prompt_action_id in page.text
