from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus, CanonicalSceneStatus
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.investigator_travel_request import TRAVEL_REQUEST_KEY
from coc_runner.domain.models import KeeperInvestigatorSceneRequest, SessionState, ViewerRole
from coc_runner.domain.scene_knowledge import KeeperSceneIntroductionRequest
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_scene_transition import (
    KEEPER_ID, PRIVATE_VAULT_ID, PUBLIC_ARCHIVE_ID, PUBLIC_START_ID, _scenario,
)
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TRAVEL_TEXT = "我想独自查看那处有潮水声的记录，先问看守能否同行。"
ARRIVAL_TEXT = "看守同意后，你独自抵达档案室。"


def state(client: TestClient, sid: str) -> SessionState:
    found = client.app.state.session_service.repository.get(sid)
    assert found is not None
    return found


def start(client: TestClient, *, count: int = 4) -> SessionState:
    scenario = _scenario()
    scenario["scenes"][1]["known_to_actor_ids"] = ["investigator-1"]
    response = client.post("/sessions/start", json={
        "keeper_name": "Keeper", "keeper_id": KEEPER_ID, "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, count + 1)],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    response = client.post(f"/playtest/sessions/{sid}/keeper/lifecycle",
                           data={"operator_id": KEEPER_ID, "target_status": "active"})
    assert response.status_code == 200, response.text
    return state(client, sid)


def view(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def choose(client: TestClient, initial: SessionState, *, actor: str = "investigator-1", **fields: Any):
    sid = initial.session_id
    with _network_client(client.app) as player:
        join = f"/app/sessions/{sid}/join"
        assert player.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, actor)
        assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        return player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": initial.state_version, "action_text": TRAVEL_TEXT,
            "travel_destination_scene_id": PUBLIC_ARCHIVE_ID, "private_action": "false",
            "keep_action_draft": "true", **fields,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def approve(client: TestClient, pending: SessionState, source_id: str, **fields: Any):
    return client.post(f"/app/sessions/{pending.session_id}/keeper/investigator-movement", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        "move_actor__investigator-1": "true", "target_scene_id": PUBLIC_ARCHIVE_ID,
        f"resolve_player_action__{source_id}": "true", "transition_confirmed": "true",
        "reason": ARRIVAL_TEXT, **fields,
    }, follow_redirects=False)


def confirm(client: TestClient, pending: SessionState, source_id: str, **fields: Any):
    return client.post(f"/app/sessions/{pending.session_id}/keeper/travel-request/confirm", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        "source_player_action_id": source_id, "transition_confirmed": "true", "reason": ARRIVAL_TEXT,
        **fields,
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


@pytest.mark.parametrize("count", [1, 4])
def test_player_chooses_a_known_location_and_keeper_moves_only_the_requester(client: TestClient, count: int) -> None:
    initial = start(client, count=count)
    sid = initial.session_id
    base = f"/app/sessions/{sid}"
    page = client.get(base + "/investigator/investigator-1").text
    assert "请求前往已知地点" in page
    assert PUBLIC_ARCHIVE_ID in page and PRIVATE_VAULT_ID not in page
    if count > 1:
        peer = client.get(base + "/investigator/investigator-2").text
        assert PUBLIC_ARCHIVE_ID not in peer and "港务档案室" not in peer

    submitted = choose(client, initial)
    assert submitted.status_code == 303, submitted.text
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    assert source.structured_action[TRAVEL_REQUEST_KEY] == {
        "destination_scene_id": PUBLIC_ARCHIVE_ID, "destination_title": "港务档案室",
    }
    assert source.visible_to == ["investigator-1"]
    assert pending.current_scene == initial.current_scene
    assert pending.investigator_scenes == initial.investigator_scenes
    assert pending.canonical_state == initial.canonical_state
    assert pending.progress_state == initial.progress_state
    assert pending.character_states == initial.character_states
    assert not source.applied_effects and not source.applied_beat_transitions
    assert not pending.draft_actions
    own = client.get(base + "/investigator/investigator-1").text
    assert "请求前往：<strong>港务档案室</strong>" in own and "仍在原地点" in own
    if count > 1:
        for other in range(2, count + 1):
            projection = view(client, sid, f"investigator-{other}")
            assert all(secret not in projection for secret in (TRAVEL_TEXT, TRAVEL_REQUEST_KEY, PUBLIC_ARCHIVE_ID))
    assert choose(client, initial).status_code == 409
    assert state(client, sid) == pending

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == pending
        keeper = reopened.get(base + "/keeper").text
        assert "调查员1 请求前往 港务档案室" in keeper
        assert "确认按请求抵达" in keeper and TRAVEL_TEXT in keeper
        wrong = approve(reopened, pending, source.action_id, target_scene_id=PUBLIC_START_ID)
        assert wrong.status_code == 400 and "与调查员的请求不一致" in wrong.text
        assert confirm(reopened, pending, source.action_id, transition_confirmed="false").status_code == 400
        assert confirm(reopened, pending, source.action_id, target_scene_id=PRIVATE_VAULT_ID).status_code == 400
        assert state(reopened, sid) == pending
        result = confirm(reopened, pending, source.action_id)
        assert result.status_code == 303, result.text
        accepted = state(reopened, sid)
        assert not inspect_player_turn(accepted).source_actions
        assert investigator_scene(accepted, "investigator-1").scene_id == PUBLIC_ARCHIVE_ID
        assert accepted.current_scene == initial.current_scene
        assert ARRIVAL_TEXT in view(reopened, sid, "investigator-1")
        for other in range(2, count + 1):
            actor = f"investigator-{other}"
            assert investigator_scene(accepted, actor).scene_id == PUBLIC_START_ID
            assert ARRIVAL_TEXT not in view(reopened, sid, actor)
        assert confirm(reopened, pending, source.action_id).status_code == 409
        assert confirm(reopened, accepted, source.action_id).status_code == 409
        assert state(reopened, sid) == accepted


def test_unknown_hidden_and_other_investigators_destinations_do_not_leave_evidence(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    for actor, destination in (
        ("investigator-1", PRIVATE_VAULT_ID), ("investigator-1", "scene.missing"),
        ("investigator-1", PUBLIC_START_ID), ("investigator-2", PUBLIC_ARCHIVE_ID),
    ):
        rejected = choose(client, initial, actor=actor, travel_destination_scene_id=destination)
        assert rejected.status_code == 400 and "只能选择自己已知" in rejected.text, rejected.text
        assert "绝密潮汐祭坛" not in rejected.text
        if actor == "investigator-2":
            assert "港务档案室" not in rejected.text
        assert state(client, sid) == initial
    forged = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-1", "action_text": TRAVEL_TEXT,
        "structured_action": {"type": "free_text_action", TRAVEL_REQUEST_KEY: {
            "destination_scene_id": PRIVATE_VAULT_ID, "destination_title": "伪造名称",
        }},
    })
    assert forged.status_code == 400 and "不能由请求改写" in forged.text
    assert state(client, sid) == initial


def test_keeper_cannot_submit_a_travel_request_in_a_players_name(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    with _network_client(client.app) as keeper:
        join = f"/app/sessions/{sid}/join"
        assert keeper.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, "keeper")
        assert keeper.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        investigator = f"/app/sessions/{sid}/investigator/investigator-1"
        assert keeper.get(investigator).status_code == 200
        denied = keeper.post(investigator + "/action", data={
            "action_text": TRAVEL_TEXT, "expected_state_version": initial.state_version,
            "travel_destination_scene_id": PUBLIC_ARCHIVE_ID,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403 and "只能由调查员本人提交" in denied.text
        denied = keeper.post(f"/sessions/{sid}/player-action", json={
            "actor_id": "investigator-1", "action_text": TRAVEL_TEXT,
            "expected_state_version": initial.state_version, "travel_destination_scene_id": PUBLIC_ARCHIVE_ID,
        }, headers={"origin": LOCAL_ORIGIN})
        assert denied.status_code == 403
    assert state(client, sid) == initial


def test_forged_keeper_form_is_rejected_for_protected_investigator(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    access = client.app.state.session_role_access
    assert access.is_protected(sid)
    with _network_client(client.app) as investigator:
        join = f"/app/sessions/{sid}/join"
        assert investigator.get(join).status_code == 200
        assert investigator.post(join, data={"code": access.code_for(sid, "investigator-1")},
                                 headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        rejected = confirm(investigator, pending, source.action_id)
        assert rejected.status_code == 403, rejected.text
    assert state(client, sid) == pending


def test_locked_destination_cannot_be_opened_by_confirming_a_travel_request(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    pending.canonical_state.scene_gate_runtime[PUBLIC_ARCHIVE_ID].status = CanonicalSceneGateStatus.LOCKED
    pending.canonical_state.scene_runtime[PUBLIC_ARCHIVE_ID].status = CanonicalSceneStatus.LOCKED
    pending.canonical_state.available_scene_gate_refs.remove(PUBLIC_ARCHIVE_ID)
    pending.progress_state.revealed_scene_refs = [
        scene_id for scene_id in pending.progress_state.revealed_scene_refs if scene_id != PUBLIC_ARCHIVE_ID
    ]
    pending.scenario.scenes[1].revealed = False
    version = pending.state_version
    pending.state_version += 1
    client.app.state.session_service.repository.save(pending, reason="test_lock", expected_version=version)
    locked = state(client, sid)
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "暂不能按原请求直接抵达" in keeper and "确认按请求抵达" not in keeper
    assert confirm(client, locked, source.action_id).status_code == 409
    assert state(client, sid) == locked


def test_withdrawn_request_does_not_move_the_investigator(client: TestClient) -> None:
    initial = start(client)
    sid = initial.session_id
    assert choose(client, initial).status_code == 303
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    with _network_client(client.app) as investigator:
        join = f"/app/sessions/{sid}/join"
        assert investigator.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, "investigator-1")
        assert investigator.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                                 follow_redirects=False).status_code == 303
        withdrawn = investigator.post(f"/app/sessions/{sid}/investigator/investigator-1/action/withdraw", data={
            "source_player_action_id": source.action_id, "expected_state_version": pending.state_version,
            "reason": "我决定先留在前厅听完报告。", "withdrawal_confirmed": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert withdrawn.status_code == 303, withdrawn.status_code
    after = state(client, sid)
    assert after.investigator_scenes == initial.investigator_scenes
    assert not inspect_player_turn(after).source_actions
    assert confirm(client, after, source.action_id).status_code == 409
    assert state(client, sid) == after


def test_failed_travel_preserves_private_text_without_reselecting_destination(client: TestClient) -> None:
    initial = start(client)
    response = choose(client, initial, travel_destination_scene_id=PRIVATE_VAULT_ID)
    assert response.status_code == 400
    assert TRAVEL_TEXT in response.text
    assert 'data-live-draft-private="true"' in response.text
    assert 'name="private_action" value="true" checked' in response.text
    assert PRIVATE_VAULT_ID not in response.text
    assert state(client, initial.session_id) == initial


def group_confirm(client: TestClient, pending: SessionState, sources: list[str], **fields: Any):
    return client.post(f"/app/sessions/{pending.session_id}/keeper/travel-request/confirm-group", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        **{f"resolve_player_action__{source}": "true" for source in sources},
        "group_travel_confirmed": "true", "reason": "同意从前厅一起抵达。",
        **fields,
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def group_case(client: TestClient, *, split_origin: bool = False, split_destination: bool = False) -> SessionState:
    service = client.app.state.session_service
    if split_origin or split_destination:
        from tests.test_investigator_known_places import INN, START, _start

        sid = _start(client)
        current = state(client, sid)
        service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
            actor_ids=["investigator-2"], target_scene_id="scene.places.unrevealed" if split_origin else INN,
            reason="确认另一位调查员先去不同地点。", transition_confirmed=True,
            keeper_override_confirmed=split_origin,
        ))
        destinations = (INN, START if split_destination else INN, INN)
    else:
        initial = start(client)
        sid = initial.session_id
        service.introduce_keeper_scene(sid, PUBLIC_ARCHIVE_ID, KeeperSceneIntroductionRequest(
            operator_id=initial.keeper_id, expected_state_version=initial.state_version,
            actor_ids=["investigator-2", "investigator-3"], introduction_confirmed=True,
        ))
        destinations = (PUBLIC_ARCHIVE_ID,) * 3
    for index, destination in enumerate(destinations, start=1):
        actor = f"investigator-{index}"
        result = choose(client, state(client, sid), actor=actor,
                        travel_destination_scene_id=destination, action_text=f"私密请求正文 {actor}")
        assert result.status_code == 303, result.text[:800]
    return state(client, sid)


def test_selected_same_route_investigators_travel_together_without_sharing_sources(client: TestClient) -> None:
    pending = group_case(client)
    sid = pending.session_id
    actions = {action.actor_id: action for action in inspect_player_turn(pending).source_actions}
    selected = ("investigator-1", "investigator-2")
    source_ids = [actions[actor].action_id for actor in selected]
    ui = client.get(f"/app/sessions/{sid}/keeper").text
    assert "确认所选调查员一起抵达" in ui
    for actor in (*selected, "investigator-3", "investigator-4"):
        assert "confirm-group" not in client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    assert group_confirm(client, pending, source_ids, group_travel_confirmed="false").status_code == 400
    assert group_confirm(client, pending, source_ids, target_scene_id=PRIVATE_VAULT_ID).status_code == 400
    assert group_confirm(client, pending, source_ids[:1]).status_code == 400
    assert state(client, sid) == pending
    assert group_confirm(client, pending, source_ids).status_code == 303
    done = state(client, sid)
    assert done.state_version == pending.state_version + 1
    assert done.timeline[-1].structured_payload["source_player_action_ids"] == source_ids
    assert done.timeline[-1].visibility_scope.value == "shared_subset"
    assert done.timeline[-1].visible_to == list(selected)
    assert [item.actor_id for item in inspect_player_turn(done).source_actions] == ["investigator-3"]
    assert group_confirm(client, pending, source_ids).status_code == 409
    assert group_confirm(client, done, source_ids).status_code == 409
    assert state(client, sid) == done
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == done
        for actor in (*selected, "investigator-3", "investigator-4"):
            projection = view(resumed, sid, actor)
            assert ("同意从前厅一起抵达。" in projection) is (actor in selected)
            for source_actor, item in actions.items():
                assert (item.action_id in projection) is (source_actor == actor)
                assert (f"私密请求正文 {source_actor}" in projection) is (source_actor == actor)
            assert investigator_scene(done, actor).scene_id == (
                PUBLIC_ARCHIVE_ID if actor in selected else PUBLIC_START_ID
            )


def test_regroup_resolves_only_selected_requests_and_keeps_private_origins(client: TestClient) -> None:
    from tests.test_investigator_known_places import INN, START

    pending = group_case(client, split_origin=True)
    sid = pending.session_id
    actions = {action.actor_id: action for action in inspect_player_turn(pending).source_actions}
    first, second, third, fourth = (f"investigator-{seat}" for seat in range(1, 5))
    sources = [actions[first].action_id, actions[second].action_id]
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "一起前往：雾港码头 → 潮线旅店" in keeper
    regroup = keeper.split("分头抵达会合：潮线旅店", 1)[1].split("</details>", 1)[0]
    assert "确认所选调查员分别抵达会合" in regroup
    assert 'name="arrival_mode" value="regroup"' in regroup and " checked" not in regroup
    assert all(actions[actor].action_id in regroup for actor in (first, second, third))
    assert "调查员4" not in regroup and state(client, sid) == pending

    assert group_confirm(client, pending, sources).status_code == 409
    assert group_confirm(client, pending, sources, arrival_mode="teleport").status_code == 400
    assert group_confirm(client, pending, sources, arrival_mode="regroup", group_travel_confirmed="false").status_code == 400
    assert group_confirm(client, pending, sources, arrival_mode="regroup", target_scene_id=PRIVATE_VAULT_ID).status_code == 400
    assert state(client, sid) == pending

    reason = "你们在旅店门前会合，约好先把各自取得的证据收好。"
    assert group_confirm(client, pending, sources, arrival_mode="regroup", reason=reason).status_code == 303
    after = state(client, sid)
    assert after.state_version == pending.state_version + 1
    assert after.current_scene == pending.current_scene
    assert after.scenario.clues == pending.scenario.clues
    assert after.character_states == pending.character_states
    assert after.canonical_state.world_time_state == pending.canonical_state.world_time_state
    assert after.timeline[-1].visible_to == [first, second]
    assert after.timeline[-1].structured_payload["source_player_action_ids"] == sources
    assert "尚未发现的塔顶" not in after.timeline[-1].model_dump_json()
    assert [item.action_id for item in inspect_player_turn(after).source_actions] == [actions[third].action_id]
    assert group_confirm(client, pending, sources, arrival_mode="regroup").status_code == 409
    assert group_confirm(client, after, sources, arrival_mode="regroup").status_code == 409
    assert state(client, sid) == after

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == after
        for actor in (first, second, third, fourth):
            selected = actor in (first, second)
            assert investigator_scene(after, actor).scene_id == (INN if selected else START)
            projection = view(resumed, sid, actor)
            assert (reason in projection) is selected
            assert ("尚未发现的塔顶" in projection) is (actor == second)
            for requester, action in actions.items():
                assert (action.action_id in projection) is (actor == requester)
                assert (f"私密请求正文 {requester}" in projection) is (actor == requester)


@pytest.mark.parametrize("case", ["same-origin", "different-destination", "no-role-proof"])
def test_regroup_requires_actual_distinct_origins_and_current_authenticated_requests(client: TestClient, case: str) -> None:
    pending = group_case(client, split_origin=case == "no-role-proof", split_destination=case == "different-destination")
    if case == "no-role-proof":
        from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF

        source = inspect_player_turn(pending).source_actions[1]
        source.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
        old_version = pending.state_version
        pending.state_version += 1
        client.app.state.session_service.repository.save(pending, expected_version=old_version, reason="legacy_test")
    before = state(client, pending.session_id)
    sources = [action.action_id for action in inspect_player_turn(before).source_actions[:2]]
    assert group_confirm(client, before, sources, arrival_mode="regroup").status_code == 409
    assert state(client, pending.session_id) == before


def test_four_investigators_can_each_request_the_same_meeting_place(client: TestClient) -> None:
    from tests.test_investigator_known_places import INN

    pending = group_case(client, split_origin=True)
    assert choose(client, pending, actor="investigator-4", travel_destination_scene_id=INN).status_code == 303
    current = state(client, pending.session_id)
    actions = inspect_player_turn(current).source_actions
    assert len(actions) == 4
    assert group_confirm(client, current, [action.action_id for action in actions],
                         arrival_mode="regroup", reason="四名调查员各自到达并会合。").status_code == 303
    arrived = state(client, current.session_id)
    assert arrived.state_version == current.state_version + 1
    assert set(arrived.timeline[-1].visible_to) == {action.actor_id for action in actions}
    assert all(investigator_scene(arrived, action.actor_id).scene_id == INN for action in actions)


@pytest.mark.parametrize("withdrawn", [False, True])
def test_stale_regroup_keeps_only_a_keeper_read_only_note_and_current_choices(
    client: TestClient, withdrawn: bool,
) -> None:
    from tests.test_investigator_known_places import INN

    pending = group_case(client, split_origin=True)
    sid = pending.session_id
    actions = inspect_player_turn(pending).source_actions
    sources = [item.action_id for item in actions[:2]]
    original_reason = "只在两人都到达时说：<原计划>。"
    escaped_reason = "只在两人都到达时说：&lt;原计划&gt;。"
    access = client.app.state.session_role_access
    join_url = f"/app/sessions/{sid}/join"
    with _network_client(client.app) as keeper, _network_client(client.app) as player:
        for browser, role in ((keeper, "keeper"), (player, actions[1].actor_id)):
            assert browser.get(join_url).status_code == 200
            assert browser.post(join_url, data={"code": access.code_for(sid, role)},
                                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        if withdrawn:
            result = player.post(f"/app/sessions/{sid}/investigator/{actions[1].actor_id}/action/withdraw", data={
                "source_player_action_id": actions[1].action_id, "expected_state_version": pending.state_version,
                "reason": "我还是先留在原地。", "withdrawal_confirmed": "true",
            }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert result.status_code == 303
        else:
            assert choose(client, pending, actor="investigator-4", travel_destination_scene_id=INN).status_code == 303
        fresh = state(client, sid)
        assert fresh.state_version == pending.state_version + 1
        forbidden = group_confirm(player, pending, sources, arrival_mode="regroup", reason=original_reason)
        assert forbidden.status_code == 403 and escaped_reason not in forbidden.text

        recheck = group_confirm(keeper, pending, sources, arrival_mode="regroup", reason=original_reason)
        assert recheck.status_code == 409
        assert recheck.headers["cache-control"] == "no-store" and recheck.headers["vary"] == "Cookie"
        assert "重新核对抵达安排" in recheck.text
        assert f'<textarea readonly rows="3">{escaped_reason}</textarea>' in recheck.text
        assert original_reason not in recheck.text
        active_controls = recheck.text.split('id="keeper-travel-requests"', 1)[1].split("</main>", 1)[0]
        assert f'name="expected_state_version" value="{fresh.state_version}"' in active_controls
        assert "checked" not in active_controls and "原计划" not in active_controls
        assert (sources[1] in active_controls) is not withdrawn
        assert ("确认所选调查员分别抵达会合" in active_controls) is not withdrawn
        assert state(client, sid) == fresh
        assert all(original_reason not in view(client, sid, f"investigator-{seat}") for seat in range(1, 5))
        normal = keeper.get(f"/app/sessions/{sid}/keeper")
        assert normal.status_code == 200 and escaped_reason not in normal.text
        if withdrawn:
            assert group_confirm(keeper, fresh, sources, arrival_mode="regroup").status_code == 409
            assert state(client, sid) == fresh
        else:
            assert group_confirm(keeper, fresh, sources, arrival_mode="regroup", reason=original_reason).status_code == 303
            moved = state(client, sid)
            assert moved.state_version == fresh.state_version + 1
            assert original_reason in moved.timeline[-1].text
            assert moved.timeline[-1].visible_to == [item.actor_id for item in actions[:2]]


@pytest.mark.parametrize("mismatch", ["origin", "destination", "missing-authentication"])
def test_group_travel_requires_matching_authenticated_intents_and_is_atomic(client: TestClient, mismatch: str) -> None:
    pending = group_case(client, split_origin=mismatch == "origin", split_destination=mismatch == "destination")
    if mismatch == "missing-authentication":
        from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF
        source = inspect_player_turn(pending).source_actions[1]
        source.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
        version = pending.state_version
        pending.state_version += 1
        client.app.state.session_service.repository.save(pending, expected_version=version, reason="legacy_test")
    original = state(client, pending.session_id)
    source_ids = [item.action_id for item in inspect_player_turn(original).source_actions[:2]]
    assert group_confirm(client, original, source_ids).status_code == 409
    assert state(client, pending.session_id) == original


@pytest.mark.parametrize("regroup", [False, True])
def test_player_cannot_confirm_group_and_withdrawal_keeps_everyone_in_place(client: TestClient, regroup: bool) -> None:
    pending = group_case(client, split_origin=regroup)
    arrival_mode = "regroup" if regroup else "together"
    sid = pending.session_id
    first, second, _ = inspect_player_turn(pending).source_actions
    with _network_client(client.app) as player:
        join = f"/app/sessions/{sid}/join"
        assert player.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, first.actor_id)
        assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                           follow_redirects=False).status_code == 303
        forbidden = group_confirm(player, pending, [first.action_id, second.action_id], arrival_mode=arrival_mode)
        assert forbidden.status_code == 403
        assert "私密请求正文 investigator-2" not in forbidden.text
        assert state(client, sid) == pending
        withdrawal = player.post(f"/app/sessions/{sid}/investigator/{first.actor_id}/action/withdraw", data={
            "source_player_action_id": first.action_id, "expected_state_version": pending.state_version,
            "reason": "我决定留在前厅。", "withdrawal_confirmed": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert withdrawal.status_code == 303
    withdrawn = state(client, sid)
    assert group_confirm(client, withdrawn, [first.action_id, second.action_id], arrival_mode=arrival_mode).status_code == 409
    assert withdrawn.investigator_scenes == pending.investigator_scenes
    assert state(client, sid) == withdrawn


@pytest.mark.parametrize("regroup", [False, True])
def test_concurrent_confirmations_record_one_shared_arrival(client: TestClient, regroup: bool) -> None:
    pending = group_case(client, split_origin=regroup)
    arrival_mode = "regroup" if regroup else "together"
    sources = [action.action_id for action in inspect_player_turn(pending).source_actions[:2]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: group_confirm(client, pending, sources, arrival_mode=arrival_mode).status_code,
                                range(2)))
    assert codes == [303, 409]
    done = state(client, pending.session_id)
    assert done.state_version == pending.state_version + 1
    arrivals = [event for event in done.timeline[len(pending.timeline):]
                if event.structured_payload.get("control_type") == "investigator_scene_assignment"]
    assert len(arrivals) == 1
    assert arrivals[0].structured_payload["source_player_action_ids"] == sources


def test_repeated_fields_do_not_override_group_confirmation(client: TestClient) -> None:
    pending = group_case(client)
    sid = pending.session_id
    ids = [action.action_id for action in inspect_player_turn(pending).source_actions[:2]]
    post = client.post(f"/app/sessions/{sid}/keeper/travel-request/confirm-group",
        content=urlencode([
            ("operator_id", pending.keeper_id), ("expected_state_version", pending.state_version),
            ("reason", "预期不会保存"), ("group_travel_confirmed", "false"),
            ("group_travel_confirmed", "true"), *((f"resolve_player_action__{item}", "true") for item in ids),
        ]),
        headers={"origin": LOCAL_ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert post.status_code == 400 and "表单含重复字段" in post.text
    assert state(client, sid) == pending


@pytest.mark.parametrize("regroup", [False, True])
def test_group_cannot_skip_one_travellers_pending_check(client: TestClient, regroup: bool) -> None:
    pending = group_case(client, split_origin=regroup)
    arrival_mode = "regroup" if regroup else "together"
    original_scene = investigator_scene(pending, "investigator-1").scene_id
    sid = pending.session_id
    first, second, third = inspect_player_turn(pending).source_actions
    requested = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        "operator_id": pending.keeper_id, "expected_state_version": pending.state_version,
        "target_actor_id": first.actor_id, "source_player_action_id": first.action_id,
        "check_selection": "attribute:strength", "difficulty": "hard", "dice_modifier": "normal",
    }, follow_redirects=False)
    assert requested.status_code == 303, requested.text[:1200]
    waiting = state(client, sid)
    rejected = group_confirm(client, waiting, [first.action_id, second.action_id], arrival_mode=arrival_mode)
    assert rejected.status_code == 409
    assert "所选行动仍有待执行检定" in rejected.text
    assert state(client, sid) == waiting
    assert group_confirm(client, waiting, [second.action_id, third.action_id], arrival_mode=arrival_mode).status_code == 303
    done = state(client, sid)
    assert investigator_scene(done, first.actor_id).scene_id == original_scene
    assert [item.action_id for item in inspect_player_turn(done).source_actions] == [first.action_id]


@pytest.mark.parametrize("count", [3, 4])
def test_larger_group_can_confirm_every_independent_request_in_one_arrival(client: TestClient, count: int) -> None:
    pending = group_case(client)
    sid = pending.session_id
    if count == 4:
        client.app.state.session_service.introduce_keeper_scene(sid, PUBLIC_ARCHIVE_ID, KeeperSceneIntroductionRequest(
            operator_id=pending.keeper_id, expected_state_version=pending.state_version,
            actor_ids=["investigator-4"], introduction_confirmed=True,
        ))
        assert choose(client, state(client, sid), actor="investigator-4").status_code == 303
        pending = state(client, sid)
    sources = [action.action_id for action in inspect_player_turn(pending).source_actions]
    assert len(sources) == count
    assert group_confirm(client, pending, sources).status_code == 303
    arrived = state(client, sid)
    assert arrived.state_version == pending.state_version + 1
    assert arrived.timeline[-1].structured_payload["source_player_action_ids"] == sources
    assert not inspect_player_turn(arrived).source_actions
    for index in range(1, 5):
        actor = f"investigator-{index}"
        assert investigator_scene(arrived, actor).scene_id == (PUBLIC_ARCHIVE_ID if index <= count else PUBLIC_START_ID)
