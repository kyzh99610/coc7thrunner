from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ParticipantAttendanceState, SessionState, SessionStatus
from coc_runner.main import create_app
from tests.test_keeper_npc_relocation import _move_actor, _relocate, _save
from tests.test_keeper_npc_scene_travel import (
    KEEPER_ID, NPC, OTHER, PUBLIC_ARCHIVE_ID, SECRET, _setup, _state, _view,
)


STANCE = "愿意核对账页，但拒绝交出私人钥匙"
REASON = "私密原因：他担心调查员查出自己的失职。"
NOTE = "档案员把账页摊在桌上，请你们逐项核对。"


def _adjust(client: TestClient, sid: str, *, npc_id: str = NPC, **changes: Any) -> Response:
    return client.post(f"/sessions/{sid}/keeper/npcs/{npc_id}/attitude", json={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "stance": STANCE, "reason": REASON, "adjustment_confirmed": True, **changes,
    })


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_remote_attitude_preserves_location_and_does_not_broadcast(client: TestClient, players: int) -> None:
    sid = _setup(client, players)
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    response = _adjust(client, sid)
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    expected = before.canonical_state.npc_runtime[NPC].model_copy(deep=True)
    expected.stance = STANCE
    assert after.canonical_state.npc_runtime[NPC] == expected
    assert after.progress_state.npc_attitudes[NPC] == STANCE
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states
    assert after.scenario == before.scenario
    assert after.behavior_memory == before.behavior_memory
    assert after.npc_conversations == before.npc_conversations
    assert after.authoritative_actions == before.authoritative_actions
    assert after.draft_actions == before.draft_actions
    assert after.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    progress = after.progress_state.model_copy(deep=True)
    progress.npc_attitudes = before.progress_state.npc_attitudes
    assert progress == before.progress_state
    assert len(after.timeline) == len(before.timeline) + 1
    assert after.timeline[-1].visibility_scope.value == "kp_only"
    assert REASON in after.timeline[-1].text
    assert after.state_version == before.state_version + 1
    for i in range(1, players + 1):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert STANCE not in text and REASON not in text and SECRET not in text


def test_actual_location_witnesses_only_and_no_introduction_or_late_history(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1", "investigator-3", "investigator-4"])
    for actor in ("investigator-1", "investigator-2", "investigator-4"):
        _move_actor(client, sid, actor)
    assert _relocate(client, sid).status_code == 201
    state = _state(client, sid)
    state.participant_attendance["investigator-4"] = ParticipantAttendanceState(
        actor_id="investigator-4", status="absent", absence_reason="离桌", updated_by_operator_id=KEEPER_ID,
    )
    _save(client, sid, state)
    assert _adjust(client, sid, public_note=NOTE, witness_note_confirmed=True).status_code == 201
    after = _state(client, sid)
    assert after.timeline[-1].visible_to == ["investigator-1"]
    assert after.timeline[-1].visibility_scope.value == "shared_subset"
    assert "scene_id" not in json.dumps(after.timeline[-1].structured_payload)
    assert REASON not in after.timeline[-1].text
    assert after.audit_log[-1].details["witnesses"] == ["investigator-1"]
    assert after.canonical_state.npc_runtime[NPC].visible_to == ["investigator-1", "investigator-3", "investigator-4"]
    for i in range(1, 5):
        text = json.dumps(_view(client, sid, f"investigator-{i}"), ensure_ascii=False)
        assert (NOTE in text) == (i == 1)
        assert REASON not in text and SECRET not in text
    _move_actor(client, sid, "investigator-3")
    assert NOTE not in json.dumps(_view(client, sid, "investigator-3"), ensure_ascii=False)


@pytest.mark.parametrize("changes,code", [
    ({"adjustment_confirmed": False}, 400),
    ({"operator_id": "investigator-1"}, 403),
    ({"expected_state_version": 1}, 409),
    ({"stance": "   "}, 422),
    ({"reason": "   "}, 422),
    ({"stance": "x" * 121}, 422),
    ({"reason": "x" * 301}, 422),
    ({"public_note": NOTE}, 422),
    ({"witness_note_confirmed": True}, 422),
    ({"present_in_current_scene": True}, 422),
    ({"known_to_investigators": True}, 422),
    ({"auto_approve": True}, 422),
])
def test_rejected_adjustment_is_atomic(client: TestClient, changes: dict, code: int) -> None:
    sid = _setup(client)
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    result = _adjust(client, sid, **changes)
    assert result.status_code == code, result.text
    assert _state(client, sid) == before


def test_notes_require_actual_witnesses_and_witnesses_require_safe_note(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    assert _adjust(client, sid).status_code == 400
    assert _state(client, sid) == before
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    assert _adjust(client, sid, public_note=NOTE, witness_note_confirmed=True).status_code == 400
    assert _state(client, sid) == before
    _move_actor(client, sid, "investigator-1")
    before = _state(client, sid)
    assert _adjust(client, sid, stance=before.canonical_state.npc_runtime[NPC].stance,
                   public_note=NOTE, witness_note_confirmed=True).status_code == 400
    assert _state(client, sid) == before


@pytest.mark.parametrize("status", ["planned", "completed"])
def test_inactive_sessions_reject_attitude_change(client: TestClient, status: str) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    state.status = SessionStatus(status)
    _save(client, sid, state)
    before = _state(client, sid)
    assert _adjust(client, sid).status_code == 400
    assert _state(client, sid) == before


def test_restart_rollback_and_duplicate_submission(client: TestClient) -> None:
    sid = _setup(client)
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    assert _adjust(client, sid).status_code == 201
    saved = _state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _state(restarted, sid) == saved
        assert _adjust(restarted, sid, expected_state_version=before.state_version).status_code == 409
        assert _state(restarted, sid) == saved
        assert restarted.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
        restored = _state(restarted, sid)
        assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
        assert restored.progress_state == before.progress_state
        assert restored.current_scene == before.current_scene


def test_racing_attitude_and_movement_has_one_atomic_winner(client: TestClient) -> None:
    from coc_runner.domain.models import KeeperNpcAttitudeRequest, KeeperNpcRelocationRequest

    sid = _setup(client)
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    service = client.app.state.session_service

    def attempt(operation: str) -> str:
        try:
            if operation == "attitude":
                service.adjust_keeper_npc_attitude(sid, NPC, KeeperNpcAttitudeRequest(
                    operator_id=KEEPER_ID, expected_state_version=before.state_version,
                    stance=STANCE, reason=REASON, adjustment_confirmed=True,
                ))
            else:
                service.relocate_keeper_npc(sid, NPC, KeeperNpcRelocationRequest(
                    operator_id=KEEPER_ID, expected_state_version=before.state_version,
                    target_scene_id=before.current_scene.scene_id, reason="回到前厅", relocation_confirmed=True,
                ))
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, ["attitude", "move"])) == ["conflict", "saved"]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    runtime = after.canonical_state.npc_runtime[NPC]
    assert (runtime.stance == STANCE) != (runtime.active_scene_id == before.current_scene.scene_id)
    assert len(after.timeline) == len(before.timeline) + 1


def test_remote_browser_form_keeps_location_without_legacy_presence_checkbox(client: TestClient) -> None:
    sid = _setup(client)
    assert _relocate(client, sid).status_code == 201
    page = client.get(f"/app/sessions/{sid}/keeper").text
    card = page.split(f'data-npc-id="{NPC}"', 1)[1].split("</article>", 1)[0]
    assert f'action="/app/sessions/{sid}/keeper/npcs/{NPC}/attitude"' in card
    assert 'name="present_in_current_scene"' not in card
    assert "保留所在地" in card
    result = client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/attitude", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "stance": STANCE, "reason": REASON, "adjustment_confirmed": "true",
    })
    assert result.status_code == 200, result.text
    runtime = _state(client, sid).canonical_state.npc_runtime[NPC]
    assert runtime.present_in_scene and runtime.active_scene_id == PUBLIC_ARCHIVE_ID
    assert STANCE in result.text
    hostile = '<img src=x onerror="alert(1)">'
    result = client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/attitude", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "stance": hostile, "reason": REASON, "adjustment_confirmed": "true",
    })
    assert result.status_code == 200
    assert escape(hostile, quote=True) in result.text and hostile not in result.text


def test_domain_plan_is_pure_and_cannot_heal_introduce_or_relocate(client: TestClient) -> None:
    from coc_runner.domain.combat import NpcCombatStatus
    from coc_runner.domain.npc_attitude import plan_npc_attitude

    sid = _setup(client)
    state: SessionState = _state(client, sid)
    npc = state.canonical_state.npc_runtime[NPC]
    npc.active_scene_id = PUBLIC_ARCHIVE_ID
    npc.combat_capable = True
    npc.max_hit_points = 12
    npc.current_hit_points = 0
    npc.combat_status = NpcCombatStatus.DEFEATED
    npc.firearm_loaded_ammo = 2
    npc.firearm_reserve_ammo = 4
    npc.state_tags = ["受伤", "被捆绑"]
    before = state.model_dump(mode="json")
    plan = plan_npc_attitude(state, npc_id=NPC, stance=STANCE, public_note=None)
    assert state.model_dump(mode="json") == before
    expected = npc.model_copy(deep=True)
    expected.stance = STANCE
    assert plan.runtime == expected and plan.witnesses == ()
    plan.runtime.state_tags.append("不恢复健康")
    assert state.model_dump(mode="json") == before
    npc.active_scene_id = "scene.removed"
    with pytest.raises(ValueError, match="所在地点无效"):
        plan_npc_attitude(state, npc_id=NPC, stance=STANCE, public_note=None)
    with pytest.raises(LookupError):
        plan_npc_attitude(state, npc_id="npc.unknown", stance=STANCE, public_note=None)


def test_hidden_offstage_npc_can_change_attitude_without_disclosing_identity(client: TestClient) -> None:
    from tests.test_keeper_npc_preparation import _prepare

    sid = _setup(client)
    assert _prepare(client, sid, target_scene_id=PUBLIC_ARCHIVE_ID).status_code == 200
    state = _state(client, sid)
    hidden_id = state.scenario.npcs[-1].npc_id
    npc = state.canonical_state.npc_runtime[hidden_id]
    npc.present_in_scene = False
    npc.active_scene_id = None
    npc.known_to_investigators = False
    npc.visibility_scope = CanonicalVisibilityScope.KP_ONLY
    npc.visible_to = []
    state.status = SessionStatus.PAUSED
    _save(client, sid, state)
    before = _state(client, sid)
    assert _adjust(client, sid, npc_id=hidden_id).status_code == 201
    after = _state(client, sid)
    expected = before.canonical_state.npc_runtime[hidden_id].model_copy(deep=True)
    expected.stance = STANCE
    assert after.canonical_state.npc_runtime[hidden_id] == expected
    for i in range(1, 5):
        assert hidden_id not in json.dumps(_view(client, sid, f"investigator-{i}"))


def test_unknown_session_and_npc_are_not_created(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    payload = {"operator_id": KEEPER_ID, "expected_state_version": before.state_version,
               "stance": STANCE, "reason": REASON, "adjustment_confirmed": True}
    assert client.post(f"/sessions/{sid}/keeper/npcs/npc.unknown/attitude", json=payload).status_code == 404
    assert client.post(f"/sessions/session.missing/keeper/npcs/{NPC}/attitude", json=payload).status_code == 404
    assert _state(client, sid) == before


def test_browser_role_cookie_and_same_origin_guard_protect_attitude_changes(client: TestClient) -> None:
    from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

    sid = _setup(client)
    assert _relocate(client, sid).status_code == 201
    before = _state(client, sid)
    payload = {"operator_id": KEEPER_ID, "expected_state_version": before.state_version,
               "stance": STANCE, "reason": REASON, "adjustment_confirmed": "true"}
    web_path = f"/app/sessions/{sid}/keeper/npcs/{NPC}/attitude"
    api_path = f"/sessions/{sid}/keeper/npcs/{NPC}/attitude"
    with _network_client(client.app) as player, _network_client(client.app) as keeper:
        for browser, role in ((player, "investigator-1"), (keeper, "keeper")):
            assert browser.get(f"/app/sessions/{sid}/join").status_code == 200
            assert browser.post(f"/app/sessions/{sid}/join", data={
                "code": client.app.state.session_role_access.code_for(sid, role),
            }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert player.post(web_path, data=payload, headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert player.post(api_path, json={**payload, "adjustment_confirmed": True},
                           headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert _state(client, sid) == before
        assert keeper.post(web_path, data=payload, headers={"origin": "https://untrusted.invalid"}).status_code == 403
        assert _state(client, sid) == before
        assert keeper.post(web_path, data=payload, headers={"origin": LOCAL_ORIGIN}).status_code == 200


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("route", ["cellar", "yard"])
def test_original_module_remains_playable_after_remote_npc_adjustment(
    client: TestClient, players: int, route: str,
) -> None:
    from coc_runner.domain.models import KeeperNpcRelocationRequest
    from tests.test_guesthouse_playable_module import (
        KEEPER, _close_prompts, _health, _investigate, _move, _resolve, _snapshot, _start,
    )
    from tests.test_keeper_supervised_npc_state import _update

    sid = _start(client, players)
    initial = _snapshot(client, sid)
    assert _update(client, sid, npc_id="npc.innkeeper", operator_id=KEEPER,
                   expected_state_version=initial["state_version"]).status_code == 201
    client.app.state.session_service.relocate_keeper_npc(sid, "npc.innkeeper", KeeperNpcRelocationRequest(
        operator_id=KEEPER, expected_state_version=_state(client, sid).state_version,
        target_scene_id="scene.guesthouse_office", reason="先去核对账册", relocation_confirmed=True,
    ))
    result = client.post(f"/app/sessions/{sid}/keeper/npcs/npc.innkeeper/attitude", data={
        "operator_id": KEEPER, "expected_state_version": _state(client, sid).state_version,
        "stance": STANCE, "reason": REASON, "adjustment_confirmed": "true",
    })
    assert result.status_code == 200, result.text
    assert _state(client, sid).canonical_state.npc_runtime["npc.innkeeper"].active_scene_id == "scene.guesthouse_office"
    _investigate(client, sid, "investigator-1", "我核对老板留下的图纸。", "clue.old_floorplan")
    _move(client, sid, "scene.guesthouse_office" if route == "cellar" else "scene.guesthouse_service_yard")
    _investigate(client, sid, f"investigator-{players}", "我比对账页或送煤副联。", "clue.office_ledger")
    if route == "cellar":
        _move(client, sid, "scene.guesthouse_cellar")
    _investigate(client, sid, "investigator-1", "我从安全位置核对管口标记。", "clue.cellar_sigil")
    _investigate(client, sid, "investigator-1", "我记下对方能回答问题的敲击。", "clue.guesthouse_voice_trace")
    _close_prompts(client, sid)
    assert _resolve(client, sid).status_code == 201
    saved = _snapshot(client, sid)
    assert saved["status"] == "completed"
    assert _health(saved) == _health(initial)
    assert saved["canonical_state"]["npc_runtime"]["npc.innkeeper"]["active_scene_id"] == "scene.guesthouse_office"
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, sid) == saved
        for i in range(1, players + 1):
            public = json.dumps(_view(restarted, sid, f"investigator-{i}"), ensure_ascii=False)
            assert REASON not in public and "困在煤架后" not in public
