from __future__ import annotations

from itertools import product
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.demo_play_loop import FOG_HARBOR_SCENARIO_ID
from coc_runner.domain.canonical_state import CanonicalVisibilityScope, FightingManeuverEffectState
from coc_runner.domain.chase import (
    ChaseDifficulty, ChaseDirection, ChaseOutcomeCandidate, ChaseRulesProfile,
    ChaseStatus, resolve_chase_gap_delta,
)
from coc_runner.domain.combat import FightingManeuverEffect, NpcCombatStatus
from coc_runner.domain.chase_escape import validate_escape_chase
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ChaseContext, InvestigatorChaseActionRequest, InvestigatorChaseActionResponse,
    KeeperChaseDecisionRequest, KeeperChaseDecisionResponse, KeeperInvestigatorSceneRequest,
    ParticipantAttendanceState, PendingDamageContext, SessionState, StartChaseRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_npc_combat import _scenario, _reveal_npc, NPC_ID, NPC_SECRET
from tests.test_session_import import KEEPER_ID
from tests.test_supervised_chase_workflow import _fixed_rolls, _roll


EXIT = "scene.safe-exit"


def _prepare(client: TestClient, *, fog_harbor: bool = False) -> str:
    scenario = _scenario()
    if fog_harbor:
        scenario["scenario_id"] = FOG_HARBOR_SCENARIO_ID
    scenario["scenes"].append({
        "scene_id": EXIT, "title": "避风处", "summary": "远离追逐的安静地点。", "revealed": True,
    })
    response = client.post("/sessions/start", json={
        "keeper_name": "Keeper", "keeper_id": KEEPER_ID, "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, 5)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    assert client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active",
    }).status_code == 200
    _reveal_npc(client, sid)
    return sid


def _request(client: TestClient, sid: str, **changes: object) -> StartChaseRequest:
    state = client.app.state.session_service.repository.get(sid)
    return StartChaseRequest.model_validate({
        "operator_id": KEEPER_ID, "expected_state_version": state.state_version,
        "direction": "escape", "quarry_id": NPC_ID, "quarry_movement_rate": 7,
        "pursuer_actor_ids": ["investigator-1", "investigator-2"],
        "starting_lead": 4, "escape_threshold": 10, "max_rounds": 2,
        "obstacle_label": "穿过湿滑的窄桥", **changes,
    })


def _act(client: TestClient, sid: str, actor: str = "investigator-1") -> InvestigatorChaseActionResponse:
    service = client.app.state.session_service
    return service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
        actor_id=actor, skill_name="侦查", expected_state_version=service.repository.get(sid).state_version,
    ))


def _decision(client: TestClient, sid: str, decision: str) -> KeeperChaseDecisionResponse:
    service = client.app.state.session_service
    return service.decide_chase_outcome(sid, KeeperChaseDecisionRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        decision=decision,
    ))


def _view(client: TestClient, sid: str, actor: str) -> dict[str, Any]:
    response = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": actor,
    })
    assert response.status_code == 200
    return response.json()


def test_escape_gap_success_failure_difficulty_and_mov_direction() -> None:
    for outcome, difficulty, human_mov, npc_mov in product(
        list(RollOutcome), list(ChaseDifficulty), (5, 7, 9), (5, 7, 9),
    ):
        pursuit = resolve_chase_gap_delta(
            outcome=outcome, difficulty=difficulty, pursuer_movement_rate=human_mov,
            quarry_movement_rate=npc_mov,
        )
        escape = resolve_chase_gap_delta(
            outcome=outcome, difficulty=difficulty, pursuer_movement_rate=human_mov,
            quarry_movement_rate=npc_mov, direction=ChaseDirection.ESCAPE,
        )
        assert escape.effective_success == pursuit.effective_success
        assert escape.gap_delta == -pursuit.gap_delta
        assert escape.gap_delta >= 0 if escape.effective_success else escape.gap_delta <= 0
    regular = dict(outcome=RollOutcome.SUCCESS, difficulty=ChaseDifficulty.REGULAR,
                   quarry_movement_rate=7, direction=ChaseDirection.ESCAPE)
    assert [resolve_chase_gap_delta(pursuer_movement_rate=mov, **regular).gap_delta
            for mov in (6, 7, 8)] == [0, 1, 2]
    failed = dict(regular, outcome=RollOutcome.FAILURE)
    assert [resolve_chase_gap_delta(pursuer_movement_rate=mov, **failed).gap_delta
            for mov in (6, 7, 8)] == [-2, -1, 0]


def test_old_save_remains_pursuit_and_escape_rejects_positioned(client: TestClient) -> None:
    sid = _prepare(client)
    request = _request(client, sid, direction="pursuit")
    context = client.app.state.session_service.start_chase_context(sid, request).chase_context
    assert "direction" not in context.model_dump(mode="json")
    assert ChaseContext.model_validate_json(context.model_dump_json()).direction == ChaseDirection.PURSUIT
    with pytest.raises(ValidationError, match="只支持房规简化"):
        _request(client, sid, rules_profile=ChaseRulesProfile.POSITIONED_COC7)
    forged = context.model_dump(mode="json")
    forged.update(direction="escape", rules_profile="positioned_coc7")
    with pytest.raises(ValidationError, match="只支持房规简化"):
        ChaseContext.model_validate(forged)


def test_explicit_slower_pursuer_does_not_catch_a_faster_investigator_on_one_failure(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    started = service.start_chase_context(sid, _request(client, sid, starting_lead=1, quarry_movement_rate=7))
    assert started.chase_context.quarry_movement_rate == 7
    assert started.chase_context.pursuers[0].movement_rate == 8
    _fixed_rolls(monkeypatch, iter([_roll(90, RollOutcome.FAILURE)]))
    result = _act(client, sid)
    assert result.gap_after == 1
    assert result.chase_context.status == ChaseStatus.ACTIVE
    assert result.chase_context.outcome_candidate is None


@pytest.mark.parametrize("outcome,lead,candidate,decision,final_label", [
    (RollOutcome.SUCCESS, 9, "escaped", "confirm_escaped", "调查员已脱身"),
    (RollOutcome.FAILURE, 1, "caught", "confirm_caught", "调查员被追上"),
])
def test_escape_boundaries_wait_for_keeper_without_damage_or_teleport(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, outcome: RollOutcome,
    lead: int, candidate: str, decision: str, final_label: str,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    started = service.start_chase_context(sid, _request(client, sid, starting_lead=lead, quarry_movement_rate=8))
    assert started.chase_context.stage_history[0].public_goal == "摆脱追兵"
    _fixed_rolls(monkeypatch, iter([_roll(30 if outcome == RollOutcome.SUCCESS else 90, outcome)]))
    result = _act(client, sid)
    assert result.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert result.chase_context.outcome_candidate.value == candidate
    assert result.authoritative_action.structured_action["chase_direction"] == "escape"
    assert result.authoritative_action.structured_action["keeper_resolution_required"] is True
    with pytest.raises(ValueError):
        _decision(client, sid, "confirm_caught" if candidate == "escaped" else "confirm_escaped")
    waiting = service.repository.get(sid)
    with pytest.raises(ValueError):
        _act(client, sid, "investigator-2")
    assert service.repository.get(sid) == waiting
    final = _decision(client, sid, decision)
    assert final.chase_context.status.value == candidate
    after = service.repository.get(sid)
    assert after.current_scene == before.current_scene and after.investigator_scenes == before.investigator_scenes
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    for actor_id, old_state in before.character_states.items():
        state = after.character_states[actor_id]
        assert (state.current_hit_points, state.current_sanity, state.current_magic_points) == (
            old_state.current_hit_points, old_state.current_sanity, old_state.current_magic_points,
        )
    for page in ("keeper", "investigator/investigator-1"):
        html = client.get(f"/app/sessions/{sid}/{page}").text
        assert final_label in html
        if page != "keeper":
            assert NPC_SECRET not in html
            assert "本场脱身追逐已由 Keeper 结束" in html
            assert "你正在摆脱追兵" not in html
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        restored = resumed.app.state.session_service.repository.get(sid)
        assert restored == after
        SessionState.model_validate_json(restored.model_dump_json())


@pytest.mark.parametrize("decision", ["confirm_caught", "confirm_escaped", "continue", "abort"])
def test_round_limit_is_unresolved_and_keeper_can_rule_or_continue(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, decision: str,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid, max_rounds=1))
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS), _roll(30, RollOutcome.SUCCESS)]))
    _act(client, sid)
    waiting = _act(client, sid, "investigator-2").chase_context
    assert waiting.outcome_candidate == ChaseOutcomeCandidate.UNRESOLVED
    assert waiting.outcome_reason == "round_limit"
    assert waiting.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    html = client.get(f"/app/sessions/{sid}/keeper").text
    assert "结局未定" in html and "裁定调查员已脱身" in html and "裁定调查员被追上" in html
    result = _decision(client, sid, decision)
    context = ChaseContext.model_validate_json(result.chase_context.model_dump_json())
    if decision == "continue":
        assert context.status == ChaseStatus.ACTIVE and context.round_number == 2
        assert context.outcome_candidate is None and context.acted_actor_ids == []
    else:
        assert context.resolved_by_operator_id == KEEPER_ID and context.resolved_at is not None
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid).chase_context == context


@pytest.mark.parametrize("change", ["hidden", "subset", "distant", "absent", "defeated", "zero_hp", "unconscious", "dying", "dead"])
def test_invalid_escape_start_is_atomic(client: TestClient, change: str) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    npc = state.canonical_state.npc_runtime[NPC_ID]
    actor = state.character_states["investigator-1"]
    if change == "hidden":
        npc.known_to_investigators = False
    elif change == "subset":
        npc.visibility_scope = CanonicalVisibilityScope.SHARED_SUBSET
        npc.visible_to = ["investigator-1"]
    elif change == "distant":
        npc.active_scene_id = EXIT
    elif change == "absent":
        npc.present_in_scene = False
    elif change == "defeated":
        npc.combat_status = NpcCombatStatus.DEFEATED
        npc.current_hit_points = 0
    elif change == "zero_hp":
        actor.current_hit_points = 0
    elif change == "unconscious":
        actor.is_unconscious = True
    elif change == "dying":
        actor.is_dying = True
    elif change == "dead":
        actor.death_confirmed = True
    expected = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=expected, reason="test_escape_precondition")
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.start_chase_context(sid, _request(client, sid))
    assert service.repository.get(sid) == before


def test_only_selected_on_site_humans_can_act_and_remote_view_stays_private(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        actor_ids=["investigator-4"], target_scene_id=EXIT,
        reason="独自留在避风处", transition_confirmed=True,
    ))
    service.start_chase_context(sid, _request(client, sid))
    assert _view(client, sid, "investigator-4")["chase_context"] is None
    assert _view(client, sid, "investigator-3")["chase_context"]["direction"] == "escape"
    observer_page = client.get(f"/app/sessions/{sid}/investigator/investigator-3").text
    assert "你只旁观，不会消耗你的行动" in observer_page
    assert "你正在摆脱追兵" not in observer_page
    before = service.repository.get(sid)
    for actor in ("investigator-3", "investigator-4"):
        with pytest.raises(PermissionError):
            _act(client, sid, actor)
    assert service.repository.get(sid) == before
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    result = _act(client, sid)
    event_id = result.authoritative_event.event_id
    assert event_id not in {e["event_id"] for e in _view(client, sid, "investigator-4")["visible_events"]}
    assert event_id in {e["event_id"] for e in _view(client, sid, "investigator-3")["visible_events"]}
    for actor in ("investigator-1", "investigator-3", "investigator-4"):
        view = _view(client, sid, actor)
        assert NPC_SECRET not in str(view)
        assert NPC_SECRET not in client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    assert "独自留在避风处" not in str(_view(client, sid, "investigator-1"))


@pytest.mark.parametrize("fog_harbor", [False, True])
def test_duplicate_and_stale_submission_do_not_roll_or_write_twice(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, fog_harbor: bool,
) -> None:
    sid = _prepare(client, fog_harbor=fog_harbor)
    service = client.app.state.session_service
    request = _request(client, sid)
    service.start_chase_context(sid, request)
    before = service.repository.get(sid)
    with pytest.raises((ValueError, ConflictError)):
        service.start_chase_context(sid, request)
    assert service.repository.get(sid) == before
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    _act(client, sid)
    after = service.repository.get(sid)
    with pytest.raises(ConflictError):
        _act(client, sid)
    with pytest.raises(ConflictError):
        service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
            actor_id="investigator-2", skill_name="侦查", expected_state_version=before.state_version,
        ))
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/chase/action", data={
        "skill_name": "侦查", "expected_state_version": before.state_version,
    })
    assert response.status_code == 409
    assert ("本次追逐检定没有执行" if fog_harbor else "会话状态版本冲突") in response.text
    assert "demo_play_loop_stale_state" not in response.text
    assert service.repository.get(sid) == after


@pytest.mark.parametrize("condition", ["actor_restrained", "actor_prone", "npc_restrained", "npc_prone", "damage", "absent"])
def test_escape_eligibility_is_pure_and_rejects_unresolved_physical_obstacles(
    client: TestClient, condition: str,
) -> None:
    sid = _prepare(client)
    state = client.app.state.session_service.repository.get(sid)
    actor_id = "investigator-1"
    if condition == "damage":
        state.character_states[actor_id].pending_damage_context = PendingDamageContext(
            source_actor_id=NPC_ID, target_actor_id=actor_id, target_display_name="调查员1",
            attack_mode="melee", attack_label="未结算攻击", damage_expression="1d3",
        )
    elif condition == "absent":
        state.participant_attendance[actor_id] = ParticipantAttendanceState(
            actor_id=actor_id, status="absent", absence_reason="暂时离席", updated_by_operator_id=KEEPER_ID,
        )
    else:
        target = (state.canonical_state.npc_runtime[NPC_ID] if condition.startswith("npc_")
                  else state.character_states[actor_id])
        effect = FightingManeuverEffect.RESTRAIN if condition.endswith("restrained") else FightingManeuverEffect.KNOCK_DOWN
        target.fighting_maneuver_effects.append(FightingManeuverEffectState(
            effect_id="test-effect", effect=effect, effect_label="尚未处理的战技状态",
            source_actor_id="investigator-2", source_actor_name="调查员2",
            applied_round=1, applied_at=datetime.now(timezone.utc),
        ))
    before = state.model_dump_json()
    with pytest.raises(ValueError):
        validate_escape_chase(state, actor_ids=[actor_id], opponent_id=NPC_ID)
    assert state.model_dump_json() == before


def test_incapacitated_after_start_cannot_roll_or_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.start_chase_context(sid, _request(client, sid))
    state = service.repository.get(sid)
    state.character_states["investigator-1"].is_unconscious = True
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="test_escape_incapacity")
    _fixed_rolls(monkeypatch, iter([]))
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="失去行动能力"):
        _act(client, sid)
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_one_to_four_humans_finish_a_round_without_automatic_outcome(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, count: int,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    actors = [f"investigator-{i}" for i in range(1, count + 1)]
    service.start_chase_context(sid, _request(
        client, sid, pursuer_actor_ids=actors, starting_lead=10, escape_threshold=20, max_rounds=1,
    ))
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS) for _ in actors]))
    for index, actor in enumerate(actors):
        result = _act(client, sid, actor)
        assert result.chase_context.acted_actor_ids == actors[:index + 1]
        assert result.chase_context.status == (
            ChaseStatus.AWAITING_KEEPER_RESOLUTION if index + 1 == count else ChaseStatus.ACTIVE
        )
    assert result.chase_context.outcome_candidate == ChaseOutcomeCandidate.UNRESOLVED
    assert len(result.chase_context.action_history) == count


def test_investigator_cannot_be_used_as_npc_pursuer_or_authorize_start(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="追兵必须"):
        service.start_chase_context(sid, _request(client, sid, quarry_id="investigator-3"))
    with pytest.raises(PermissionError):
        service.start_chase_context(sid, _request(client, sid, operator_id="investigator-1"))
    assert service.repository.get(sid) == before


def test_browser_start_selects_humans_and_preserves_empty_selection(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "调查员摆脱 NPC 追兵" in page and 'name="chase_actor_investigator-4"' in page
    form = {**_request(client, sid).model_dump(mode="json"), "participant_selection": "explicit"}
    form.pop("pursuer_actor_ids")
    before = service.repository.get(sid)
    empty = client.post(f"/app/sessions/{sid}/keeper/chase/start", data=form)
    assert empty.status_code == 400 and "至少勾选" in empty.text
    assert service.repository.get(sid) == before
    form["chase_actor_investigator-2"] = "true"
    started = client.post(f"/app/sessions/{sid}/keeper/chase/start", data=form)
    assert started.status_code == 200, started.text
    assert "追兵：" in started.text and "摆脱追兵" in started.text
    chase = service.repository.get(sid).chase_context
    assert [actor.actor_id for actor in chase.pursuers] == ["investigator-2"]
    _fixed_rolls(monkeypatch, iter([_roll(30, RollOutcome.SUCCESS)]))
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/chase/action", data={
        "skill_name": "侦查", "expected_state_version": service.repository.get(sid).state_version,
    })
    assert response.status_code == 200, response.text
    assert "成功有助于拉开距离" in response.text
