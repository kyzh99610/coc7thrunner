from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.investigator_location import investigator_scene, investigator_movement_blocker
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest, KeeperSceneFocusRequest, PendingDamageContext,
    SessionState, StartChaseRequest, StartCombatContextRequest, ViewerRole,
)
from coc_runner.main import create_app
from tests import test_keeper_supervised_scene_transition as scenes
from tests.test_investigator_locations import _split_one


REMOTE = "scene.remote_followup"
PRIVATE_MOVE = "异地小组继续调查；大堂的冲突尚未结束。"


def _prepare(client: TestClient, monkeypatch: pytest.MonkeyPatch, conflict: str) -> SessionState:
    scenario = scenes._scenario()
    scenario["scenes"].append({"scene_id":REMOTE, "title":"安静的后院", "summary":"后院有可以核对图纸的空桌。",
                               "phase":"investigation", "revealed":True})
    monkeypatch.setattr(scenes, "_scenario", lambda:scenario)
    session = _split_one(client)
    service = client.app.state.session_service
    if conflict == "combat":
        service.start_combat_context(session.session_id, StartCombatContextRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version))
    elif conflict == "chase":
        service.start_chase_context(session.session_id, StartChaseRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
            quarry_id="investigator-2", pursuer_actor_ids=["investigator-3"], quarry_movement_rate=7))
    return service.repository.get(session.session_id)


def _request(session: SessionState, **changes: object) -> KeeperInvestigatorSceneRequest:
    return KeeperInvestigatorSceneRequest.model_validate({
        "operator_id":session.keeper_id, "expected_state_version":session.state_version,
        "actor_ids":["investigator-1"], "target_scene_id":REMOTE,
        "reason":PRIVATE_MOVE, "transition_confirmed":True, **changes,
    })


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_unrelated_group_can_move_without_advancing_or_mutating_conflict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, conflict: str,
) -> None:
    before = _prepare(client, monkeypatch, conflict)
    service = client.app.state.session_service
    event = service.move_keeper_investigators(before.session_id, _request(before))
    after = service.repository.get(before.session_id)
    assert investigator_scene(after, "investigator-1").scene_id == REMOTE
    for actor in ("investigator-2", "investigator-3", "investigator-4"):
        assert investigator_scene(after, actor) == investigator_scene(before, actor)
    for key in before.model_dump().keys() - {"state_version", "updated_at", "timeline", "audit_log", "investigator_scenes"}:
        assert getattr(after, key) == getattr(before, key), key
    assert event.visible_to == ["investigator-1"]
    assert after.timeline[:-1] == before.timeline
    assert inspect_player_turn(after) == inspect_player_turn(before)
    for i in range(1, 5):
        view = service.get_session_view(before.session_id, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        assert (PRIVATE_MOVE in view.model_dump_json()) is (i == 1)
    with TestClient(create_app(client.app.state.settings)) as restarted:
        saved = restarted.app.state.session_service.repository.get(before.session_id)
        assert saved.model_dump_json() == after.model_dump_json()


@pytest.mark.parametrize("conflict", ["combat", "chase"])
@pytest.mark.parametrize("attempt", ["leave", "enter", "mixed", "override"])
def test_normal_move_cannot_bypass_conflict_entry_retreat_or_chase_resolution(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, conflict: str, attempt: str,
) -> None:
    session = _prepare(client, monkeypatch, conflict)
    service = client.app.state.session_service
    changes = {"actor_ids":["investigator-2"]} if attempt == "leave" else (
        {"actor_ids":["investigator-1", "investigator-2"]} if attempt == "mixed" else
        {"target_scene_id":scenes.PUBLIC_START_ID, "keeper_override_confirmed":attempt == "override"})
    with pytest.raises(ValueError):
        service.move_keeper_investigators(session.session_id, _request(session, **changes))
    assert service.repository.get(session.session_id) == session


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_focus_and_whole_party_switch_stay_blocked_during_conflicts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, conflict: str,
) -> None:
    session = _prepare(client, monkeypatch, conflict)
    service = client.app.state.session_service
    with pytest.raises(ValueError):
        service.focus_keeper_investigator_scene(session.session_id, KeeperSceneFocusRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
            actor_id="investigator-1", focus_confirmed=True))
    response = scenes._transition(client, session.session_id, expected_state_version=session.state_version,
                                  target_scene_id=REMOTE)
    assert response.status_code == 400
    assert service.repository.get(session.session_id) == session


@pytest.mark.parametrize("injured_actor", ["investigator-1", "investigator-2"])
def test_pending_damage_blocks_only_the_person_being_moved(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, injured_actor: str,
) -> None:
    session = _prepare(client, monkeypatch, "none")
    service = client.app.state.session_service
    expected = session.state_version
    session.character_states[injured_actor].pending_damage_context = PendingDamageContext(
        source_actor_id="npc-test", target_actor_id=injured_actor, target_display_name="受伤调查员",
        attack_mode="melee", attack_label="待结算伤害", created_at=datetime.now(timezone.utc))
    session.state_version += 1
    service.repository.save(session, expected_version=expected, reason="qa_pending_damage")
    if injured_actor == "investigator-1":
        with pytest.raises(ValueError):
            service.move_keeper_investigators(session.session_id, _request(session))
        assert service.repository.get(session.session_id) == session
    else:
        service.move_keeper_investigators(session.session_id, _request(session))
        after = service.repository.get(session.session_id)
        assert after.character_states == session.character_states
        assert investigator_scene(after, "investigator-1").scene_id == REMOTE


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_independent_movement_still_requires_authorization_confirmation_and_current_version(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, conflict: str,
) -> None:
    session = _prepare(client, monkeypatch, conflict)
    service = client.app.state.session_service
    for changes, error in [({"operator_id":"investigator-1"}, PermissionError),
                           ({"transition_confirmed":False}, ValueError),
                           ({"expected_state_version":session.state_version - 1}, ConflictError)]:
        with pytest.raises(error):
            service.move_keeper_investigators(session.session_id, _request(session, **changes))
        assert service.repository.get(session.session_id) == session


def test_remote_unresolved_declaration_is_not_silently_rebased(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    session = _prepare(client, monkeypatch, "combat")
    response = client.post(f"/sessions/{session.session_id}/player-action", json={
        "actor_id":"investigator-1", "action_text":"我留在档案室核对墙上的数字。",
        "expected_state_version":session.state_version,
    })
    assert response.status_code == 202
    service = client.app.state.session_service
    before = service.repository.get(session.session_id)
    with pytest.raises(ConflictError, match="未裁定声明"):
        service.move_keeper_investigators(session.session_id, _request(before))
    assert service.repository.get(session.session_id) == before
    action_id = response.json()["authoritative_action"]["action_id"]
    service.move_keeper_investigators(session.session_id, _request(before, source_player_action_ids=[action_id]))
    after = service.repository.get(session.session_id)
    assert not inspect_player_turn(after).source_actions
    assert after.combat_context == before.combat_context


def test_legacy_inconsistent_conflict_roster_fails_closed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    session = _prepare(client, monkeypatch, "combat")
    session.combat_context.participant_actor_ids.append("investigator-1")
    assert investigator_movement_blocker(session, actor_ids=("investigator-1",), target_scene_id=REMOTE)
    # Other people cannot travel through a known combatant's inconsistent location either.
    assert investigator_movement_blocker(session, actor_ids=(), target_scene_id=scenes.PUBLIC_ARCHIVE_ID)


def test_conflict_npc_in_an_inconsistent_location_cannot_be_moved_indirectly(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _prepare(client, monkeypatch, "combat")
    session.combat_context.participant_actor_ids.append("npc-in-conflict")
    session.canonical_state.npc_runtime["npc-in-conflict"] = NpcRuntimeState(
        npc_id="npc-in-conflict", active_scene_id=scenes.PUBLIC_ARCHIVE_ID, present_in_scene=True)
    assert investigator_movement_blocker(session, actor_ids=("investigator-1",), target_scene_id=REMOTE)


def test_travel_updates_only_movers_npc_observations_not_the_uninvolved_groups_memory(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests import test_keeper_npc_scene_travel as travel
    scenario = travel._scenario()
    scenario["scenes"].append({"scene_id":REMOTE, "title":"安静的后院", "summary":"后院里有几张空桌。",
                               "phase":"investigation", "revealed":True})
    monkeypatch.setattr(travel, "_scenario", lambda:scenario)
    sid = travel._setup(client)
    original = travel._state(client, sid)
    travel._split(client, sid)
    split = travel._state(client, sid)
    for actor in ("investigator-3", "investigator-4"):
        assert split.canonical_state.npc_last_seen_by_actor[actor] == original.canonical_state.npc_last_seen_by_actor[actor]
    service = client.app.state.session_service
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=split.keeper_id, expected_state_version=split.state_version))
    before = travel._state(client, sid)
    travel._split(client, sid, target_scene_id=REMOTE)
    after = travel._state(client, sid)
    assert after.combat_context == before.combat_context
    for actor in ("investigator-3", "investigator-4"):
        assert after.canonical_state.npc_last_seen_by_actor[actor] == before.canonical_state.npc_last_seen_by_actor[actor]
    for actor in ("investigator-1", "investigator-2"):
        seen = after.canonical_state.npc_last_seen_by_actor[actor][travel.NPC]
        assert seen.scene_title == "安静的后院" and seen.observed_at == after.updated_at


def test_keeper_browser_controls_disable_conflict_people_and_destination_not_remote_group(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _prepare(client, monkeypatch, "combat")
    page = client.get(f"/app/sessions/{session.session_id}/keeper")
    assert page.status_code == 200
    class Controls(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.controls: list[tuple[str, dict[str, str | None]]] = []

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag in {"input", "option"}:
                self.controls.append((tag, dict(attrs)))

        def control(self, tag: str, key: str, value: str) -> dict[str, str | None]:
            matches = [attrs for kind, attrs in self.controls if kind == tag and attrs.get(key) == value]
            assert len(matches) == 1
            return matches[0]

    controls = Controls()
    controls.feed(page.text.split('id="keeper-split-movement"', 1)[1].split('</section>', 1)[0])
    assert "disabled" not in controls.control("input", "name", "move_actor__investigator-1")
    assert "disabled" in controls.control("input", "name", "move_actor__investigator-2")
    assert "disabled" in controls.control("option", "value", scenes.PUBLIC_START_ID)
    assert "disabled" not in controls.control("option", "value", REMOTE)
    response = client.post(f"/app/sessions/{session.session_id}/keeper/investigator-movement", data={
        "operator_id":session.keeper_id, "expected_state_version":session.state_version,
        "move_actor__investigator-1":"true", "target_scene_id":REMOTE,
        "reason":PRIVATE_MOVE, "transition_confirmed":"true",
    })
    assert response.status_code == 200, response.text
    assert "所选调查员的位置已保存" in response.text
