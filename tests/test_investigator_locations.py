from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene, plan_investigator_locations
from coc_runner.domain.models import (
    SessionState, ViewerRole, KeeperInvestigatorSceneRequest,
    StartCombatContextRequest, StartChaseRequest,
    KeeperSceneFocusRequest,
)
from coc_runner.application.session_projection_service import SessionProjectionService
from tests.test_keeper_supervised_scene_transition import (
    PRIVATE_VAULT_ID, PRIVATE_TITLE, PRIVATE_SUMMARY,
    PUBLIC_START_ID, PUBLIC_ARCHIVE_ID, _start_session, _declare_travel, _pending_action_ids,
    _transition,
)
from tests.test_keeper_supervised_group_skill_check import (
    _declare_and_check as _declare_and_check_group_skill,
    _resolve_group,
    _use_d100_rolls,
)


def _session(client: TestClient) -> SessionState:
    sid = _start_session(client, participant_count=4)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    return session


def test_split_move_preserves_peers_and_roundtrips_serialized_state(client: TestClient) -> None:
    session = _session(client)
    before = session.model_dump(mode="json")
    locations = plan_investigator_locations(
        session, actor_ids=("investigator-1", "investigator-2"), target_scene_id=PUBLIC_ARCHIVE_ID,
    )
    assert session.model_dump(mode="json") == before
    assert locations["investigator-1"].scene_id == PUBLIC_ARCHIVE_ID
    assert locations["investigator-2"].scene_id == PUBLIC_ARCHIVE_ID
    assert locations["investigator-3"].scene_id == PUBLIC_START_ID
    assert locations["investigator-4"].scene_id == PUBLIC_START_ID
    resumed = SessionState.model_validate({**before, "investigator_scenes": locations})
    resumed = SessionState.model_validate_json(resumed.model_dump_json())
    resumed.current_scene = locations["investigator-1"].model_copy(deep=True)
    assert investigator_scene(resumed, "investigator-3").scene_id == PUBLIC_START_ID
    assert investigator_scene(resumed, "investigator-1").scene_id == PUBLIC_ARCHIVE_ID
    returned = plan_investigator_locations(
        resumed, actor_ids=("investigator-1",), target_scene_id=PUBLIC_START_ID,
    )
    assert returned["investigator-1"].scene_id == PUBLIC_START_ID
    assert returned["investigator-2"].scene_id == PUBLIC_ARCHIVE_ID


def test_private_destination_needs_framing_and_does_not_copy_truth(client: TestClient) -> None:
    session = _session(client)
    with pytest.raises(ValueError, match="gate_locked"):
        plan_investigator_locations(session, actor_ids=("investigator-1",), target_scene_id=PRIVATE_VAULT_ID)
    with pytest.raises(ValueError, match="private_framing_required"):
        plan_investigator_locations(
            session, actor_ids=("investigator-1",), target_scene_id=PRIVATE_VAULT_ID,
            keeper_override_confirmed=True,
        )
    locations = plan_investigator_locations(
        session, actor_ids=("investigator-1",), target_scene_id=PRIVATE_VAULT_ID,
        keeper_override_confirmed=True, visible_title="地下石室", visible_summary="墙面传来潮水声。",
    )
    placement = locations["investigator-1"].model_dump_json()
    assert PRIVATE_TITLE not in placement
    assert PRIVATE_SUMMARY not in placement
    assert locations["investigator-1"].phase == "investigation"
    assert not next(scene for scene in session.scenario.scenes if scene.scene_id == PRIVATE_VAULT_ID).revealed


@pytest.mark.parametrize("actors", [(), ("investigator-1", "investigator-1"), ("outsider",)])
def test_invalid_split_selection_is_rejected(client: TestClient, actors: tuple[str, ...]) -> None:
    session = _session(client)
    with pytest.raises(ValueError, match="investigator_scene_"):
        plan_investigator_locations(session, actor_ids=actors, target_scene_id=PUBLIC_ARCHIVE_ID)
    assert session.investigator_scenes == {}


def test_split_snapshot_rejects_partial_or_foreign_assignments(client: TestClient) -> None:
    session = _session(client)
    snapshot = session.model_dump(mode="json")
    assert "investigator_scenes" not in snapshot
    with pytest.raises(ValidationError, match="every investigator"):
        SessionState.model_validate({**snapshot, "investigator_scenes": {"investigator-1": session.current_scene}})
    locations = plan_investigator_locations(
        session, actor_ids=("investigator-1",), target_scene_id=PUBLIC_ARCHIVE_ID,
    )
    locations["investigator-1"].scene_id = "scene-from-another-campaign"
    with pytest.raises(ValidationError, match="current scenario scenes"):
        SessionState.model_validate({**snapshot, "investigator_scenes": locations})


def test_split_views_show_own_scene_without_disclosing_peer_private_destination(client: TestClient) -> None:
    session = _session(client)
    session.investigator_scenes = plan_investigator_locations(
        session, actor_ids=("investigator-1",), target_scene_id=PRIVATE_VAULT_ID,
        keeper_override_confirmed=True, visible_title="地下石室", visible_summary="墙面传来潮水声。",
    )
    before = session.model_dump_json()
    projector = SessionProjectionService()
    own = projector.build_view(session=session, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    peer = projector.build_view(session=session, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR)
    keeper = projector.build_view(session=session, viewer_id=session.keeper_id, viewer_role=ViewerRole.KEEPER)
    assert own.current_scene.title == "地下石室"
    assert own.canonical_projection.active_scene_id == own.current_scene.scene_id
    assert PRIVATE_VAULT_ID not in own.model_dump_json()
    assert PRIVATE_TITLE not in own.model_dump_json()
    assert PRIVATE_SUMMARY not in own.model_dump_json()
    assert peer.current_scene.scene_id == PUBLIC_START_ID
    assert peer.canonical_projection.active_scene_id == PUBLIC_START_ID
    assert "地下石室" not in peer.model_dump_json()
    assert "墙面传来潮水声" not in peer.model_dump_json()
    assert keeper.current_scene.scene_id == PUBLIC_START_ID
    assert session.model_dump_json() == before


def test_keeper_split_move_persists_and_resolves_only_bound_actor(client: TestClient) -> None:
    session = _session(client)
    service = client.app.state.session_service
    first = _declare_travel(client, session.session_id, actor_index=1)
    second = _declare_travel(client, session.session_id, actor_index=2)
    before = service.repository.get(session.session_id)
    event = service.move_keeper_investigators(
        session.session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=session.keeper_id, expected_state_version=before.state_version,
            actor_ids=["investigator-1"], target_scene_id=PUBLIC_ARCHIVE_ID,
            source_player_action_ids=[first["action_id"]], reason="先去核对一页记录",
            transition_confirmed=True,
        ),
    )
    assert event.visible_to == ["investigator-1"]
    after = service.repository.get(session.session_id)
    assert after.current_scene == before.current_scene
    assert after.canonical_state == before.canonical_state
    assert after.scenario == before.scenario
    assert after.character_states == before.character_states
    assert _pending_action_ids(client, session.session_id) == {second["action_id"]}
    assert investigator_scene(after, "investigator-1").scene_id == PUBLIC_ARCHIVE_ID
    assert investigator_scene(after, "investigator-2").scene_id == PUBLIC_START_ID
    stale = KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=before.state_version,
        actor_ids=["investigator-2"], target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="陈旧标签页的提交", transition_confirmed=True,
    )
    from coc_runner.domain.errors import ConflictError
    with pytest.raises(ConflictError):
        service.move_keeper_investigators(session.session_id, stale)
    assert service.repository.get(session.session_id) == after


def test_keeper_browser_form_moves_one_investigator_and_restart_keeps_views(client: TestClient) -> None:
    session = _session(client)
    page = client.get(f"/app/sessions/{session.session_id}/keeper")
    assert page.status_code == 200
    assert "分队移动 / 汇合" in page.text
    assert 'name="move_actor__investigator-1"' in page.text
    response = client.post(
        f"/app/sessions/{session.session_id}/keeper/investigator-movement",
        data={
            "operator_id": session.keeper_id, "expected_state_version": session.state_version,
            "move_actor__investigator-1": "true", "target_scene_id": PUBLIC_ARCHIVE_ID,
            "public_title": "", "public_summary": "",
            "reason": "先到档案室等候", "transition_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert "所选调查员的位置已保存" in response.text
    from coc_runner.main import create_app
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        own = resumed.get(
            f"/sessions/{session.session_id}/state",
            params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
        ).json()
        peer = resumed.get(
            f"/sessions/{session.session_id}/state",
            params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
        ).json()
        assert own["current_scene"]["scene_id"] == PUBLIC_ARCHIVE_ID
        assert peer["current_scene"]["scene_id"] == PUBLIC_START_ID
        assert "先到档案室等候" not in str(peer)
        before = resumed.app.state.session_service.repository.get(session.session_id)
        reunited = _transition(
            resumed, session.session_id, expected_state_version=before.state_version,
            target_scene_id=PUBLIC_ARCHIVE_ID, reason="全队前往档案室汇合",
        )
        assert reunited.status_code == 201, reunited.text
        after = resumed.app.state.session_service.repository.get(session.session_id)
        assert after.investigator_scenes == {}
        for actor in after.participants:
            assert investigator_scene(after, actor.actor_id).scene_id == PUBLIC_ARCHIVE_ID


def test_move_cannot_rebase_unresolved_old_location_declarations(client: TestClient) -> None:
    session = _session(client)
    service = client.app.state.session_service
    first = _declare_travel(client, session.session_id, actor_index=1)
    peer = _declare_travel(client, session.session_id, actor_index=2)
    before = service.repository.get(session.session_id)
    request = KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=before.state_version,
        actor_ids=["investigator-1"], target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="从前厅进入档案室", transition_confirmed=True,
    )
    with pytest.raises(ConflictError, match="未裁定声明"):
        service.move_keeper_investigators(session.session_id, request)
    assert service.repository.get(session.session_id) == before
    assert _pending_action_ids(client, session.session_id) == {first["action_id"], peer["action_id"]}
    service.move_keeper_investigators(session.session_id, request.model_copy(update={
        "source_player_action_ids": [first["action_id"]],
    }))
    assert _pending_action_ids(client, session.session_id) == {peer["action_id"]}


def test_split_chase_npc_must_be_present_in_keeper_focus(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests import test_keeper_supervised_npc_social_resolution as social

    scenario = social._scenario()
    scenario["scenes"].append({
        "scene_id": PUBLIC_ARCHIVE_ID, "title": "档案室", "summary": "安静的档案室。",
        "phase": "investigation", "revealed": True,
    })
    monkeypatch.setattr(social, "_scenario", lambda: scenario)
    sid = social._start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        actor_ids=["investigator-1"], target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="独自查阅档案", transition_confirmed=True,
    ))
    moved = service.repository.get(sid)
    service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=session.keeper_id, expected_state_version=moved.state_version,
        actor_id="investigator-1", focus_confirmed=True,
    ))
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="NPC 不在"):
        service.start_chase_context(sid, StartChaseRequest(
            operator_id=session.keeper_id, expected_state_version=before.state_version,
            quarry_id=social.NPC_ID, pursuer_actor_ids=["investigator-1"], quarry_movement_rate=7,
        ))
    assert service.repository.get(sid) == before
    page = client.get(f"/app/sessions/{sid}/keeper")
    quarry_options = re.search(r'<select name="quarry_id">(.*?)</select>', page.text, re.S)
    assert quarry_options is not None
    assert social.NPC_ID not in quarry_options.group(1)
    service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=session.keeper_id, expected_state_version=before.state_version,
        actor_id="investigator-2", focus_confirmed=True,
    ))
    local = service.repository.get(sid)
    result = service.start_chase_context(sid, StartChaseRequest(
        operator_id=session.keeper_id, expected_state_version=local.state_version,
        quarry_id=social.NPC_ID, pursuer_actor_ids=["investigator-2"], quarry_movement_rate=7,
    ))
    assert result.chase_context.quarry_id == social.NPC_ID
    assert "investigator-1" not in result.chase_context.model_dump_json()


def _split_one(client: TestClient) -> SessionState:
    session = _session(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(
        session.session_id, KeeperInvestigatorSceneRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
            actor_ids=["investigator-1"], target_scene_id=PUBLIC_ARCHIVE_ID,
            reason="分队查档案", transition_confirmed=True,
        ),
    )
    return service.repository.get(session.session_id)


def test_combat_start_does_not_enlist_or_change_distant_investigator(client: TestClient) -> None:
    session = _split_one(client)
    service = client.app.state.session_service
    before_actor = session.character_states["investigator-1"].model_copy(deep=True)
    service.start_combat_context(
        session.session_id, StartCombatContextRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
        ),
    )
    after = service.repository.get(session.session_id)
    assert {entry.actor_id for entry in after.combat_context.turn_order} == {
        "investigator-2", "investigator-3", "investigator-4",
    }
    assert after.character_states["investigator-1"] == before_actor
    assert after.investigator_scenes == session.investigator_scenes


@pytest.mark.parametrize("quarry,pursuers", [
    ("investigator-1", ["investigator-2"]),
    ("investigator-2", ["investigator-1"]),
])
def test_chase_cannot_include_distant_quarry_or_pursuer(
    client: TestClient, quarry: str, pursuers: list[str],
) -> None:
    session = _split_one(client)
    service = client.app.state.session_service
    with pytest.raises(ValueError):
        service.start_chase_context(
            session.session_id, StartChaseRequest(
                operator_id=session.keeper_id, expected_state_version=session.state_version,
                quarry_id=quarry, pursuer_actor_ids=pursuers, quarry_movement_rate=7,
            ),
        )
    assert service.repository.get(session.session_id) == session


def test_local_group_can_chase_without_distant_investigator(client: TestClient) -> None:
    session = _split_one(client)
    service = client.app.state.session_service
    result = service.start_chase_context(
        session.session_id, StartChaseRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
            quarry_id="investigator-2", pursuer_actor_ids=["investigator-3", "investigator-4"],
            quarry_movement_rate=7,
        ),
    )
    assert "investigator-1" not in result.chase_context.model_dump_json()
    after = service.repository.get(session.session_id)
    assert after.character_states["investigator-1"] == session.character_states["investigator-1"]


@pytest.mark.parametrize("conflict", ["combat", "chase"])
def test_split_conflict_panels_are_scoped_to_the_local_group(
    client: TestClient, conflict: str,
) -> None:
    session = _split_one(client)
    service = client.app.state.session_service
    if conflict == "combat":
        service.start_combat_context(session.session_id, StartCombatContextRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
        ))
    else:
        service.start_chase_context(session.session_id, StartChaseRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version,
            quarry_id="investigator-2", pursuer_actor_ids=["investigator-3"],
            quarry_movement_rate=7,
        ))
    for actor, role, present in [
        ("investigator-1", "investigator", False),
        ("investigator-2", "investigator", True),
        ("investigator-4", "investigator", True),
        (session.keeper_id, "keeper", True),
    ]:
        response = client.get(f"/sessions/{session.session_id}/state", params={
            "viewer_role": role, "viewer_id": actor,
        })
        assert response.status_code == 200, response.text
        assert (response.json()[f"{conflict}_context"] is not None) is present


def test_split_social_check_cannot_resolve_an_npc_in_another_scene(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests import test_keeper_supervised_npc_social_resolution as social

    scenario = social._scenario()
    scenario["scenes"].append({
        "scene_id": PUBLIC_ARCHIVE_ID, "title": "档案室", "summary": "安静的档案室。",
        "phase": "investigation", "revealed": True,
    })
    monkeypatch.setattr(social, "_scenario", lambda: scenario)
    sid = social._start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        actor_ids=["investigator-1"], target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="独自查阅档案", transition_confirmed=True,
    ))
    moved = service.repository.get(sid)
    npc_before = moved.canonical_state.npc_runtime[social.NPC_ID].model_copy(deep=True)
    for actor_id in ("investigator-1", "investigator-2"):
        current = service.repository.get(sid)
        service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
            actor_id=actor_id, focus_confirmed=True,
        ))
        assert service.repository.get(sid).canonical_state.npc_runtime[social.NPC_ID] == npc_before
    source, receipt = social._declare_and_check(client, sid)
    before = service.repository.get(sid)
    rejected = social._resolve(
        client, sid, source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
    )
    assert rejected.status_code == 400, rejected.text
    assert service.repository.get(sid) == before
    local_source, local_receipt = social._declare_and_check(
        client, sid, actor_id="investigator-2",
    )
    accepted = social._resolve(
        client, sid, source_action_id=local_source["action_id"],
        receipt_action_id=local_receipt["action_id"],
    )
    assert accepted.status_code == 201, accepted.text
    assert source["action_id"] in social._pending_action_ids(client, sid)


def test_keeper_can_focus_the_away_group_without_moving_peers(client: TestClient) -> None:
    session = _split_one(client)
    service = client.app.state.session_service
    response = client.post(f"/app/sessions/{session.session_id}/keeper/scene-focus", data={
        "operator_id": session.keeper_id, "expected_state_version": session.state_version,
        "actor_id": "investigator-1", "focus_confirmed": "true",
    })
    assert response.status_code == 200, response.text
    after = service.repository.get(session.session_id)
    assert after.current_scene.scene_id == PUBLIC_ARCHIVE_ID
    assert after.investigator_scenes == session.investigator_scenes
    assert after.timeline == session.timeline
    assert after.authoritative_actions == session.authoritative_actions
    assert after.character_states == session.character_states
    for actor in after.participants:
        view = client.get(f"/sessions/{session.session_id}/state", params={
            "viewer_role": "investigator", "viewer_id": actor.actor_id,
        }).json()
        expected_scene = PUBLIC_ARCHIVE_ID if actor.actor_id == "investigator-1" else PUBLIC_START_ID
        assert view["current_scene"]["scene_id"] == expected_scene
        assert view["canonical_projection"]["active_scene_id"] == expected_scene
    service.start_combat_context(session.session_id, StartCombatContextRequest(
        operator_id=session.keeper_id, expected_state_version=after.state_version,
    ))
    fighting = service.repository.get(session.session_id)
    assert [actor.actor_id for actor in fighting.combat_context.turn_order] == ["investigator-1"]
    with pytest.raises((ValueError, ConflictError)):
        service.focus_keeper_investigator_scene(session.session_id, KeeperSceneFocusRequest(
            operator_id=session.keeper_id, expected_state_version=fighting.state_version,
            actor_id="investigator-2", focus_confirmed=True,
        ))
    assert service.repository.get(session.session_id) == fighting


@pytest.mark.parametrize("invalid", ["operator", "version", "actor", "confirmation"])
def test_scene_focus_rejects_invalid_requests_without_writes(
    client: TestClient, invalid: str,
) -> None:
    from coc_runner.domain.errors import ConflictError

    session = _split_one(client)
    service = client.app.state.session_service
    fields = dict(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        actor_id="investigator-1", focus_confirmed=True,
    )
    fields.update({
        "operator": {"operator_id": "investigator-1"},
        "version": {"expected_state_version": session.state_version - 1},
        "actor": {"actor_id": "unknown-actor"},
        "confirmation": {"focus_confirmed": False},
    }[invalid])
    with pytest.raises((PermissionError, ConflictError, ValueError)):
        service.focus_keeper_investigator_scene(
            session.session_id, KeeperSceneFocusRequest(**fields),
        )
    assert service.repository.get(session.session_id) == session


def test_private_group_focus_survives_restart_without_disclosing_its_framing(
    client: TestClient,
) -> None:
    from coc_runner.main import create_app

    session = _session(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(session.session_id, KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        actor_ids=["investigator-1"], target_scene_id=PRIVATE_VAULT_ID,
        public_title="地下石室", public_summary="墙面传来潮水声。",
        reason="只让先行者知道这个入口", transition_confirmed=True,
        keeper_override_confirmed=True,
    ))
    moved = service.repository.get(session.session_id)
    service.focus_keeper_investigator_scene(session.session_id, KeeperSceneFocusRequest(
        operator_id=session.keeper_id, expected_state_version=moved.state_version,
        actor_id="investigator-1", focus_confirmed=True,
    ))
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        for actor_id in ("investigator-1", "investigator-2"):
            response = resumed.get(f"/sessions/{session.session_id}/state", params={
                "viewer_role": "investigator", "viewer_id": actor_id,
            })
            assert response.status_code == 200, response.text
            body = response.json()
            assert PRIVATE_VAULT_ID not in response.text
            assert PRIVATE_TITLE not in response.text
            assert PRIVATE_SUMMARY not in response.text
            assert ("地下石室" in response.text) is (actor_id == "investigator-1")
            if actor_id == "investigator-2":
                assert body["current_scene"]["scene_id"] == PUBLIC_START_ID
        recap = resumed.get(f"/app/sessions/{session.session_id}/recap").text
        public_recap = recap.split('id="session-public-recap"', 1)[1].split("</section>", 1)[0]
        assert "地下石室" not in public_recap
        assert "只让先行者" not in public_recap


@pytest.mark.parametrize("distant_action", [
    "我检查远处的机械铜销。", "我留在码头检查远处钟楼的机械铜销。",
])
@pytest.mark.parametrize("inn_public", [False, True])
def test_split_drafts_resolve_each_group_in_its_own_scene(
    client: TestClient, distant_action: str, inn_public: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from copy import deepcopy
    from coc_runner.api.routes import playtest_setup
    from coc_runner.application.demo_play_loop import inspect_fog_harbor_demo_round
    from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
    from tests.test_fog_harbor_multi_investigator_round import (
        _create_session, _start, _submit, _prepare, _approve, _post, _snapshot,
    )

    # Exercise both an archived hidden inn and the newly public opening route.
    scenario = fog_harbor_bells_payload()
    next(scene for scene in scenario["scenes"] if scene["scene_id"] == "scene.fog_harbor_inn")["revealed"] = inn_public
    monkeypatch.setattr(playtest_setup, "fog_harbor_bells_payload", lambda: deepcopy(scenario))
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "沈砚", "许墨")
    _start(client, sid, keeper)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=keeper, expected_state_version=session.state_version,
        actor_ids=actors[:2], target_scene_id="scene.fog_harbor_inn",
        reason="分头核对旅店记录", transition_confirmed=True, keeper_override_confirmed=not inn_public,
    ))
    for actor in actors[:2]:
        _submit(client, sid, actor, "我核对旅店账册缺页。")
    for actor in actors[2:]:
        _submit(client, sid, actor, distant_action)
    before = service.repository.get(sid)
    batch = inspect_fog_harbor_demo_round(before)
    source_ids = list(batch.source_action_ids)
    mixed = _post(client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid)
    assert "demo_error=mixed-scene-selection" in mixed.headers["location"]
    assert service.repository.get(sid) == before
    inn_sources = [action.action_id for action in batch.source_actions if action.actor_id in actors[:2]]
    dock_sources = [action.action_id for action in batch.source_actions if action.actor_id in actors[2:]]
    assert len(source_ids) == 4
    own_location = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": actors[0],
    }).json()["current_scene"]
    assert own_location["title"] == "潮线旅店公共厅"
    assert own_location["scene_id"] == "scene.fog_harbor_inn"
    if not inn_public:
        known_inn = next(scene for scene in before.scenario.scenes if scene.scene_id == "scene.fog_harbor_inn")
        assert known_inn.known_to_actor_ids == actors[:2]
    peer_location = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": actors[2],
    }).json()["current_scene"]
    assert peer_location["title"] == "雾港码头"
    dock_draft = _prepare(client, sid, dock_sources)
    assert dock_draft["effects"]["clue_state_effects"] == []
    assert dock_draft["effects"]["scene_transitions"] == []
    _approve(client, sid, keeper, dock_draft)
    assert set(inspect_fog_harbor_demo_round(service.repository.get(sid)).source_action_ids) == set(inn_sources)
    response = _post(client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid, data={
        "select_draft_sources": "true", "draft_result_visibility": "shared_subset",
        **{f"draft_source__{source}": "true" for source in inn_sources},
    })
    assert "demo_result=draft-prepared" in response.headers["location"]
    inn_draft = next(draft for draft in _snapshot(client, sid)["draft_actions"] if draft["review_status"] == "pending")
    assert [effect["clue_id"] for effect in inn_draft["effects"]["clue_state_effects"]] == [
        "clue.fog_harbor_missing_ledger_page",
    ]
    assert inn_draft["effects"]["scene_transitions"] == []
    assert "潮线旅店公共厅" in inn_draft["draft_text"]
    _approve(client, sid, keeper, inn_draft)
    after = service.repository.get(sid)
    assert after.investigator_scenes == before.investigator_scenes
    assert after.current_scene == before.current_scene
    assert not inspect_fog_harbor_demo_round(after).source_actions
    own = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": actors[0],
    }).text
    peer = client.get(f"/sessions/{sid}/state", params={
        "viewer_role": "investigator", "viewer_id": actors[2],
    }).text
    assert inn_draft["draft_text"] in own
    assert inn_draft["draft_text"] not in peer


def test_manual_clue_resolution_uses_source_actor_location_not_keeper_focus(
    client: TestClient,
) -> None:
    from tests import test_keeper_supervised_clue_discovery_resolution as clues

    sid = clues._start_session(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        actor_ids=["investigator-1"], target_scene_id=clues.FUTURE_SCENE_ID,
        reason="先行检查绳索", public_title="楼上空间", public_summary="面前悬着旧绳索。",
        transition_confirmed=True, keeper_override_confirmed=True,
    ))
    source, receipt = clues._declare_and_check(client, sid, action_text="我检查旧绳索。")
    checked = service.repository.get(sid)
    remote = clues._resolve(client, sid, source_action_id=source["action_id"], receipt_action_id=receipt["action_id"])
    assert remote.status_code == 400, remote.text
    assert service.repository.get(sid) == checked
    own = clues._resolve(
        client, sid, source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
        clue_id=clues.FUTURE_CLUE_ID, outcome="private_to_investigator", narration="你在绳索上发现了新磨痕。",
    )
    assert own.status_code == 201, own.text
    after = service.repository.get(sid)
    assert after.current_scene == checked.current_scene
    assert after.investigator_scenes == checked.investigator_scenes
    for actor_id in ("investigator-1", "investigator-2"):
        view = client.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": actor_id})
        assert ("新磨痕" in view.text) is (actor_id == "investigator-1")


def test_group_skill_check_is_scoped_to_one_keeper_focus_scene(
    client: TestClient,
) -> None:
    session = _session(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(
        session.session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=session.keeper_id,
            expected_state_version=session.state_version,
            actor_ids=["investigator-1", "investigator-2"],
            target_scene_id=PUBLIC_ARCHIVE_ID,
            reason="两人去档案室协作查阅",
            transition_confirmed=True,
        ),
    )
    _use_d100_rolls(client, 20, 30, 40, 50)
    records = [
        _declare_and_check_group_skill(
            client,
            session.session_id,
            actor_index=index,
        )
        for index in range(1, 5)
    ]
    receipts = [record[1]["action_id"] for record in records]
    before = service.repository.get(session.session_id)
    assert before is not None

    mixed_scene = _resolve_group(
        client,
        session.session_id,
        receipt_ids=[receipts[0], receipts[2]],
        mode="any_success",
        expected_state_version=before.state_version,
    )
    assert mixed_scene.status_code == 400, mixed_scene.text
    assert "同一地点" in mixed_scene.text
    assert service.repository.get(session.session_id) == before

    distant_group = _resolve_group(
        client,
        session.session_id,
        receipt_ids=receipts[:2],
        mode="any_success",
        expected_state_version=before.state_version,
    )
    assert distant_group.status_code == 400, distant_group.text
    assert "当前主持地点" in distant_group.text
    assert service.repository.get(session.session_id) == before

    page = client.get(f"/app/sessions/{session.session_id}/keeper")
    assert page.status_code == 200, page.text
    assert "当前主持地点" in page.text
    assert "档案室" in page.text
    for receipt_id in receipts[:2]:
        assert re.search(
            rf'name="group_skill_check_receipt__{re.escape(receipt_id)}"[^>]*disabled',
            page.text,
        )
    for receipt_id in receipts[2:]:
        assert not re.search(
            rf'name="group_skill_check_receipt__{re.escape(receipt_id)}"[^>]*disabled',
            page.text,
        )

    service.focus_keeper_investigator_scene(
        session.session_id,
        KeeperSceneFocusRequest(
            operator_id=session.keeper_id,
            expected_state_version=before.state_version,
            actor_id="investigator-1",
            focus_confirmed=True,
        ),
    )
    focused = service.repository.get(session.session_id)
    accepted = _resolve_group(
        client,
        session.session_id,
        receipt_ids=receipts[:2],
        mode="any_success",
        expected_state_version=focused.state_version,
    )
    assert accepted.status_code == 201, accepted.text
    payload = accepted.json()["authoritative_action"]["structured_action"]
    assert payload["participants_colocated"] is True
    assert payload["keeper_focus_confirmed"] is True
    after = service.repository.get(session.session_id)
    assert after.investigator_scenes == focused.investigator_scenes
