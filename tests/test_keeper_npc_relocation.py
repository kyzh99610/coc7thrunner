from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ChaseContext, ChasePursuerState, CombatContext, KeeperInvestigatorSceneRequest, KeeperNpcRelocationRequest,
    ParticipantAttendanceState, PendingDamageContext, PlayerActionRequest, SessionState, SessionStatus,
)
from coc_runner.domain.npc_scene_travel import plan_npc_relocation
from coc_runner.main import create_app

from tests.test_keeper_npc_scene_travel import (
    KEEPER_ID, NPC, OTHER, SECRET, PUBLIC_START_ID, PUBLIC_ARCHIVE_ID, _setup, _state, _view,
)
from tests.test_keeper_supervised_scene_transition import PRIVATE_VAULT_ID, PRIVATE_TITLE, PRIVATE_SUMMARY
from tests.test_keeper_npc_preparation import _prepare


REASON = "私密安排：先核对档案再返回。"
DEPARTURE = "带路人收起笔记，独自离开了前厅。"
ARRIVAL = "带路人推门进来，将雨衣挂在椅背。"


def _relocate(client: TestClient, sid: str, *, npc_id: str = NPC, **changes: Any) -> Response:
    return client.post(f"/sessions/{sid}/keeper/npcs/{npc_id}/location", json={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": REASON,
        "relocation_confirmed": True, **changes,
    })


def _save(client: TestClient, sid: str, state: SessionState) -> None:
    expected = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, reason="test_relocation_setup", expected_version=expected)


def _move_actor(client: TestClient, sid: str, actor: str, **extra: Any) -> None:
    client.app.state.session_service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
        actor_ids=[actor], target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="分头去查档案。", transition_confirmed=True, **extra,
    ))


@pytest.mark.parametrize("count", [1, 3])
def test_a_person_can_simply_leave_and_nobody_knows_where_to(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert '<option value="__away__">离开，去向不明</option>' in page
    before = _state(client, sid)
    form = {"operator_id": KEEPER_ID, "expected_state_version": str(before.state_version),
            "target_scene_id": "__away__", "departure_note": DEPARTURE, "relocation_confirmed": "true"}
    url = f"/app/sessions/{sid}/keeper/npcs/{NPC}/location"
    assert client.post(url, data=form, follow_redirects=False).status_code == 303
    after = _state(client, sid)
    gone, was = after.canonical_state.npc_runtime[NPC], before.canonical_state.npc_runtime[NPC]
    assert not gone.present_in_scene and gone.stance == was.stance and gone.known_to_investigators
    for number in range(1, count + 1):
        assert DEPARTURE in client.get(f"/app/sessions/{sid}/investigator/investigator-{number}").text
    assert client.post(url, data=form, follow_redirects=False).status_code == 409
    assert client.post(url.replace(NPC, "npc.nobody"), data=form | {"expected_state_version": str(after.state_version)}).status_code == 404


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("status", ["planned", "active", "paused"])
def test_keeper_can_relocate_npc_without_moving_party_or_focus(
    client: TestClient, count: int, status: str,
) -> None:
    sid = _setup(client, count)
    state = _state(client, sid)
    if status != "active":
        state.status = SessionStatus(status)
        _save(client, sid, state)
    before = _state(client, sid)
    response = _relocate(client, sid)
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    expected = before.canonical_state.npc_runtime[NPC].model_copy(deep=True)
    expected.active_scene_id = PUBLIC_ARCHIVE_ID
    assert after.canonical_state.npc_runtime[NPC] == expected
    assert after.state_version == before.state_version + 1
    assert after.character_states == before.character_states
    assert after.progress_state == before.progress_state
    assert after.scenario == before.scenario
    assert after.behavior_memory == before.behavior_memory
    assert after.npc_conversations == before.npc_conversations
    assert after.draft_actions == before.draft_actions
    assert after.authoritative_actions == before.authoritative_actions
    assert after.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    old = before.canonical_state.model_dump(exclude={"npc_runtime", "npc_last_seen_by_actor"})
    new = after.canonical_state.model_dump(exclude={"npc_runtime", "npc_last_seen_by_actor"})
    assert old == new
    assert after.canonical_state.npc_last_seen_by_actor == before.canonical_state.npc_last_seen_by_actor
    assert len(after.timeline) == len(before.timeline) + 1
    assert after.timeline[-1].visibility_scope.value == "kp_only"
    assert after.timeline[-1].is_authoritative is True
    assert REASON in after.timeline[-1].text
    assert after.audit_log[-1].details["target_scene_id"] == PUBLIC_ARCHIVE_ID
    for i in range(1, count + 1):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert REASON not in text and SECRET not in text
        npc = next(item for item in _view(client, sid, f"investigator-{i}")["canonical_projection"]["npcs"]
                   if item["npc_id"] == NPC)
        assert npc["present_in_scene"] is False
        assert npc["active_scene_id"] is None
        assert npc["last_seen_scene_title"] == "雾港旅店前厅"


def test_departure_and_arrival_notes_have_different_frozen_audiences(client: TestClient) -> None:
    sid = _setup(client)
    _move_actor(client, sid, "investigator-1")
    state = _state(client, sid)
    state.participant_attendance["investigator-4"] = ParticipantAttendanceState(
        actor_id="investigator-4", status="absent", absence_reason="离桌", updated_by_operator_id=KEEPER_ID,
    )
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid, departure_note=DEPARTURE, arrival_note=ARRIVAL,
                     witness_notes_confirmed=True).status_code == 201
    after = _state(client, sid)
    assert after.current_scene == before.current_scene
    private, departure, arrival = after.timeline[-3:]
    assert private.visibility_scope.value == "kp_only"
    assert departure.visible_to == ["investigator-2", "investigator-3"]
    assert arrival.visible_to == ["investigator-1"]
    assert "scene_id" not in json.dumps(departure.structured_payload)
    assert "scene_id" not in json.dumps(arrival.structured_payload)
    for i in range(1, 5):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert (DEPARTURE in text) == (i in (2, 3))
        assert (ARRIVAL in text) == (i == 1)
        assert REASON not in text and SECRET not in text
    assert after.canonical_state.npc_last_seen_by_actor["investigator-1"][NPC].scene_title == "港务档案室"
    for i in (2, 3, 4):
        assert (after.canonical_state.npc_last_seen_by_actor[f"investigator-{i}"][NPC]
                == before.canonical_state.npc_last_seen_by_actor[f"investigator-{i}"][NPC])
    _move_actor(client, sid, "investigator-2")
    text = json.dumps(_view(client, sid, "investigator-2"), ensure_ascii=False)
    assert ARRIVAL not in text and DEPARTURE in text
    assert _state(client, sid).timeline[-2].visible_to == ["investigator-1"]


def test_hidden_destination_never_leaks_to_origin_witnesses(client: TestClient) -> None:
    sid = _setup(client)
    assert _relocate(client, sid, target_scene_id=PRIVATE_VAULT_ID,
                     departure_note=DEPARTURE, witness_notes_confirmed=True).status_code == 201
    for i in range(1, 5):
        for path in (f"/app/sessions/{sid}/investigator/investigator-{i}",
                     f"/app/sessions/{sid}/investigator/investigator-{i}",
                     f"/app/sessions/{sid}/investigator/investigator-{i}/recap"):
            text = client.get(path).text
            for secret in (PRIVATE_TITLE, PRIVATE_SUMMARY, PRIVATE_VAULT_ID, SECRET, REASON):
                assert secret not in text
        assert DEPARTURE in json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)


def test_relocation_preserves_hidden_identity_and_rejects_introduction_by_notes(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1"])
    _move_actor(client, sid, "investigator-2")
    before = _state(client, sid)
    assert _relocate(client, sid, arrival_note=ARRIVAL, witness_notes_confirmed=True).status_code == 400
    assert _state(client, sid) == before
    assert _relocate(client, sid, departure_note=DEPARTURE, witness_notes_confirmed=True).status_code == 201
    for i in (2, 3, 4):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert NPC not in text and "带路人" not in text and DEPARTURE not in text
    assert _state(client, sid).canonical_state.npc_runtime[NPC].visible_to == ["investigator-1"]
    assert _prepare(client, sid, target_scene_id=PUBLIC_ARCHIVE_ID).status_code == 200
    hidden_id = _state(client, sid).scenario.npcs[-1].npc_id
    assert _relocate(client, sid, npc_id=hidden_id, target_scene_id=PUBLIC_START_ID).status_code == 201
    hidden = _state(client, sid).canonical_state.npc_runtime[hidden_id]
    assert hidden.known_to_investigators is False
    assert hidden.visibility_scope == CanonicalVisibilityScope.KP_ONLY
    for i in range(1, 5):
        assert hidden_id not in json.dumps(_view(client, sid, f"investigator-{i}"))


@pytest.mark.parametrize("changes,status", [
    ({"relocation_confirmed": False}, 400),
    ({"operator_id": "investigator-1"}, 403),
    ({"target_scene_id": "scene.other-session"}, 400),
    ({"target_scene_id": PUBLIC_START_ID}, 400),
    ({"expected_state_version": 1}, 409),
    ({"departure_note": DEPARTURE}, 422),
    ({"witness_notes_confirmed": True}, 422),
    ({"arrival_note": ARRIVAL, "witness_notes_confirmed": True}, 400),
    ({"target_scene_id": "   "}, 422),
    ({"reason": "   "}, 422),
    ({"reason": "x" * 301}, 422),
    ({"auto_approve": True}, 422),
])
def test_rejected_relocation_is_atomic(client: TestClient, changes: dict, status: int) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    response = _relocate(client, sid, **changes)
    assert response.status_code == status, response.text
    assert _state(client, sid) == before


def test_unknown_npc_missing_session_and_foreign_scene_rejected(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    body = {"operator_id": KEEPER_ID, "expected_state_version": before.state_version,
            "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": REASON, "relocation_confirmed": True}
    assert client.post(f"/sessions/{sid}/keeper/npcs/npc.unknown/location", json=body).status_code == 404
    assert client.post("/sessions/session.missing/keeper/npcs/npc.unknown/location", json=body).status_code == 404
    other = _setup(client)
    result = client.post(f"/app/sessions/{other}/keeper/scenes", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, other).state_version,
        "title": "另一团的电台", "summary": "远处山坡。", "creation_confirmed": "true",
    })
    assert result.status_code == 200
    assert _relocate(client, sid, target_scene_id=_state(client, other).scenario.scenes[-1].scene_id).status_code == 400
    assert _state(client, sid) == before


def test_restart_rollback_and_stale_replay(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    assert _relocate(client, sid).status_code == 201
    after = _state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _state(restarted, sid) == after
        assert _relocate(restarted, sid, expected_state_version=before.state_version).status_code == 409
        assert _state(restarted, sid) == after
        assert restarted.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
        restored = _state(restarted, sid)
        assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
        assert restored.canonical_state.npc_last_seen_by_actor == before.canonical_state.npc_last_seen_by_actor
        assert restored.current_scene == before.current_scene


def test_parallel_relocation_has_one_winner_preserves_pending_action(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", action_text="我检查桌上的便条。",
        expected_state_version=_state(client, sid).state_version,
    ))
    before = _state(client, sid)
    def attempt(scene: str) -> str:
        try:
            service.relocate_keeper_npc(sid, NPC, KeeperNpcRelocationRequest(
                operator_id=KEEPER_ID, expected_state_version=before.state_version,
                target_scene_id=scene, reason=REASON, relocation_confirmed=True,
            ))
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, [PUBLIC_ARCHIVE_ID, PRIVATE_VAULT_ID])) == ["conflict", "saved"]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1
    assert after.authoritative_actions == before.authoritative_actions
    assert after.draft_actions == before.draft_actions
    assert after.character_states == before.character_states


def test_domain_plan_is_pure_preserves_injuries_equipment_and_knowledge(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    npc = state.canonical_state.npc_runtime[NPC]
    npc.combat_capable = True
    npc.max_hit_points = 12
    npc.current_hit_points = 0
    npc.combat_status = NpcCombatStatus.DEFEATED
    npc.firearm_loaded_ammo = 2
    npc.firearm_reserve_ammo = 4
    npc.state_tags = ["受伤", "被捆绑"]
    before = state.model_dump(mode="json")
    plan = plan_npc_relocation(state, npc_id=NPC, target_scene_id=PUBLIC_ARCHIVE_ID)
    assert state.model_dump(mode="json") == before
    expected = npc.model_copy(deep=True)
    expected.active_scene_id = PUBLIC_ARCHIVE_ID
    assert plan.runtime == expected
    plan.runtime.state_tags.append("搬运失去战斗能力的人物，不恢复其状态")
    assert state.model_dump(mode="json") == before
    npc.present_in_scene = False
    plan = plan_npc_relocation(state, npc_id=NPC, target_scene_id=PUBLIC_ARCHIVE_ID)
    assert plan.origin_scene_id is None and plan.departure_witnesses == ()
    assert plan.runtime.present_in_scene is True and plan.runtime.combat_status == NpcCombatStatus.DEFEATED
    npc.active_scene_id = "scene.removed"
    npc.present_in_scene = True
    with pytest.raises(ValueError, match="原来在哪里读不出来"):
        plan_npc_relocation(state, npc_id=NPC, target_scene_id=PUBLIC_ARCHIVE_ID)


def test_lifecycle_and_unresolved_rule_flows_block_movement(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    state.combat_context = CombatContext()
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid).status_code == 400
    assert _state(client, sid) == before
    state.combat_context = None
    state.character_states["investigator-1"].pending_damage_context = PendingDamageContext(
        source_actor_id=NPC, target_actor_id="investigator-1", target_display_name="调查员1",
        attack_mode="melee", attack_label="冲撞",
    )
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid).status_code == 400
    assert _state(client, sid) == before
    state.character_states["investigator-1"].pending_damage_context = None
    state.status = SessionStatus.PLANNED
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid, departure_note=DEPARTURE, witness_notes_confirmed=True).status_code == 400
    assert _state(client, sid) == before
    state.status = SessionStatus.COMPLETED
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid).status_code == 400
    assert _state(client, sid) == before
    assert "keeper-npc-relocation" not in client.get(f"/app/sessions/{sid}/keeper").text


@pytest.mark.parametrize("status", ["setup", "active", "awaiting_keeper_resolution"])
def test_chase_blocks_independent_npc_relocation(client: TestClient, status: str) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    context = {"quarry_id": NPC, "quarry_name": "带路人", "quarry_movement_rate": 8,
               "pursuers": [ChasePursuerState(actor_id="investigator-1", display_name="调查员1", movement_rate=8)],
               "starting_lead": 2, "current_gap": 2, "escape_threshold": 8, "status": status}
    if status == "awaiting_keeper_resolution":
        context.update(outcome_candidate="escaped", outcome_reason="gap_threshold", current_gap=8)
    state.chase_context = ChaseContext(**context)
    _save(client, sid, state)
    before = _state(client, sid)
    assert _relocate(client, sid).status_code == 400
    assert _state(client, sid) == before


def test_browser_form_escapes_locations_and_passes_explicit_confirmation(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    hostile = '<img src=x onerror="alert(1)">'
    state.scenario.scenes[1].title = hostile
    _save(client, sid, state)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'name="departure_note"' in page and 'name="arrival_note"' in page
    assert escape(hostile) in page and hostile not in page
    payload = {"operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
               "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": REASON, "relocation_confirmed": "true",
               "departure_note": DEPARTURE, "witness_notes_confirmed": "true"}
    response = client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/location", data=payload)
    assert response.status_code == 200, response.text
    assert escape(hostile) in response.text and hostile not in response.text
    assert _state(client, sid).canonical_state.npc_runtime[NPC].active_scene_id == PUBLIC_ARCHIVE_ID
    before = _state(client, sid)
    payload.update(operator_id="investigator-1", expected_state_version=before.state_version)
    assert client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/location", data=payload).status_code == 403
    assert _state(client, sid) == before


def test_request_trims_fields_and_requires_separate_public_confirmation() -> None:
    request = KeeperNpcRelocationRequest(operator_id=KEEPER_ID, expected_state_version=1,
        target_scene_id="  scene.archive  ", reason="  幕后调度  ", relocation_confirmed=True)
    assert request.target_scene_id == "scene.archive" and request.reason == "幕后调度"
    with pytest.raises(ValidationError):
        request.model_validate({**request.model_dump(), "arrival_note": ARRIVAL})
