from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState, VisibilityScope
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import keeper_narrated_timed_plot_ids
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import draft_data, event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

KEEPER_NOTE = "第二天黄昏的主持人专用背景：不能替调查员说出想见谁。"
ENCOUNTERS = ("海风送来亲人唱过的一句歌。", "旧习作的墨迹在潮气里松开。", "那个人提着从前的雨伞。")
ACTORS = ("investigator-1", "investigator-2", "investigator-3", "investigator-4")


def authored_data(*, scene: int | None = 1) -> dict[str, Any]:
    data = draft_data()
    data["timed_plot"] = [{
        "key": 3, "scene": scene, "game_day": 2, "hour": 18, "minute": 30,
        "title": "黄昏来客", "keeper_note": KEEPER_NOTE, "individual_narration": True, "clock_checkpoint": True,
    }]
    return data


def setup(keeper: TestClient, count: int, *, scene: int | None = 1) -> str:
    draft = ScenarioAuthoringDraft.model_validate(authored_data(scene=scene))
    keeper.get("/app/scenarios/new")
    sid = create(keeper, form_payload(count=count) | draft_form_values(draft))
    assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = state(keeper, sid)
    response = keeper.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    assert clock(keeper, sid).status_code == 201
    return sid


def publish(keeper: TestClient, game: SessionState, index: int):
    return keeper.post(event_path(game, 0), json=request_data(
        game, recipient_actor_id=ACTORS[index], text=ENCOUNTERS[index],
    ))


def assert_views(app, sid: str, *, received: int, count: int) -> None:
    for index, actor in enumerate(ACTORS[:count]):
        with _network_client(app) as player:
            _join(player, actor, sid)
            path = f"/app/sessions/{sid}/investigator/{actor}/recap"
            personal = player.get(path + "/export?format=json")
            public = player.get(path + "/export?format=json&scope=public")
            recap = player.get(path)
            for response in (personal, public, recap):
                assert response.status_code == 200
                assert KEEPER_NOTE not in response.text and "personal_receipts" not in response.text
            texts = {entry["text"] for entry in personal.json()["entries"]}
            assert texts.intersection(ENCOUNTERS) == ({ENCOUNTERS[index]} if index < received else set())
            for i, content in enumerate(ENCOUNTERS):
                assert (content in recap.text) is (i == index and index < received)
                assert content not in public.text
            if count > 1:
                other = ACTORS[(index + 1) % count]
                assert player.get(f"/app/sessions/{sid}/investigator/{other}/recap").status_code == 403
            assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403


def test_personal_event_authoring_keeps_scope_and_cannot_gate_a_party_ending(client: TestClient) -> None:
    data = authored_data()
    draft = ScenarioAuthoringDraft.model_validate(data)
    assert parse_draft(draft_form_values(draft)) == draft
    assert draft.compile("a" * 32).timed_plot[0].individual_narration
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("twilight.json", draft.model_dump_json(), "application/json"),
    })
    assert imported.status_code == 200 and "逐人私下发布" in imported.text
    fields = EditorForm(imported.text).values
    assert fields["timed_3_individual_narration"] == "true"
    assert parse_draft(fields) == draft
    with pytest.raises(ValueError, match="个人发布"):
        parse_draft(fields | {"timed_3_individual_narration": "all"})
    data["endings"][0]["required_timed_events"] = [3]
    with pytest.raises(ValidationError, match="全队结局不能以个人固定事件"):
        ScenarioAuthoringDraft.model_validate(data)


def test_solo_encounter_closes_only_after_keeper_publication(client: TestClient) -> None:
    sid = setup(client, 1, scene=None)
    future = state(client, sid)
    assert publish(client, future, 0).status_code == 400
    _advance(client, sid, minutes=1140)
    due = state(client, sid)
    assert not due.timed_plot[0].personal_receipts and due.timed_plot[0].status == "pending"
    assert client.post(event_path(due, 0), json=request_data(due)).status_code == 400
    assert state(client, sid) == due
    assert publish(client, due, 0).status_code == 201
    final = state(client, sid)
    entry, event = final.timed_plot[0], final.timeline[-1]
    assert entry.status == "narrated" and entry.personal_receipts == {ACTORS[0]: event.event_id}
    assert event.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE and event.visible_to == [ACTORS[0]]
    assert entry.resolution_event_id == event.event_id
    assert not keeper_narrated_timed_plot_ids(final)
    assert final.canonical_state == due.canonical_state and final.authoritative_actions == due.authoritative_actions
    assert publish(client, final, 0).status_code == 400 and state(client, sid) == final


def test_only_recipient_gets_a_live_update_and_other_seats_can_continue_typing(client: TestClient) -> None:
    sid = setup(client, 2, scene=None)
    _advance(client, sid, minutes=1140)
    due = state(client, sid)
    paths = [f"/app/sessions/{sid}/investigator/{actor}/live" for actor in ACTORS[:2]]
    with _network_client(client.app) as owner, _network_client(client.app) as peer:
        for player, actor in zip((owner, peer), ACTORS[:2], strict=True):
            _join(player, actor, sid)
        old_owner, old_peer = [player.get(path, params={"since_view": "0" * 64}).json()
                              for player, path in zip((owner, peer), paths, strict=True)]
        assert publish(client, due, 0).status_code == 201
        for player, path, old, receives in zip((owner, peer), paths, (old_owner, old_peer), (True, False), strict=True):
            reply = player.get(path, params={"since": old["state_version"], "since_view": old["visible_revision"]})
            assert reply.status_code == 200
            data = reply.json()
            assert data["changed"] is receives
            assert ("html" in data) is receives
            assert (ENCOUNTERS[0] in data.get("html", "")) is receives
        latest = state(client, sid)
        assert build_player_turn_token(latest) == build_player_turn_token(due)
        submitted = peer.post(f"/app/sessions/{sid}/investigator/{ACTORS[1]}/action", data={
            "expected_state_version": due.state_version, "expected_player_turn_token": build_player_turn_token(due),
            "action_text": "我查看岸边原本听见响声的位置。", "private_action": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert submitted.status_code == 303


def test_four_seat_encounters_remain_private_across_portable_restore(tmp_path: Path) -> None:
    original = tmp_path / "original"
    source_db = original / "local-data" / "campaigns.sqlite"
    source_db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{source_db.as_posix()}", local_llm_enabled=False)
    source = create_app(settings)
    with _network_client(source) as keeper:
        keeper.headers["origin"] = LOCAL_ORIGIN
        sid = setup(keeper, 4)
        _advance(keeper, sid, minutes=1140)
        before = state(keeper, sid)
        assert_views(source, sid, received=0, count=4)
        move(keeper, before, ACTORS[3], 1)
        before = state(keeper, sid)
        assert keeper.post(event_path(before, 0), json=request_data(
            before, recipient_actor_id=ACTORS[3],
        )).status_code == 400
        with _network_client(source) as player:
            player.headers["origin"] = LOCAL_ORIGIN
            _join(player, ACTORS[1], sid)
            assert publish(player, before, 1).status_code == 403
        assert state(keeper, sid) == before
        assert publish(keeper, before, 0).status_code == 201
        stale = keeper.post(event_path(before, 0, web=True), data=request_data(
            before, recipient_actor_id=ACTORS[1], text=ENCOUNTERS[1], confirmed="true",
        ))
        assert stale.status_code == 409 and ENCOUNTERS[1] in stale.text
        assert stale.headers["cache-control"] == "no-store"
        saved = state(keeper, sid)
        assert list(saved.timed_plot[0].personal_receipts) == [ACTORS[0]]
        assert saved.timed_plot[0].status == "pending"
        tampered = saved.model_dump(mode="json")
        tampered["timeline"][-1]["visible_to"] = [ACTORS[1]]
        with pytest.raises(ValidationError, match="接收者一致"):
            SessionState.model_validate(tampered)
        unrecorded = saved.model_dump(mode="json")
        unrecorded["timed_plot"][0].pop("personal_receipts")
        with pytest.raises(ValidationError, match="接收者一致"):
            SessionState.model_validate(unrecorded)
        assert_views(source, sid, received=1, count=4)

    hash_before = sha256(source_db.read_bytes()).hexdigest()
    bundle = export_campaign_bundle(original, tmp_path / "twilight.cocsave")
    restored_root = tmp_path / "restored"
    restored_root.mkdir()
    restored_db = restored_root / "local-data" / "campaigns.sqlite"
    with prepare_campaign_restore(restored_root, bundle) as copy:
        assert copy.restore().restored_path == restored_db
    restored = create_app(settings.model_copy(update={"db_url": f"sqlite:///{restored_db.as_posix()}"}))
    with _network_client(restored) as keeper:
        keeper.headers["origin"] = LOCAL_ORIGIN
        _join(keeper, "keeper", sid)
        assert state(keeper, sid) == saved
        assert_views(restored, sid, received=1, count=4)
        assert publish(keeper, saved, 0).status_code == 400
        page = keeper.get(f"/app/sessions/{sid}/keeper")
        assert "已私下发布给：调查员 1" in page.text
        assert '<option value="investigator-2">调查员 2</option>' in page.text
        assert '<option value="investigator-1">调查员 1</option>' not in page.text.partition('name="recipient_actor_id"')[2].partition("</select>")[0]
        sent = keeper.post(event_path(saved, 0, web=True), data=request_data(
            saved, recipient_actor_id=ACTORS[1], text=ENCOUNTERS[1], confirmed="true",
        ), follow_redirects=False)
        assert sent.status_code == 303
        assert publish(keeper, state(keeper, sid), 2).status_code == 201
        waiting = state(keeper, sid)
        close = keeper.post(event_path(waiting, 0), json=request_data(waiting, decision="skip", text="其余玩家不在场。"))
        assert close.status_code == 201
        final = state(keeper, sid)
        assert final.timed_plot[0].status == "skipped"
        assert tuple(final.timed_plot[0].personal_receipts) == ACTORS[:3]
        assert final.timeline[-1].visibility_scope == VisibilityScope.KP_ONLY
        assert_views(restored, sid, received=3, count=4)
    assert sha256(source_db.read_bytes()).hexdigest() == hash_before
