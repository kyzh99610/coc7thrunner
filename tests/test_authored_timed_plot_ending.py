from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState, SessionStatus, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _resolve as discover, _source
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import PRIVATE, SCENE_TEXT, SKIP, TABLE_TEXT, draft_data, event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload


GATED_TITLE = "见过灯火再结案"
FALLBACK_TITLE = "改日再查"
EVENT_TITLE = "私有事件 <灯火>"


def payload(required: tuple[int, ...] = (3, 5)) -> dict[str, Any]:
    data = draft_data()
    data["timed_plot"][0]["title"] = EVENT_TITLE
    data["endings"][0].update(title=GATED_TITLE, required_timed_events=list(required))
    data["endings"].append({"key": 2, "title": FALLBACK_TITLE, "outcome": "abandoned", "epilogue": "玩家决定改日再查。"})
    return data


def start(client: TestClient, required: tuple[int, ...] = (3, 5), count: int = 4) -> str:
    authored = ScenarioAuthoringDraft.model_validate(payload(required))
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(authored))
    assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303 and state(client, sid).status == SessionStatus.ACTIVE
    return sid


def discover_clue(client: TestClient, sid: str) -> None:
    _submit(client, sid, "investigator-1", "我向在场值班员核对他愿意出示的凭条。")
    current = state(client, sid)
    response = discover(client, sid, current.keeper_id, _source(client, sid, "investigator-1"), current.scenario.clues[0].clue_id)
    assert response.status_code == 303, response.text[:600]


def end_payload(current: SessionState, index: int = 0, **changes: Any) -> dict[str, Any]:
    return {"operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "conclusion_id": current.scenario.conclusions[index].conclusion_id, "resolution_confirmed": True,
            "public_epilogue": "调查员核对了本桌可以公开的经过。", **changes}


def conclude(client: TestClient, current: SessionState, index: int = 0, **changes: Any) -> Response:
    return client.post(f"/sessions/{current.session_id}/keeper/scenario-resolution", json=end_payload(current, index, **changes))


def ending_card(client: TestClient, current: SessionState) -> str:
    title_id = current.scenario.conclusions[0].conclusion_id
    html = client.get(f"/app/sessions/{current.session_id}/keeper").text
    return html.split(f'name="conclusion_id" value="{title_id}"', 1)[1].split("</form>", 1)[0]


@pytest.mark.parametrize("refs", [[2], [3, 3], [129], [True], ["3"]])
def test_rejects_missing_duplicate_or_non_integer_timed_refs(refs: list[object]) -> None:
    data = payload()
    data["endings"][0]["required_timed_events"] = refs
    with pytest.raises(ValidationError, match="required_timed_events|必要固定事件"):
        ScenarioAuthoringDraft.model_validate(data)


def test_reference_round_trip_keeps_stable_keys_and_legacy_default() -> None:
    authored = ScenarioAuthoringDraft.model_validate(payload((5, 3)))
    fields = draft_form_values(authored)
    assert parse_draft(fields | {"ending_1_required_timed_events": "5，3"}) == authored
    for invalid in ("五、三", "1" * 641):
        with pytest.raises(ValueError, match="必要固定事件"):
            parse_draft(fields | {"ending_1_required_timed_events": invalid})
    module = authored.compile("a" * 32)
    restored = ScenarioScaffold.model_validate_json(module.model_dump_json())
    assert restored.conclusions[0].required_narrated_timed_plot_ids == [module.timed_plot[1].plan_id, module.timed_plot[0].plan_id]
    data = module.model_dump(mode="json")
    data["conclusions"][0]["required_narrated_timed_plot_ids"] = ["original.foreign.timed.5"]
    with pytest.raises(ValidationError, match="unknown timed plot event"):
        ScenarioScaffold.model_validate(data)
    legacy = ScenarioAuthoringDraft.model_validate(draft_data())
    assert "required_timed_events" not in legacy.model_dump_json()
    assert "required_narrated_timed_plot_ids" not in legacy.compile("b" * 32).model_dump_json()


def test_import_workcopy_and_export_keep_conditions_without_receipts(client: TestClient) -> None:
    authored = ScenarioAuthoringDraft.model_validate(payload())
    response = client.post("/app/scenarios/import", files={"scenario_file": ("ending.json", authored.model_dump_json().encode(), "application/json")})
    assert response.status_code == 200 and "必要固定事件（须由 Keeper 发布）" in response.text
    assert "私有事件 &lt;灯火&gt;、次晨渡口消息" in response.text
    fields = EditorForm(response.text).values
    assert fields["ending_1_required_timed_events"] == "3,5"
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        restored = resumed.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
        assert restored.status_code == 200 and parse_draft(EditorForm(restored.text).values) == authored
        assert not resumed.app.state.session_service.repository.list_sessions()
    sid = start(client)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200 and exported.json() == authored.model_dump(mode="json")
    assert "resolution_event_id" not in exported.text


@pytest.mark.parametrize("count", [1, 4])
def test_clock_alone_cannot_unlock_and_each_required_event_must_be_published(client: TestClient, count: int) -> None:
    sid = start(client, count=count)
    discover_clue(client, sid)
    initial = state(client, sid)
    assert "尚未载入" in ending_card(client, initial) and conclude(client, initial).status_code == 400
    assert state(client, sid) == initial
    assert clock(client, sid).status_code == 201
    before = state(client, sid)
    assert "尚未到点" in ending_card(client, before)
    assert client.post(event_path(before, 0), json=request_data(before)).status_code == 400
    _advance(client, sid, minutes=570)
    due = state(client, sid)
    card = ending_card(client, due)
    assert "已到点，等待 Keeper 发布" in card and 'href="#keeper-timed-plot"' in card
    assert conclude(client, due).status_code == 400
    assert client.post(event_path(due, 0), json=request_data(due)).status_code == 400
    assert state(client, sid) == due
    move(client, due, "investigator-1", 1)
    in_place = state(client, sid)
    assert client.post(event_path(in_place, 0), json=request_data(in_place, confirmed=False)).status_code == 400
    assert client.post(event_path(in_place, 0), json=request_data(in_place)).status_code == 201
    first = state(client, sid)
    missing = assess_scenario_conclusion(first, first.scenario.conclusions[0])
    assert missing.missing_narrated_timed_plot_ids == (first.timed_plot[1].plan_id,)
    assert conclude(client, first).status_code == 400
    assert client.post(event_path(first, 1), json=request_data(first, text=TABLE_TEXT)).status_code == 201
    ready = state(client, sid)
    assert ready.status == SessionStatus.ACTIVE and ready.scenario_resolution is None
    assert "条件已满足" in ending_card(client, ready)
    assert conclude(client, ready, expected_state_version=first.state_version).status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == ready
        assert "条件已满足" in ending_card(resumed, ready)
        for number in range(1, count + 1):
            actor = f"investigator-{number}"
            view = resumed.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            for output in (view.model_dump_json(), resumed.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
                assert (SCENE_TEXT in output) is (number == 1)
                assert TABLE_TEXT in output
                assert all(marker not in output for marker in (EVENT_TITLE, PRIVATE, ready.timed_plot[0].plan_id,
                                                               "required_narrated_timed_plot_ids", GATED_TITLE))
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: conclude(resumed, ready).status_code, range(2)))
        assert codes == [201, 409]
        final = state(resumed, sid)
        assert final.status == SessionStatus.COMPLETED and final.scenario_resolution.eligibility_met
        assert final.scenario_resolution.override_reason is None and final.state_version == ready.state_version + 1


@pytest.mark.parametrize("override", [False, True])
def test_skipping_leaves_explicit_alternative_or_audited_override(client: TestClient, override: bool) -> None:
    sid = start(client, (5,), count=2)
    discover_clue(client, sid)
    assert clock(client, sid).status_code == 201
    current = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert f"以下结局要求发布此事件：{GATED_TITLE}" in page
    assert client.post(event_path(current, 1), json=request_data(current, decision="skip", text=SKIP)).status_code == 201
    skipped = state(client, sid)
    assert "已跳过，不满足此结局" in ending_card(client, skipped)
    assert conclude(client, skipped).status_code == 400
    assert conclude(client, skipped, override_confirmed=True).status_code in {400, 422}
    assert state(client, sid) == skipped
    if override:
        assert conclude(client, skipped, override_confirmed=True, override_reason="玩家明确决定用另一幕收束。").status_code == 201
        resolved = state(client, sid).scenario_resolution
        assert not resolved.eligibility_met and resolved.override_reason
        assert resolved.eligibility_blockers == [f"missing_narrated_timed_plot:{skipped.timed_plot[1].plan_id}"]
    else:
        assert conclude(client, skipped, index=1).status_code == 201
        assert state(client, sid).scenario_resolution.conclusion_title == FALLBACK_TITLE


def test_event_without_clue_and_other_or_rolled_back_receipt_do_not_qualify(client: TestClient) -> None:
    sid = start(client, (5,), count=2)
    assert clock(client, sid).status_code == 201
    _advance(client, sid, minutes=570)
    move(client, state(client, sid), "investigator-1", 1)
    current = state(client, sid)
    assert client.post(event_path(current, 0), json=request_data(current)).status_code == 201
    first = state(client, sid)
    assert client.post(event_path(first, 1), json=request_data(first, text=TABLE_TEXT)).status_code == 201
    both = state(client, sid)
    ending = both.scenario.conclusions[0]
    check = assess_scenario_conclusion(both, ending)
    assert not check.eligible and check.missing_discovered_clue_ids and not check.missing_narrated_timed_plot_ids
    assert conclude(client, both).status_code == 400
    forged = both.model_copy(deep=True)
    forged.timed_plot[1].resolution_event_id = both.timed_plot[0].resolution_event_id
    assert assess_scenario_conclusion(forged, ending).missing_narrated_timed_plot_ids == (both.timed_plot[1].plan_id,)
    lost_audit = both.model_copy(update={"audit_log": []})
    assert assess_scenario_conclusion(lost_audit, ending).missing_narrated_timed_plot_ids == (both.timed_plot[1].plan_id,)
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": first.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.timed_plot[1].status == "pending" and len(restored.audit_log) >= len(both.audit_log)
    assert assess_scenario_conclusion(restored, ending).missing_narrated_timed_plot_ids == (both.timed_plot[1].plan_id,)
    assert "已到点，等待 Keeper 发布" in ending_card(client, restored)


def test_investigator_cannot_publish_or_confirm_ending_as_keeper(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'ending-timed.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = start(keeper, (5,), count=1)
        assert clock(keeper, sid).status_code == 201
        _advance(keeper, sid, minutes=570)
        current = state(keeper, sid)
        player.get(f"/app/sessions/{sid}/join")
        player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, "investigator-1")})
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        for response in (player.post(event_path(current, 1), json=request_data(current)), conclude(player, current),
                         player.get(f"/app/sessions/{sid}/keeper/module")):
            assert response.status_code == 403 and PRIVATE not in response.text and EVENT_TITLE not in response.text
        assert state(keeper, sid) == current
