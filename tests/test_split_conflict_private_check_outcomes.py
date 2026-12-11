from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.application.scenario_resolution import collect_scenario_resolution_runtime_blockers
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest, KeeperCheckPromptRequest, KeeperCombinedSkillCheckPromptRequest,
    KeeperOpposedCheckPromptRequest, StartChaseRequest, StartCombatContextRequest, VisibilityScope,
)
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_schedule import state
from tests.test_authored_split_group_decisions import SEATS, assert_only_front_advanced, payload, send
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import move
from tests.test_keeper_supervised_clue_discovery_resolution import _use_rolls
from tests.test_supervised_pushed_check_workflow import _decide_push, _request_push
from tests.test_supervised_san_check_workflow import _request_san_check
from tests.test_web_session_role_access import _network_client


PRIVATE_STIMULUS = "只有另一组见到的逆光影子"


def split(client: TestClient) -> tuple[str, list[str]]:
    sid = start(client, data=payload(), count=4)
    for actor in SEATS[2:]:
        move(client, state(client, sid), actor, 1)
    sources = [submit_choice(client, sid, actor, "在仓库核实接应通道。") for actor in SEATS[2:]]
    return sid, sources


def start_conflict(client: TestClient, sid: str, conflict: str) -> None:
    old = state(client, sid)
    controls = dict(operator_id=old.keeper_id, expected_state_version=old.state_version)
    service = client.app.state.session_service
    if conflict == "combat":
        service.start_combat_context(sid, StartCombatContextRequest(**controls))
    else:
        service.start_chase_context(sid, StartChaseRequest(
            **controls, quarry_id=SEATS[0], pursuer_actor_ids=[SEATS[1]], quarry_movement_rate=7,
        ))


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_other_group_confirms_their_result_without_executing_private_san(client: TestClient, conflict: str) -> None:
    sid, sources = split(client)
    start_conflict(client, sid, conflict)
    prompt = _request_san_check(client, sid, state(client, sid).keeper_id, SEATS[0], source_label=PRIVATE_STIMULUS,
                                success_loss="0", failure_loss="0")
    before = state(client, sid)
    assert "异地且仅针对一人的私密检定可继续等候" in client.get(f"/app/sessions/{sid}/keeper").text
    response = send(client, before, 1, sources, SEATS[2:])
    assert response.status_code == 201, response.text
    after = state(client, sid)
    assert_only_front_advanced(before, after)
    assert after.combat_context == before.combat_context and after.chase_context == before.chase_context
    assert pending_san_check_prompts(after.authoritative_actions) == pending_san_check_prompts(before.authoritative_actions)
    assert not set(sources).intersection(inspect_player_turn(after).source_action_ids)
    ending = conclude(client, after, override_confirmed=True, override_reason="不能拿异地结果跳过局末待办。")
    assert ending.status_code == 409 and "pending_san_check" in ending.text
    assert state(client, sid) == after
    with _network_client(client.app) as peer:
        _join(peer, SEATS[2], sid)
        page = peer.get(f"/app/sessions/{sid}/investigator/{SEATS[2]}")
        assert page.status_code == 200 and PRIVATE_STIMULUS not in page.text
    rolled = client.post(f"/app/sessions/{sid}/investigator/{SEATS[0]}/san-check", data={
        "san_check_prompt_action_id": prompt["action_id"], "expected_state_version": after.state_version,
    }, follow_redirects=False)
    assert rolled.status_code == 303 and "san-check-resolved" in rolled.headers["location"]
    assert not pending_san_check_prompts(state(client, sid).authoritative_actions)


def open_check(client: TestClient, sid: str, actor: str, source: str, kind: str) -> str:
    current = state(client, sid)
    request = dict(operator_id=current.keeper_id, expected_state_version=current.state_version,
                   target_actor_id=actor, source_player_action_id=source)
    service = client.app.state.session_service
    if kind == "ordinary":
        service.request_investigator_check(sid, KeeperCheckPromptRequest(
            **request, check_kind="attribute", check_name="strength", difficulty="hard",
        ))
        return "待执行检定"
    if kind == "combined":
        service.request_investigator_combined_skill_check(sid, KeeperCombinedSkillCheckPromptRequest(
            **request, skill_names=["侦查", "心理学"], resolution_mode="all_succeed",
        ))
        return "pending_combined_skill_check"
    if kind == "opposed":
        service.request_investigator_opposed_check_prompt(sid, KeeperOpposedCheckPromptRequest(
            **request, actor_check_kind="attribute", actor_check_name="strength", opponent_label="抵住的门",
            opponent_goal="保持门的原位", opponent_target_value=40,
        ))
        return "pending_opposed_check"
    _use_rolls(client, [95])
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=actor, source_player_action_id=source, expected_state_version=current.state_version, skill_name="侦查",
    )).authoritative_action
    push = _request_push(client, sid, actor, receipt.model_dump(mode="json"))
    if kind == "authorized_push":
        decided = _decide_push(client, sid, current.keeper_id, push)
        assert decided.status_code == 303
    return "open_push_check"


@pytest.mark.parametrize("workflow", ["ordinary", "combined", "opposed", "push", "authorized_push"])
@pytest.mark.parametrize("elsewhere", [True, False])
def test_only_proven_remote_check_workflows_are_independent(client: TestClient, workflow: str, elsewhere: bool) -> None:
    sid, sources = split(client)
    actor = SEATS[0] if elsewhere else SEATS[2]
    source = submit_choice(client, sid, actor, "我要先核对实际风险。") if elsewhere else sources[0]
    blocker = open_check(client, sid, actor, source, workflow)
    start_conflict(client, sid, "combat")
    before = state(client, sid)
    if workflow != "ordinary":
        assert blocker in collect_scenario_resolution_runtime_blockers(before)
    response = send(client, before, 1, sources, SEATS[2:])
    after = state(client, sid)
    if not elsewhere:
        assert response.status_code == 409 and blocker in response.text
        assert after == before
        return
    assert response.status_code == 201, response.text
    if workflow == "ordinary":
        assert len(pending_check_prompts(before)) == 1
        assert pending_check_prompts(after) == pending_check_prompts(before)
    else:
        assert blocker in collect_scenario_resolution_runtime_blockers(after)
    assert source in inspect_player_turn(after).source_action_ids
    assert_only_front_advanced(before, after)
    assert after.combat_context == before.combat_context


def test_local_ordinary_check_can_be_rolled_then_used_without_waiting_for_other_group(client: TestClient) -> None:
    sid, sources = split(client)
    start_conflict(client, sid, "chase")
    before = state(client, sid)
    _request_san_check(client, sid, before.keeper_id, SEATS[0], source_label=PRIVATE_STIMULUS)
    open_check(client, sid, SEATS[2], sources[0], "ordinary")
    pending = state(client, sid)
    assert send(client, pending, 1, sources, SEATS[2:]).status_code == 409
    request, = pending_check_prompts(pending)
    _use_rolls(client, [8])
    checked = client.post(f"/app/sessions/{sid}/investigator/{SEATS[2]}/requested-check", data={
        "check_prompt_action_id": request.action_id, "expected_state_version": pending.state_version,
    }, follow_redirects=False)
    assert checked.status_code == 303 and "rule-check-recorded" in checked.headers["location"]
    evidence = state(client, sid)
    assert evidence.chase_context == pending.chase_context
    assert send(client, evidence, 1, sources, SEATS[2:]).status_code == 201


@pytest.mark.parametrize("scope", ["same_scene", "ambiguous_audience"])
def test_unscoped_or_local_san_still_blocks_confirmation(client: TestClient, scope: str) -> None:
    sid, sources = split(client)
    start_conflict(client, sid, "combat")
    target = SEATS[2] if scope == "same_scene" else SEATS[0]
    _request_san_check(client, sid, state(client, sid).keeper_id, target, source_label=PRIVATE_STIMULUS)
    before = state(client, sid)
    if scope == "ambiguous_audience":
        prompt, = pending_san_check_prompts(before.authoritative_actions)
        prompt.visibility_scope = VisibilityScope.SHARED_SUBSET
        prompt.visible_to = [target, SEATS[2]]
        before.state_version += 1
        client.app.state.session_service.repository.save(before, expected_version=before.state_version - 1,
                                                         reason="synthetic_unscoped_check")
        before = state(client, sid)
    blocked = send(client, before, 1, sources, SEATS[2:])
    assert blocked.status_code == 409 and "pending_san_check" in blocked.text
    assert state(client, sid) == before
