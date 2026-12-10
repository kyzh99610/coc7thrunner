from pathlib import Path
import tomllib
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.routes.scenario_authoring import parse_draft, read_missing_rainfall
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_opening_time import activate, clock_form
from tests.test_authored_timed_plot_ending import conclude
from tests.test_bundled_authored_case import empty_store
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import confirm, state
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


EXAMPLE = "/app/scenarios/examples/missing-rainfall"
PRIVATE = "井台会把被写成「交班已完」的旧现场重演"
READER, WITNESS = "investigator-1", "investigator-2"


def setup_table(client: TestClient, count: int) -> str:
    response = client.get(EXAMPLE)
    assert response.status_code == 200
    fields = EditorForm(response.text).values
    assert parse_draft(fields) == read_missing_rainfall()
    sid = create(client, fields | {
        "keeper_name": "鹭岭主持", "financial_reference": "1920s", "campaign_era_review_confirmed": "true",
        "authoring_confirmed": "true", **{f"investigator_{i}_name": f"鹭岭调查员{i}" for i in range(1, count + 1)},
    })
    planned = state(client, sid)
    assert planned.status.value == "planned" and not planned.timed_plot and not planned.authoritative_actions
    assert planned.campaign_settings.era.value == "1920s"
    activate(client, sid)
    form = clock_form(client, sid)
    assert (form["calendar_date"], form["hour"], form["minute"]) == ("1926-10-21", "16", "40")
    set_clock = client.post(f"/app/sessions/{sid}/keeper/world-time/initialize",
                            data=form | {"time_position_confirmed": "true"}, follow_redirects=False)
    assert set_clock.status_code == 303
    return sid


def discover(client: TestClient, sid: str, actor: str, key: int, text: str) -> str:
    snapshot = state(client, sid)
    assert _submit(client, sid, actor, text).status_code == 303
    resolved = _resolve(client, sid, snapshot.keeper_id, _source(client, sid, actor),
                        snapshot.scenario.clues[key - 1].clue_id, outcome="private_to_investigator")
    assert resolved.status_code == 303 and "demo_error" not in resolved.headers["location"]
    return parse_qs(urlsplit(resolved.headers["location"]).query)["receipt_event_id"][0]


def reach(client: TestClient, sid: str, actor: str, scene_key: int, receipt: str) -> None:
    snapshot = state(client, sid)
    scene = snapshot.scenario.scenes[scene_key - 1]
    introduced = client.post(f"/app/sessions/{sid}/keeper/scenes/{scene.scene_id}/introduction", data={
        "operator_id": snapshot.keeper_id, "source_discovery_event_id": receipt,
        "expected_state_version": snapshot.state_version, "introduction_confirmed": "true",
        f"introduce_actor__{actor}": "true",
    }, follow_redirects=False)
    assert introduced.status_code == 303 and "demo_error" not in introduced.headers["location"]
    allowed = state(client, sid)
    with _network_client(client.app) as player:
        _join(player, actor, sid)
        requested = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": allowed.state_version, "action_text": "我提灯前往已经确认的地点。",
            "private_action": "true", "travel_destination_scene_id": scene.scene_id,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert requested.status_code == 303
    assert state(client, sid).investigator_scenes == allowed.investigator_scenes
    assert confirm(client, state(client, sid), _source(client, sid, actor)).status_code == 303
    assert investigator_scene(state(client, sid), actor).scene_id == scene.scene_id


def confirm_outcome(client: TestClient, sid: str, actor: str, outcome: int, action: str, narration: str) -> None:
    with _network_client(client.app) as player:
        _join(player, actor, sid)
        sent = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": state(client, sid).state_version,
            "action_text": action, "private_action": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert sent.status_code == 303
    snapshot = state(client, sid)
    recorded = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": snapshot.keeper_id, "expected_state_version": snapshot.state_version,
        "source_player_action_ids": [_source(client, sid, actor)], "confirmed_beat_id": f"{snapshot.scenario.scenario_id}.outcome.{outcome}",
        "narration_text": narration, "visibility_scope": "investigator_private", "recipient_actor_id": actor,
        "narration_confirmed": True, "beat_outcome_confirmed": True,
    })
    assert recorded.status_code == 201, recorded.text
    assert state(client, sid).authoritative_actions[-1].visible_to == [actor]


def clock_event(client: TestClient, sid: str, index: int, text: str, *, skip: bool = False) -> None:
    before = state(client, sid)
    response = client.post(event_path(before, index), json=request_data(before, text=text, decision="skip" if skip else "narrate"))
    assert response.status_code == 201, response.text


def test_sample_catalog_and_private_editable_preview_do_not_create_campaigns(client: TestClient) -> None:
    catalog = client.get("/app/scenarios/new")
    assert EXAMPLE in catalog.text and "/app/scenarios/examples/last-empty-car" in catalog.text
    assert PRIVATE not in catalog.text
    page = client.get(EXAMPLE)
    assert page.status_code == 200 and page.headers["Cache-Control"] == "no-store"
    fields = EditorForm(page.text).values
    original = read_missing_rainfall()
    assert parse_draft(fields) == original and PRIVATE in page.text
    renamed = "雨量短案 · 我的主持版"
    preview = client.post("/app/scenarios/preview", data=fields | {"title": renamed})
    assert preview.status_code == 200 and parse_draft(EditorForm(preview.text).values).title == renamed
    assert read_missing_rainfall() == original
    empty_store(client)


@pytest.mark.parametrize("count", [1, 4])
def test_correcting_the_record_requires_rescue_and_one_real_route(client: TestClient, count: int) -> None:
    sid = setup_table(client, count)
    correction_actor = READER if count == 1 else WITNESS
    gate = discover(client, sid, READER, 1, "我在接报室向林霜核对实收时刻与印章。")
    if count == 1:
        move(client, state(client, sid), READER, 2)
        discover(client, sid, READER, 2, "我区别今日的实签和旧版预印名。")
        shelf = discover(client, sid, READER, 3, "我按卷册页码查原匣编号。")
        reach(client, sid, READER, 5, shelf)
        confirm_outcome(client, sid, READER, 3, "我和登记员核对原匣并请他留存异议。",
                        "登记员已实际收存原匣与附在上面的异议。")
        reach(client, sid, READER, 4, gate)
    else:
        move(client, state(client, sid), WITNESS, 1)
        discover(client, sid, WITNESS, 2, "我辨认代班纸上的实签。")
        reach(client, sid, READER, 4, gate)
        _advance(client, sid, minutes=20)
        clock_event(client, sid, 0, "宋絮面前的旧纸带动了一格。")
        clock_event(client, sid, 1, "井边那声迟到的答话在第二级台阶下面响起。")
        confirm_outcome(client, sid, correction_actor, 2, "我请宋絮签上刚刚核对的次序。",
                        "宋絮核对留底并签了实际接收与观测的次序。")
        now = state(client, sid)
        for i, text in enumerate(("宋絮面前的旧纸带动了一格。", "井边那声迟到的答话在第二级台阶下面响起。")):
            event, = [event for event in now.timeline if event.text == text]
            assert event.visible_to == [[WITNESS], [READER]][i]
    before = state(client, sid)
    assert conclude(client, before).status_code == 400
    assert state(client, sid) == before
    confirm_outcome(client, sid, READER, 1, "我在灯光内喊齐程，让他先走到能被看清的位置。",
                    "齐程已亲自回到灯下，在场调查员核对了他的姓名和位置。")
    ready = state(client, sid)
    verdict = assess_scenario_conclusion(ready, ready.scenario.conclusions[0])
    assert verdict.eligible and verdict.satisfied_outcome_route_numbers == ((2,) if count == 1 else (1,))
    assert conclude(client, ready).status_code == 201
    final = state(client, sid)
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert state(resumed, sid) == final
        assert final.scenario_resolution.eligibility_met and not final.scenario_resolution.override_reason
        for participant in final.participants:
            view = resumed.app.state.session_service.get_session_view(
                sid, viewer_id=participant.actor_id, viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            assert PRIVATE not in view


def test_time_alone_cannot_record_a_failed_rescue(client: TestClient) -> None:
    sid = setup_table(client, 1)
    gate = discover(client, sid, READER, 1, "我核对真实接报时刻，备好灯前往观察点。")
    reach(client, sid, READER, 4, gate)
    _advance(client, sid, minutes=20)
    clock_event(client, sid, 0, "校准室没有现场调查员。", skip=True)
    clock_event(client, sid, 1, "井口响过迟来的同一句答话。")
    _advance(client, sid, minutes=20)
    clock_event(client, sid, 2, "新的记录到了，但此刻仍无法核实谁没回来。")
    before = state(client, sid)
    assert conclude(client, before, index=3).status_code == 400
    assert state(client, sid) == before
    confirm_outcome(client, sid, READER, 5, "我向 Keeper 回报在灯下亲眼看见齐程被带离。",
                    "调查员目击齐程失去接应并被带出可照明的位置。")
    assert conclude(client, state(client, sid), index=3).status_code == 201


def test_rainfall_is_in_wheel_and_windows_packaging() -> None:
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "scenarios/missing-rainfall.json" in config["tool"]["setuptools"]["package-data"]["coc_runner"]
    assert r"coc_runner\scenarios\missing-rainfall.json;coc_runner/scenarios" in (
        root / "scripts/Build-InternalLauncherExe.ps1"
    ).read_text(encoding="utf-8")
