from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import (
    BeatConsequence, EndCombatContextRequest, GrantPrivateNoteConsequence, KeeperChaseDecisionRequest,
    SessionState, SessionStatus, StartChaseRequest, StartCombatContextRequest,
)
from coc_runner.main import create_app
from tests.test_authored_keeper_outcome import NOTE, RESULT_TEXT, TITLE, record, start
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source
from tests.test_keeper_timed_plot import move

CONFLICT = {"combat": "战斗还没结束", "chase": "追逐还没结束"}


def prepare(client: TestClient, conflict: str) -> SessionState:
    session_id = start(client).session_id
    discover_clue(client, session_id)
    for number in (2, 4):
        move(client, state(client, session_id), f"investigator-{number}", 1)
    for number in (2, 4):
        _submit(client, session_id, f"investigator-{number}", "我检查仓库的救援已经完成。")
    current = state(client, session_id)
    service = client.app.state.session_service
    if conflict == "combat":
        service.start_combat_context(session_id, StartCombatContextRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
        ))
    else:
        service.start_chase_context(session_id, StartChaseRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
            quarry_id="investigator-1", pursuer_actor_ids=["investigator-3"], quarry_movement_rate=7,
        ))
    return state(client, session_id)


def selected_sources(client: TestClient, session_id: str) -> list[str]:
    return [_source(client, session_id, f"investigator-{number}") for number in (2, 4)]


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_other_group_can_confirm_their_result_without_advancing_conflict(client: TestClient, conflict: str) -> None:
    before = prepare(client, conflict)
    sid = before.session_id
    sources = selected_sources(client, sid)
    keeper_page = client.get(f"/app/sessions/{sid}/keeper").text
    outcome_id = before.scenario.conclusions[0].required_completed_beat_ids[0]
    assert f'<option value="{outcome_id}">' in keeper_page

    result = client.post(f"/app/sessions/{sid}/keeper/narration", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "narration_text": RESULT_TEXT, "narration_confirmed": "true", "visibility_scope": "shared_subset",
        "narration_recipient__investigator-2": "true", "narration_recipient__investigator-4": "true",
        "confirmed_beat_id": outcome_id, "beat_outcome_confirmed": "true",
        **{f"resolve_player_action__{source}": "true" for source in sources},
    }, follow_redirects=False)
    assert result.status_code == 303 and "keeper-narration-recorded" in result.headers["location"], result.text
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    for field in ("combat_context", "chase_context", "current_scene", "investigator_scenes", "character_states", "scenario_pressure_clock"):
        assert getattr(after, field) == getattr(before, field), field
    assert after.canonical_state is not None and before.canonical_state is not None
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert outcome_id in after.progress_state.completed_beats
    assert not (set(sources) & set(inspect_player_turn(after).source_action_ids))
    assert after.authoritative_actions[-1].visible_to == ["investigator-2", "investigator-4"]

    assert record(client, before, source_player_action_ids=sources).status_code == 409
    final = conclude(client, after, index=1)
    assert final.status_code == 409 and CONFLICT[conflict] in final.text
    assert state(client, sid) == after
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert state(restarted, sid) == after
        for number in range(1, 5):
            page = restarted.get(f"/app/sessions/{sid}/investigator/investigator-{number}/recap").text
            assert (RESULT_TEXT in page) is (number in (2, 4))
            assert TITLE not in page and NOTE not in page
        service = restarted.app.state.session_service
        if conflict == "combat":
            service.end_combat_context(sid, EndCombatContextRequest(
                operator_id=after.keeper_id, expected_state_version=after.state_version, end_reason="deescalated",
            ))
        else:
            service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(
                operator_id=after.keeper_id, expected_state_version=after.state_version, decision="abort",
            ))
        second = record(restarted, state(restarted, sid), index=1, narration_text="仓库组也核实了现场信号。")
        assert second.status_code == 201, second.text
        completed = conclude(restarted, state(restarted, sid))
        assert completed.status_code == 201, completed.text
        assert state(restarted, sid).status == SessionStatus.COMPLETED


@pytest.mark.parametrize("conflict", ["combat", "chase"])
@pytest.mark.parametrize("changes", [
    {"visibility_scope": "public", "recipient_actor_ids": [], "audience_expansion_confirmed": True},
    {"visibility_scope": "shared_subset", "recipient_actor_ids": ["investigator-1", "investigator-2", "investigator-4"],
     "audience_expansion_confirmed": True},
])
def test_cannot_enlarge_the_audience_during_a_conflict(
    client: TestClient, conflict: str, changes: dict[str, Any],
) -> None:
    before = prepare(client, conflict)
    result = record(client, before, source_player_action_ids=selected_sources(client, before.session_id), **changes)
    assert result.status_code == 409 and CONFLICT[conflict] in result.text
    assert state(client, before.session_id) == before


@pytest.mark.parametrize("case", ["legacy", "inconsistent", "same_scene", "extra_effect"])
def test_parallel_result_is_rejected_without_verified_separation_or_with_additional_effects(
    client: TestClient, case: str,
) -> None:
    session = prepare(client, "combat")
    sid = session.session_id
    current_version = session.state_version
    changes: dict[str, Any] = {"source_player_action_ids": selected_sources(client, sid)}
    target = next(beat for beat in session.scenario.beats
                  if beat.beat_id == session.scenario.conclusions[0].required_completed_beat_ids[0])
    assert session.combat_context is not None and target.keeper_outcome is not None
    if case == "legacy":
        session.combat_context.observer_actor_ids = None
    elif case == "inconsistent":
        session.investigator_scenes["investigator-1"] = session.current_scene.model_copy(
            update={"scene_id": session.scenario.scenes[2].scene_id},
        )
    elif case == "same_scene":
        target.keeper_outcome.scene_id = session.current_scene.scene_id
        changes = {"recipient_actor_ids": ["investigator-1", "investigator-3"]}
    else:
        target.consequences.append(BeatConsequence(grant_private_notes=[
            GrantPrivateNoteConsequence(actor_id="investigator-1", note="不应在异地结果中保存的附带效果。"),
        ]))
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=current_version, reason="qa_conflict")
    before = state(client, sid)
    attempted = record(client, before, **changes)
    expected = "别处的战斗或追逐还没结束" if case == "extra_effect" else "战斗还没结束"
    assert attempted.status_code == 409 and expected in attempted.text
    assert state(client, sid) == before
