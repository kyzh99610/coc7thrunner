from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest, KeeperNpcDialogueResolutionRequest,
    KeeperSceneTransitionRequest, ParticipantAttendanceState, PlayerActionRequest, SessionState,
)
from coc_runner.domain.npc_scene_travel import plan_accompanying_npcs
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_scene_transition import (
    KEEPER_ID, PRIVATE_SUMMARY, PRIVATE_TITLE, PRIVATE_VAULT_ID,
    PUBLIC_ARCHIVE_ID, PUBLIC_START_ID, _scenario,
)


NPC = "npc.guide"
OTHER = "npc.staying"
SECRET = "NPC_KEEPER_SECRET_未公开动机"


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _setup(client: TestClient, count: int = 4, *, audience: list[str] | None = None) -> str:
    scenario = _scenario()
    scenario["npcs"] = [
        {"npc_id": NPC, "name": "带路人", "role": "档案员", "keeper_notes": [SECRET]},
        {"npc_id": OTHER, "name": "留守人", "role": "柜员"},
    ]
    response = client.post("/sessions/start", json={
        "keeper_name": "主持人", "keeper_id": KEEPER_ID, "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, count + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active",
    }).status_code == 200
    for npc_id in (NPC, OTHER):
        args = {}
        if audience is not None:
            args = ({"visibility_scope": "investigator_private", "recipient_actor_id": audience[0]}
                    if len(audience) == 1 else {"visibility_scope": "shared_subset", "recipient_actor_ids": audience})
        introduced = client.post(f"/sessions/{sid}/keeper/narration", json={
            "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
            "narration_text": "人物在前厅与调查员见面。", "narration_confirmed": True,
            "npc_outcome": {"npc_id": npc_id, "stance": "谨慎配合", "present_in_current_scene": True, "update_confirmed": True},
            **args,
        })
        assert introduced.status_code == 201, introduced.text
    return sid


def _request(client: TestClient, sid: str, **changes: object) -> dict:
    return {
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": "前往档案室继续询问。",
        "transition_confirmed": True, "accompanying_npc_ids": [NPC], "npc_travel_confirmed": True,
        **changes,
    }


def _whole(client: TestClient, sid: str, **changes: object):
    return client.post(f"/sessions/{sid}/keeper/scene-transition", json=_request(client, sid, **changes))


def _split(client: TestClient, sid: str, **changes: object):
    return client.app.state.session_service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        **_request(client, sid, **{"actor_ids": ["investigator-1", "investigator-2"], **changes}),
    ))


def _view(client: TestClient, sid: str, actor: str) -> dict:
    response = client.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": actor})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_whole_party_and_guide_move_once_and_resume_together(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    before = _state(client, sid)
    response = _whole(client, sid)
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1
    assert len(after.audit_log) == len(before.audit_log) + 1
    assert after.timeline[-1].structured_payload["accompanying_npc_ids"] == [NPC]
    assert "同行人物：带路人" in after.timeline[-1].text
    expected = before.canonical_state.npc_runtime[NPC].model_copy(deep=True)
    expected.active_scene_id = PUBLIC_ARCHIVE_ID
    assert after.canonical_state.npc_runtime[NPC] == expected
    assert after.canonical_state.npc_runtime[OTHER].active_scene_id != PUBLIC_ARCHIVE_ID
    assert after.character_states == before.character_states
    assert after.npc_conversations == before.npc_conversations
    assert after.behavior_memory == before.behavior_memory
    assert after.canonical_state.world_time_state.minute_of_day == before.canonical_state.world_time_state.minute_of_day
    assert after.canonical_state.world_time_state.elapsed_minutes_total == before.canonical_state.world_time_state.elapsed_minutes_total
    for participant in after.participants:
        assert investigator_scene(after, participant.actor_id).scene_id == PUBLIC_ARCHIVE_ID
        view = _view(client, sid, participant.actor_id)
        npc = next(item for item in view["canonical_projection"]["npcs"] if item["npc_id"] == NPC)
        assert npc["present_in_scene"] is True
        assert SECRET not in json.dumps(view, ensure_ascii=False)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed, sid) == after
    assert _whole(client, sid, expected_state_version=before.state_version).status_code == 409
    assert _state(client, sid) == after


def test_split_travel_keeps_destination_and_npc_claims_scoped(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1", "investigator-2"])
    before = _state(client, sid)
    event = _split(client, sid, target_scene_id=PRIVATE_VAULT_ID, keeper_override_confirmed=True,
                   public_title="海边小室", public_summary="窗外传来潮声。")
    after = _state(client, sid)
    assert event.visible_to == ["investigator-1", "investigator-2"]
    assert after.current_scene == before.current_scene
    assert after.canonical_state.npc_runtime[OTHER] == before.canonical_state.npc_runtime[OTHER]
    assert after.canonical_state.npc_runtime[NPC].visible_to == ["investigator-1", "investigator-2"]
    assert after.canonical_state.npc_runtime[NPC].active_scene_id == PRIVATE_VAULT_ID
    for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
        view = _view(client, sid, actor)
        text = json.dumps(view, ensure_ascii=False)
        assert ("海边小室" in text) is (actor in event.visible_to)
        assert (NPC in text) is (actor in event.visible_to)
        assert SECRET not in text and PRIVATE_TITLE not in text and PRIVATE_SUMMARY not in text
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state


def test_known_npc_location_is_hidden_from_stayers_after_split(client: TestClient) -> None:
    sid = _setup(client)
    _split(client, sid)
    for actor, present in (("investigator-1", True), ("investigator-3", False)):
        view = _view(client, sid, actor)
        npc = next(item for item in view["canonical_projection"]["npcs"] if item["npc_id"] == NPC)
        assert npc["present_in_scene"] is present
        if not present:
            assert npc["active_scene_id"] is None
            assert "同行人物：带路人" not in json.dumps(view, ensure_ascii=False)


def test_after_travel_investigator_can_question_same_npc_and_keeper_can_reply(client: TestClient) -> None:
    sid = _setup(client)
    _split(client, sid)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我继续问带路人：刚才提到的档案放在哪一层？",
    )).authoritative_action
    service.resolve_keeper_npc_dialogue(sid, NPC, KeeperNpcDialogueResolutionRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
        source_player_action_id=source.action_id, kind="statement",
        text="带路人指向二层木架。", dialogue_confirmed=True,
    ))
    assert _state(client, sid).npc_conversations[-1].heard_by_actor_ids == ["investigator-1", "investigator-2"]
    assert "带路人指向二层木架" not in json.dumps(_view(client, sid, "investigator-3"), ensure_ascii=False)


@pytest.mark.parametrize("changes,status", [
    ({"npc_travel_confirmed": False}, 400),
    ({"transition_confirmed": False}, 400),
    ({"accompanying_npc_ids": []}, 400),
    ({"accompanying_npc_ids": ["npc.unknown"]}, 400),
    ({"accompanying_npc_ids": [NPC, NPC]}, 422),
    ({"accompanying_npc_ids": ["  "]}, 422),
    ({"accompanying_npc_ids": ["x" * 161]}, 422),
    ({"operator_id": "investigator-1"}, 403),
    ({"expected_state_version": 1}, 409),
    ({"target_scene_id": PRIVATE_VAULT_ID}, 400),
    ({"target_scene_id": PRIVATE_VAULT_ID, "keeper_override_confirmed": True}, 400),
])
def test_rejected_travel_has_no_partial_effect(client: TestClient, changes: dict, status: int) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    response = _whole(client, sid, **changes)
    assert response.status_code == status, response.text
    assert _state(client, sid) == before


def test_private_npc_cannot_be_introduced_to_other_movers_by_travel(client: TestClient) -> None:
    sid = _setup(client, audience=["investigator-1"])
    before = _state(client, sid)
    assert _whole(client, sid).status_code == 400
    assert _state(client, sid) == before
    with pytest.raises(ValueError, match="有调查员还不认识他，请先介绍。"):
        _split(client, sid)
    assert _state(client, sid) == before


def test_remote_npc_cannot_teleport_or_be_carried_by_absent_mover(client: TestClient) -> None:
    sid = _setup(client)
    _split(client, sid)
    before = _state(client, sid)
    with pytest.raises(ValueError, match="有人不在出发的地方"):
        _split(client, sid, actor_ids=["investigator-3"], target_scene_id=PRIVATE_VAULT_ID,
               keeper_override_confirmed=True, public_title="小室", public_summary="潮湿的石室。")
    assert _state(client, sid) == before
    state = before.model_copy(deep=True)
    state.participant_attendance = {
        actor: ParticipantAttendanceState(actor_id=actor, status="absent", updated_by_operator_id=KEEPER_ID,
                                          absence_reason="已离线")
        for actor in ("investigator-1", "investigator-2")
    }
    # Validate the same domain boundary even if an attendance update races with travel.
    with pytest.raises(ValueError, match="有人不在出发的地方"):
        plan_accompanying_npcs(state, actor_ids=("investigator-1", "investigator-2"),
                              npc_ids=(NPC,), target_scene_id=PUBLIC_START_ID, confirmed=True)


def test_travel_without_selection_does_not_infer_following_from_text(client: TestClient) -> None:
    sid = _setup(client)
    response = _whole(client, sid, accompanying_npc_ids=[], npc_travel_confirmed=False, reason="带路人和我们一起去档案室。")
    assert response.status_code == 201
    after = _state(client, sid)
    assert after.canonical_state.npc_runtime[NPC].active_scene_id != PUBLIC_ARCHIVE_ID
    assert "accompanying_npc_ids" not in after.timeline[-1].structured_payload


def test_save_conflict_and_rollback_restore_people_together(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    with monkeypatch.context() as patch:
        def fail(*args: object, **kwargs: object) -> None:
            raise ConflictError("injected storage conflict")
        patch.setattr(client.app.state.session_service.repository, "save", fail)
        assert _whole(client, sid).status_code == 409
    assert _state(client, sid) == before
    assert _whole(client, sid).status_code == 201
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = _state(client, sid)
    assert restored.current_scene == before.current_scene
    assert restored.investigator_scenes == before.investigator_scenes
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime


def test_two_tabs_can_move_people_only_once(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    request = KeeperSceneTransitionRequest(**_request(client, sid))
    def save(_: int) -> str:
        try:
            client.app.state.session_service.transition_keeper_scene(sid, request)
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == ["conflict", "saved"]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1


@pytest.mark.parametrize("split", [False, True])
def test_web_forms_require_separate_npc_confirmation(client: TestClient, split: bool) -> None:
    sid = _setup(client)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert page.count('name="accompany_npc__npc.guide"') == 2
    assert page.count('name="npc_travel_confirmed"') == 2
    assert "谁跟着一起走（不勾就留在原地）" in page
    before = _state(client, sid)
    form = {"operator_id": KEEPER_ID, "expected_state_version": str(before.state_version),
            "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": "一起去查档案。",
            "transition_confirmed": "true", f"accompany_npc__{NPC}": "true"}
    if split:
        form["move_actor__investigator-1"] = "true"
    url = f"/app/sessions/{sid}/keeper/" + ("investigator-movement" if split else "scene-transition")
    assert client.post(url, data=form).status_code == 400
    assert _state(client, sid) == before
    response = client.post(url, data={**form, "npc_travel_confirmed": "true"})
    assert response.status_code == 200, response.text
    assert "同行人物：带路人" in response.text
    assert _state(client, sid).canonical_state.npc_runtime[NPC].active_scene_id == PUBLIC_ARCHIVE_ID


def test_npc_choice_labels_are_escaped_and_not_preselected(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _render_keeper_npc_travel_controls

    sid = _setup(client)
    snapshot = _state(client, sid).model_dump(mode="json")
    snapshot["scenario"]["npcs"][0]["name"] = '<script>alert("npc")</script>'
    html = _render_keeper_npc_travel_controls(snapshot)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "checked" not in html


@pytest.mark.parametrize("split", [False, True])
def test_pending_actions_must_be_explicitly_resolved_before_npc_travel(client: TestClient, split: bool) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我提议跟带路人一起去查档案。",
    )).authoritative_action
    before = _state(client, sid)
    if split:
        with pytest.raises(ConflictError):
            _split(client, sid)
    else:
        assert _whole(client, sid).status_code == 409
    assert _state(client, sid) == before
    if split:
        _split(client, sid, source_player_action_ids=[source.action_id])
    else:
        assert _whole(client, sid, source_player_action_ids=[source.action_id]).status_code == 201
    assert _state(client, sid).canonical_state.npc_runtime[NPC].active_scene_id == PUBLIC_ARCHIVE_ID


def test_escort_preserves_npc_injury_and_does_not_change_source_state(client: TestClient) -> None:
    from coc_runner.domain.canonical_state import NpcCombatStatus

    sid = _setup(client)
    state = _state(client, sid)
    injured = state.canonical_state.npc_runtime[NPC]
    injured.combat_capable = True
    injured.max_hit_points = 10
    injured.current_hit_points = 0
    injured.combat_status = NpcCombatStatus.DEFEATED
    before = state.model_dump(mode="json")
    result = plan_accompanying_npcs(state, actor_ids=("investigator-1",), npc_ids=(NPC,),
                                    target_scene_id=PUBLIC_ARCHIVE_ID, confirmed=True)
    assert state.model_dump(mode="json") == before
    assert result[NPC].current_hit_points == 0
    assert result[NPC].combat_status == NpcCombatStatus.DEFEATED
    assert result[NPC].stance == injured.stance
    assert result[NPC].active_scene_id == PUBLIC_ARCHIVE_ID
