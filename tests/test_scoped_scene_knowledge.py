from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import ScenarioScene, ViewerRole, VisibilityScope
from coc_runner.domain.scene_knowledge import (
    KeeperSceneIntroductionRequest, extended_scene_knowledge, is_scene_known_to_investigator,
)
from coc_runner.api.web_scene_knowledge import render_keeper_scene_introductions
from coc_runner.main import create_app
from coc_runner.domain.session_record import build_session_record
from tests.test_fog_harbor_multi_investigator_round import _create_session, _snapshot, _start, _submit
from tests.test_fog_harbor_opening_routes import _move, _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


MECHANISM = "scene.fog_harbor_tower_mechanism"
CAVE = "scene.fog_harbor_tide_cave"
INN = "scene.fog_harbor_inn"
EXTERIOR = "scene.fog_harbor_bell_tower"
MESSAGE = "clue.fog_harbor_unsent_message"
LEDGER = "clue.fog_harbor_missing_ledger_page"


def _scene(snapshot: dict, scene_id: str = MECHANISM) -> dict:
    return next(item for item in snapshot["scenario"]["scenes"] if item["scene_id"] == scene_id)


def _view(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


@dataclass
class Investigation:
    sid: str
    keeper: str
    actors: list[str]


def _investigation(client: TestClient) -> Investigation:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "江宁", "陈默")
    _start(client, sid, keeper)
    assert _move(client, sid, keeper, actors[:2], INN).status_code == 303
    assert _move(client, sid, keeper, actors[2:], EXTERIOR).status_code == 303
    _submit(client, sid, actors[0], "请柜员自愿出示短信核对时间。")
    assert _resolve(client, sid, keeper, _source(client, sid, actors[0]), MESSAGE,
                    outcome="shared_with_original_group").status_code == 303
    return Investigation(sid, keeper, actors)


@pytest.fixture
def private_discovery(client: TestClient) -> Investigation:
    case = _investigation(client)
    _submit(client, case.sid, case.actors[1], "在柜员允许下查看清楚可读的账册登记与压痕副本。")
    assert _resolve(client, case.sid, case.keeper, _source(client, case.sid, case.actors[1]), LEDGER,
                    outcome="shared_with_original_group").status_code == 303
    return case


def _introduction(client: TestClient, case: Investigation, actors: list[str], scene_id: str = MECHANISM,
                  **overrides: object):
    data = {
        "operator_id": case.keeper,
        "expected_state_version": _snapshot(client, case.sid)["state_version"],
        "introduction_confirmed": "true",
        **{f"introduce_actor__{actor}": "true" for actor in actors}, **overrides,
    }
    return client.post(f"/app/sessions/{case.sid}/keeper/scenes/{scene_id}/introduction",
                       data=data, follow_redirects=False)


def test_legacy_public_knowledge_and_authored_privacy_remain_independent() -> None:
    scene = ScenarioScene(title="公开地点", summary="原始地点描述", revealed=True)
    assert "known_to_actor_ids" not in scene.model_dump(mode="json")
    assert extended_scene_knowledge(scene, ("investigator-1",)) is None
    assert is_scene_known_to_investigator(scene, "investigator-4")
    scene.known_to_actor_ids = []
    assert not is_scene_known_to_investigator(scene, "investigator-1")
    scene.known_to_actor_ids = ["investigator-1"]
    assert is_scene_known_to_investigator(scene, "investigator-1")
    assert not is_scene_known_to_investigator(scene, "investigator-2")
    for scope in (VisibilityScope.KP_ONLY, VisibilityScope.SYSTEM_INTERNAL, VisibilityScope.SHARED_SUBSET):
        scene.visibility_scope = scope
        assert not is_scene_known_to_investigator(scene, "investigator-1")
    scene.visible_to = ["investigator-1"]
    assert is_scene_known_to_investigator(scene, "investigator-1")
    assert not is_scene_known_to_investigator(scene, None)


@pytest.mark.parametrize("actors", [["a", "a"], [""], [" "]])
def test_scene_knowledge_metadata_rejects_invalid_recipients(actors: list[str]) -> None:
    with pytest.raises(ValidationError):
        ScenarioScene(title="地点", summary="描述", known_to_actor_ids=actors)


def test_private_lead_unlocks_route_without_disclosing_it_to_other_group(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    state = _snapshot(client, case.sid)
    target = _scene(state)
    assert target["revealed"] is True and target["visibility_scope"] == "public"
    assert target["known_to_actor_ids"] == case.actors[:2]
    assert state["canonical_state"]["scene_gate_runtime"][MECHANISM]["status"] == "available"
    for actor in case.actors:
        payload = _view(client, case.sid, actor)
        if actor in case.actors[:2]:
            assert target["title"] in payload and target["summary"] in payload
        else:
            assert target["title"] not in payload and target["summary"] not in payload
            assert MECHANISM not in payload
        assert "known_to_actor_ids" not in payload
    assert state["current_scene"]["scene_id"] == "scene.fog_harbor_dock"
    assert state["investigator_scenes"][case.actors[2]]["scene_id"] == EXTERIOR


def test_explicit_table_wide_result_preserves_public_reveal(client: TestClient) -> None:
    case = _investigation(client)
    _submit(client, case.sid, case.actors[1], "获准查看账册，并当场向其他组传达已核对的结果。")
    response = client.post(f"/app/sessions/{case.sid}/keeper/clues/{LEDGER}/discovery-resolution", data={
        "operator_id": case.keeper, "expected_state_version": _snapshot(client, case.sid)["state_version"],
        "source_player_action_id": _source(client, case.sid, case.actors[1]),
        "no_check_required_confirmed": "true", "no_check_reason": "Keeper 已同意公开传达清楚可读的账册记录。",
        "outcome": "shared_with_party", "audience_expansion_confirmed": "true",
        "result_narration": "账册缺页与短信时间的核对结果已传给全桌。", "resolution_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303
    target = _scene(_snapshot(client, case.sid))
    assert "known_to_actor_ids" not in target
    assert all(target["summary"] in _view(client, case.sid, actor) for actor in case.actors)


def test_keeper_introduction_only_adds_selected_knowledge_not_world_progress(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    before = _snapshot(client, case.sid)
    assert _introduction(client, case, [case.actors[2]]).status_code == 303
    after = _snapshot(client, case.sid)
    assert _scene(after)["known_to_actor_ids"] == case.actors[:3]
    assert len(after["timeline"]) == len(before["timeline"]) + 1
    assert after["timeline"][-1]["visible_to"] == [case.actors[2]]
    assert after["timeline"][-1]["structured_payload"]["type"] == "keeper_scene_introduction"
    for field in ("current_scene", "investigator_scenes", "progress_state", "character_states",
                  "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert after[field] == before[field], field
    assert _scene(after)["summary"] in _view(client, case.sid, case.actors[2])
    assert _scene(after)["summary"] not in _view(client, case.sid, case.actors[3])
    # Sharing the place does not silently share the ledger that originally unlocked it.
    ledger = next(clue for clue in after["scenario"]["clues"] if clue["clue_id"] == LEDGER)
    assert ledger["text"] not in _view(client, case.sid, case.actors[2])


def test_introduction_of_unopened_place_does_not_unlock_or_move_anyone(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    before = _snapshot(client, case.sid)
    assert _introduction(client, case, [case.actors[0]], CAVE).status_code == 303
    after = _snapshot(client, case.sid)
    assert _scene(after, CAVE)["revealed"] is False
    assert after["canonical_state"]["scene_gate_runtime"][CAVE]["status"] == "locked"
    assert after["investigator_scenes"] == before["investigator_scenes"]
    assert _move(client, case.sid, case.keeper, [case.actors[0]], CAVE).status_code == 400
    assert _scene(after, CAVE)["summary"] in _view(client, case.sid, case.actors[0])
    assert _scene(after, CAVE)["summary"] not in _view(client, case.sid, case.actors[1])


@pytest.mark.parametrize("actors,overrides,status", [
    ([], {}, 400), (["outsider"], {}, 400), (["investigator-3"], {"introduction_confirmed": "false"}, 400),
    (["investigator-3"], {"expected_state_version": "1"}, 409),
    (["investigator-3"], {"operator_id": "not-keeper"}, 403),
])
def test_invalid_introductions_do_not_change_session(
    client: TestClient, private_discovery: Investigation, actors: list[str], overrides: dict, status: int,
) -> None:
    case = private_discovery
    before = _snapshot(client, case.sid)
    assert _introduction(client, case, actors, **overrides).status_code == status
    assert _snapshot(client, case.sid) == before


def test_duplicate_introduction_cannot_be_reapplied(client: TestClient, private_discovery: Investigation) -> None:
    case = private_discovery
    old_version = _snapshot(client, case.sid)["state_version"]
    assert _introduction(client, case, [case.actors[2]]).status_code == 303
    after = _snapshot(client, case.sid)
    assert _introduction(client, case, [case.actors[2]], expected_state_version=old_version).status_code == 409
    assert _introduction(client, case, [case.actors[2]]).status_code == 400
    assert _snapshot(client, case.sid) == after


def test_visiting_only_grants_visitors_knowledge_that_survives_leaving(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    assert _move(client, case.sid, case.keeper, [case.actors[2]], MECHANISM).status_code == 303
    assert _move(client, case.sid, case.keeper, [case.actors[2]], EXTERIOR).status_code == 303
    state = _snapshot(client, case.sid)
    assert _scene(state)["known_to_actor_ids"] == case.actors[:3]
    assert _scene(state)["summary"] in _view(client, case.sid, case.actors[2])
    assert _scene(state)["summary"] not in _view(client, case.sid, case.actors[3])


def test_custom_arrival_framing_never_grants_the_unreviewed_registry_description(
    client: TestClient, private_discovery: Investigation,
) -> None:
    from coc_runner.domain.models import KeeperInvestigatorSceneRequest
    case = private_discovery
    service = client.app.state.session_service
    service.move_keeper_investigators(case.sid, KeeperInvestigatorSceneRequest(
        operator_id=case.keeper, expected_state_version=_snapshot(client, case.sid)["state_version"],
        actor_ids=[case.actors[2]], target_scene_id=MECHANISM,
        public_title="楼内门厅", public_summary="面前只有一道尚未打开的检修门。",
        reason="这里只介绍门厅，机械细节尚未查明。", transition_confirmed=True,
    ))
    view = _view(client, case.sid, case.actors[2])
    assert "面前只有一道尚未打开的检修门" in view
    assert "新换过的铜销" not in view
    assert _scene(_snapshot(client, case.sid))["known_to_actor_ids"] == case.actors[:2]


def test_private_registry_and_duplicate_or_forged_confirmations_are_rejected(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    service = client.app.state.session_service
    state = service.repository.get(case.sid)
    version = state.state_version
    target = next(scene for scene in state.scenario.scenes if scene.scene_id == MECHANISM)
    target.visibility_scope = VisibilityScope.KP_ONLY
    state.state_version += 1
    service.repository.save(state, reason="test_private_room", expected_version=version)
    before = _snapshot(client, case.sid)
    assert _introduction(client, case, [case.actors[2]]).status_code == 400
    with pytest.raises(ValueError):
        service.introduce_keeper_scene(case.sid, CAVE, KeeperSceneIntroductionRequest(
            operator_id=case.keeper, expected_state_version=before["state_version"],
            actor_ids=[case.actors[2], case.actors[2]], introduction_confirmed=True,
        ))
    with pytest.raises(ValidationError):
        KeeperSceneIntroductionRequest(
            operator_id=case.keeper, expected_state_version=before["state_version"],
            actor_ids=[case.actors[2]], introduction_confirmed="true",
        )
    assert _snapshot(client, case.sid) == before


def test_readable_exports_cannot_disclose_a_scoped_place_introduction(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    assert _introduction(client, case, [case.actors[2]]).status_code == 303
    state = client.app.state.session_service.repository.get(case.sid)
    text = _scene(state.model_dump(mode="json"))["summary"]
    assert text in build_session_record(state, actor_id=case.actors[2]).model_dump_json()
    assert text not in build_session_record(state, actor_id=case.actors[3]).model_dump_json()
    assert text not in build_session_record(state).model_dump_json()


def test_restart_and_joined_player_routes_use_same_scoping(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    app = create_app(client.app.state.settings)
    before = _snapshot(client, case.sid)
    with _network_client(app) as player:
        _join(player, case.actors[2], case.sid)
        for suffix in ("", "/recap", "/case-history"):
            response = player.get(f"/app/sessions/{case.sid}/investigator/{case.actors[2]}{suffix}")
            assert response.status_code == 200
            assert _scene(before)["title"] not in response.text
            assert "新换过的铜销" not in response.text
        denied = player.post(f"/app/sessions/{case.sid}/keeper/scenes/{MECHANISM}/introduction", data={
            "operator_id": case.keeper, "expected_state_version": before["state_version"],
            f"introduce_actor__{case.actors[2]}": "true", "introduction_confirmed": "true",
        }, headers={"origin": LOCAL_ORIGIN})
        assert denied.status_code == 403
        assert _snapshot(player, case.sid) == before


def test_intro_form_previews_only_shareable_registry_description_and_requires_confirmation(
    client: TestClient, private_discovery: Investigation,
) -> None:
    case = private_discovery
    html = client.get(f"/app/sessions/{case.sid}/keeper").text
    assert "地点信息介绍" in html and "确认介绍地点" in html
    assert 'name="introduction_confirmed" value="true" required' in html
    assert "不移动人物、不解锁入口、不传递线索正文" in html
    assert _scene(_snapshot(client, case.sid))["summary"] in html


def test_completed_session_cannot_advertise_new_introduction_forms(
    client: TestClient, private_discovery: Investigation,
) -> None:
    state = _snapshot(client, private_discovery.sid)
    state["status"] = "completed"
    html = render_keeper_scene_introductions(private_discovery.sid, state)
    assert "地点资料只读" in html
    assert "<form" not in html and "确认介绍地点" not in html
