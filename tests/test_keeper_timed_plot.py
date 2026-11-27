from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.api.web_timed_plot import event_recorded_time_label
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.timed_plot import timed_plot_is_due
from coc_runner.main import create_app
from tests.test_authored_npc_continuity import finish
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form


PRIVATE = "固定事件幕后：档案室的包裹是诱饵"
SCENE_TEXT = "档案室的墙钟敲了八下。"
TABLE_TEXT = "次晨，所有人收到渡口停航的消息。"
SKIP = "调查员已事先带走包裹，不再触发原计划。"


def draft_data() -> dict[str, Any]:
    data = draft_payload()
    data["scenes"][1]["entry_policy"] = "open"
    data["timed_plot"] = [
        {"key": 3, "scene": 2, "game_day": 2, "hour": 8, "minute": 0, "title": "档案室现场", "keeper_note": PRIVATE},
        {"key": 5, "scene": None, "game_day": 2, "hour": 9, "minute": 0, "title": "次晨渡口消息", "keeper_note": PRIVATE},
        {"key": 8, "scene": 1, "game_day": 3, "hour": 8, "minute": 0, "title": "计划中的引诱", "keeper_note": PRIVATE},
    ]
    return data


def draft() -> ScenarioAuthoringDraft:
    return ScenarioAuthoringDraft.model_validate(draft_data())


def setup(client: TestClient, count: int = 4) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(draft()))
    client.get(f"/app/sessions/{sid}/keeper")
    initial = state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text
    return sid


def request_data(current: SessionState, **changes: Any) -> dict[str, Any]:
    return {"operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "decision": "narrate", "text": SCENE_TEXT, "confirmed": True, **changes}


def event_path(current: SessionState, index: int, *, web: bool = False) -> str:
    return (f'{"/app" if web else ""}/sessions/{current.session_id}/keeper/timed-plot/'
            f'{current.timed_plot[index].plan_id}')


def move(client: TestClient, current: SessionState, actor: str, scene_index: int) -> None:
    result = client.post(f"/app/sessions/{current.session_id}/keeper/investigator-movement", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        f"move_actor__{actor}": "true", "target_scene_id": current.scenario.scenes[scene_index].scene_id,
        "reason": "在桌上确认分头调查。", "transition_confirmed": "true",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text


def test_timed_plot_authoring_round_trip_and_legacy_export() -> None:
    authored = draft()
    fields = draft_form_values(authored)
    assert fields["timed_5_scene"] == "table"
    assert parse_draft(fields) == authored
    assert [entry.scene_id for entry in authored.compile("a" * 32).timed_plot] == [
        f"original.{'a' * 32}.scene.2", None, f"original.{'a' * 32}.scene.1",
    ]
    assert "timed_plot" not in ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump_json()
    with pytest.raises(ValueError, match="选择场景或全桌"):
        parse_draft(fields | {"timed_5_scene": ""})


@pytest.mark.parametrize("changes", [{"scene": 12}, {"key": 5}, {"hour": 24}, {"minute": -1},
                                      {"game_day": True}, {"keeper_note": " "}, {"status": "narrated"}])
def test_invalid_or_runtime_values_rejected_on_import(changes: dict[str, Any]) -> None:
    data = draft_data()
    data["timed_plot"][0].update(changes)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_editor_workcopy_reopens_event_as_private_preparation(client: TestClient) -> None:
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("schedule.json", draft().model_dump_json(), "application/json")})
    assert imported.status_code == 200
    assert "固定剧情事件 · 仅 Keeper" in imported.text and PRIVATE in imported.text
    fields = EditorForm(imported.text).values
    assert parse_draft(fields) == draft()
    saved = client.post("/app/scenarios/workcopies/save", data=fields | {"timed_3_keeper_note": PRIVATE + " <script>"})
    assert saved.status_code == 200 and "&lt;script&gt;" in saved.text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        restored = restarted.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        assert restored.status_code == 200
        assert EditorForm(restored.text).values["timed_3_keeper_note"] == PRIVATE + " <script>"
        assert not restarted.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_clock_and_keeper_resolve_scene_and_table_without_automatic_effects(client: TestClient, count: int) -> None:
    sid = setup(client, count)
    assert not state(client, sid).timed_plot
    assert "确认本案起始时钟后载入事件" in client.get(f"/app/sessions/{sid}/keeper").text
    assert clock(client, sid).status_code == 201
    before = state(client, sid)
    assert [(e.game_day, e.minute_of_day) for e in before.timed_plot] == [(6, 480), (6, 540), (7, 480)]
    assert client.post(event_path(before, 0), json=request_data(before)).status_code == 400
    assert state(client, sid) == before
    assert client.post(event_path(before, 2), json=request_data(before, decision="skip", text=SKIP)).status_code == 201
    assert "recorded_world_time" not in state(client, sid).timeline[-1].model_dump(mode="json")

    _advance(client, sid, minutes=570)
    due = state(client, sid)
    assert timed_plot_is_due(due.canonical_state.world_time_state, due.timed_plot[0])
    assert due.timed_plot[0].status == "pending" and due.timed_plot[2].status == "skipped"
    assert not any(event.text == SCENE_TEXT for event in due.timeline)
    keeper_page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "2 条固定剧情事件已到点" in keeper_page
    assert "当前无人可接收现场叙事" in keeper_page
    assert client.post(event_path(due, 0), json=request_data(due)).status_code == 400
    assert state(client, sid) == due

    move(client, due, "investigator-1", 1)
    fresh = state(client, sid)
    web_data = request_data(fresh) | {"confirmed": "true"}
    stale = client.post(event_path(fresh, 0, web=True), data=web_data | {"expected_state_version": due.state_version})
    assert stale.status_code == 409 and SCENE_TEXT in stale.text and stale.headers["cache-control"] == "no-store"
    assert "当前接收者：调查员 1" in stale.text
    assert state(client, sid) == fresh
    posted = client.post(event_path(fresh, 0, web=True), data=web_data, follow_redirects=False)
    assert posted.status_code == 303 and posted.headers["location"].endswith("#keeper-timed-plot")
    published = state(client, sid)
    assert published.state_version == fresh.state_version + 1
    assert published.timed_plot[0].resolution_event_id == published.timeline[-1].event_id
    assert published.timeline[-1].visible_to == ["investigator-1"]
    assert published.timeline[-1].model_dump(mode="json")["recorded_world_time"] == {"game_day": 6, "minute_of_day": 540}
    assert published.canonical_state == fresh.canonical_state
    assert published.character_states == fresh.character_states
    assert published.progress_state == fresh.progress_state
    assert published.investigator_scenes == fresh.investigator_scenes
    assert published.authoritative_actions == fresh.authoritative_actions
    assert client.post(event_path(published, 0), json=request_data(published)).status_code == 400

    assert client.post(event_path(published, 1), json=request_data(published, text=TABLE_TEXT)).status_code == 201
    final = state(client, sid)
    assert final.timeline[-1].visibility_scope.value == "public"
    assert final.timeline[-1].recorded_world_time == published.timeline[-1].recorded_world_time
    label = "发布时游戏内时间：第 6 日 09:00"
    history = client.get(f"/app/sessions/{sid}/keeper/history", params={"q": SCENE_TEXT}).text
    assert SCENE_TEXT in history and history.count(label) == 1
    service = client.app.state.session_service
    for index in range(1, count + 1):
        actor = f"investigator-{index}"
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        recap = f"/app/sessions/{sid}/investigator/{actor}/recap"
        page = client.get(recap).text
        assert page.count(label) == (2 if index == 1 else 1)
        assert "发布时游戏内时间：第 6 日 08:00" not in page
        for output in (view, page):
            assert (SCENE_TEXT in output) is (index == 1)
            assert TABLE_TEXT in output
            assert all(secret not in output for secret in (PRIVATE, SKIP, "计划中的引诱", final.timed_plot[0].plan_id))
        entries = client.get(recap + "/export?format=json").json()["entries"]
        timed = {entry["text"]: entry["recorded_world_time"] for entry in entries if "recorded_world_time" in entry}
        assert set(timed) == ({TABLE_TEXT, SCENE_TEXT} if index == 1 else {TABLE_TEXT})
        assert list(timed.values()) == [{"game_day": 6, "minute_of_day": 540}] * len(timed)
        for file_format in ("txt", "html"):
            own = client.get(recap + "/export", params={"format": file_format}).text
            public = client.get(recap + "/export", params={"format": file_format, "scope": "public"}).text
            assert own.count(label) == len(timed)
            assert public.count(label) == 1 and TABLE_TEXT in public and SCENE_TEXT not in public
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == final
        assert "已跳过" in resumed.get(f"/app/sessions/{sid}/keeper").text
        assert resumed.get(f"/app/sessions/{sid}/keeper/module/export").json() == draft().model_dump(mode="json")


@pytest.mark.parametrize("value", [None, {"game_day": 0, "minute_of_day": 540},
                                   {"game_day": 6, "minute_of_day": True},
                                   {"game_day": 6, "minute_of_day": 540, "keeper_note": PRIVATE}])
def test_recorded_time_does_not_invent_a_clock_for_legacy_or_invalid_data(value: object) -> None:
    assert event_recorded_time_label(value, "2026-01-02T10:18:20+00:00") == "2026-01-02T10:18:20+00:00"


def test_concurrent_requests_share_a_single_resolution_and_follow_up_starts_fresh(client: TestClient) -> None:
    sid = setup(client, 2)
    assert clock(client, sid, day=7).status_code == 201
    current = state(client, sid)
    data = request_data(current, decision="skip", text=SKIP)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: client.post(event_path(current, 0), json=data).status_code, range(2)))
    assert codes == [201, 409]
    assert sum(event.structured_payload.get("type") == "keeper_timed_plot_skip" for event in state(client, sid).timeline) == 1
    finish(client, sid)
    parent = state(client, sid)
    form = _form(client, sid) | draft_form_values(draft())
    child = state(client, _create_follow_up(client, sid, form))
    assert [entry.game_day for entry in child.timed_plot] == [8, 8, 9]
    assert all(entry.status == "pending" for entry in child.timed_plot)
    assert child.timed_plot[0].plan_id != parent.timed_plot[0].plan_id
    assert state(client, sid) == parent


def test_protected_routes_deny_player_forgery_and_foreign_origin(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'timed-plot.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = setup(keeper, 2)
        assert clock(keeper, sid).status_code == 201
        current = state(keeper, sid)
        path = f"/app/sessions/{sid}/join"
        player.get(path)
        player.post(path, data={"code": app.state.session_role_access.code_for(sid, "investigator-1")})
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        data = request_data(current, decision="skip", text=SKIP)
        for web in (False, True):
            target = event_path(current, 0, web=web)
            response = player.post(target, json=data)
            assert response.status_code == 403 and PRIVATE not in response.text
            assert keeper.post(target, json=data, headers={"origin": "http://foreign.test"}).status_code == 403
        assert state(keeper, sid) == current


def test_failed_save_keeps_pending_entry_without_orphaned_receipt(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = setup(client, 1)
    assert clock(client, sid).status_code == 201
    _advance(client, sid, minutes=570)
    current = state(client, sid)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated save failure")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    with pytest.raises(RuntimeError, match="simulated save failure"):
        client.post(event_path(current, 1), json=request_data(current, text=TABLE_TEXT))
    assert state(client, sid) == current
