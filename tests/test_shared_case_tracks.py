from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.web_timed_plot import render_timed_plot_run_sheet
from coc_runner.domain.models import SessionState, ViewerRole, VisibilityScope
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from tests.test_authored_investigator_tracks import _change, _route
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_personal_timed_plot import ACTORS, ENCOUNTERS, assert_views
from tests.test_timed_track_branch import _data
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


HIDDEN = {"key": 1, "title": "雾后余烛", "maximum": 100, "initial": 67, "keeper_note": "不可通报蜡烛数量"}
PUBLIC = {"key": 2, "title": "渡船席位", "maximum": 8, "initial": 6, "public": True, "keeper_note": "秘密名单"}
BRANCH = {"track_key": 1, "threshold": 35, "below_note": "检查暗号<勿发>", "reached_note": "雾里隐藏着约定"}
REASON = "幕后变更代号·甲"


def _draft(*, individual: bool = True) -> ScenarioAuthoringDraft:
    data = _data(shared_branch=BRANCH)
    data["shared_tracks"] = [HIDDEN, PUBLIC]
    if not individual:
        data["timed_plot"][0].update(individual_narration=False, scene=None, track_branch=None)
    return ScenarioAuthoringDraft.model_validate(data)


def _start(client: TestClient, *, individual: bool = True) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=2) | draft_form_values(_draft(individual=individual)))
    url = f"/app/sessions/{sid}/keeper"
    assert client.get(url).status_code == 200
    game = state(client, sid)
    assert client.post(url + "/lifecycle", data={
        "operator_id": game.keeper_id, "expected_state_version": game.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    assert clock(client, sid).status_code == 201
    _advance(client, sid, minutes=1140)
    return sid


def _record(client: TestClient, game: SessionState, value: int, **edits: str) -> int:
    fields = {"operator_id": game.keeper_id, "expected_state_version": str(game.state_version), "track_key": "1",
              "value": str(value), "reason": REASON, "public": "false", "confirmed": "true", **edits}
    return client.post(f"/app/sessions/{game.session_id}/keeper/shared-track", data=fields, follow_redirects=False).status_code


def test_dual_track_editor_import_copy_and_export(client: TestClient) -> None:
    draft = _draft()
    compiled = draft.compile("a" * 32)
    assert export_authored_draft(compiled) == draft
    guide = render_timed_plot_run_sheet(compiled)
    assert "首次发布时的全桌计量「雾后余烛」" in guide and "私发时的个人计量「潮引」" in guide
    assert "检查暗号&lt;勿发&gt;" in guide and "<勿发>" not in guide
    form = client.post("/app/scenarios/import", files={
        "scenario_file": ("shared.json", draft.model_dump_json(), "application/json"),
    })
    assert form.status_code == 200 and "按全桌计量分支" in form.text
    assert '每人初始值<input type="number" name="track_1_initial"' in form.text
    for key in (1, 2):
        assert f'全桌共用初始值<input type="number" name="shared_{key}_initial"' in form.text
    fields = EditorForm(form.text).values
    assert fields["shared_2_public"] == "true" and not fields.get("shared_1_public")
    assert parse_draft(fields) == draft
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    loaded = client.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
    assert parse_draft(EditorForm(loaded.text).values) == draft
    with pytest.raises(ValueError, match="公开选项"):
        parse_draft(fields | {"shared_1_public": "yes"})
    with pytest.raises(ValueError, match="全桌计量"):
        parse_draft(fields | {"timed_3_shared_threshold": ""})


@pytest.mark.parametrize("bad", [
    [HIDDEN, HIDDEN], [HIDDEN | {"public": 1}], [HIDDEN | {"maximum": 0, "initial": 0}],
    [HIDDEN | {"initial": 101}], [HIDDEN | {"maximum": 34, "initial": 10}], [PUBLIC],
])
def test_rejects_invalid_shared_scope_or_reference_even_with_personal_track(bad: list[dict[str, Any]]) -> None:
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(_data(shared_branch=BRANCH) | {"shared_tracks": bad})


def test_keeper_sets_one_value_with_explicit_visibility_and_audit(client: TestClient) -> None:
    sid = _start(client)
    before = state(client, sid)
    assert _record(client, before, 34) == 303
    private = state(client, sid)
    assert private.shared_track_values == {1: 34} and not private.investigator_track_values
    assert private.timeline[-1].visibility_scope == VisibilityScope.KP_ONLY
    assert private.audit_log[-1].details["before"] == 67
    assert _record(client, private, 3, track_key="2", public="true") == 303
    current = state(client, sid)
    assert current.shared_track_values == {1: 34, 2: 3}
    assert current.audit_log[-1].details["keeper_reason"] == REASON
    assert current.timeline[-1].visibility_scope == VisibilityScope.PUBLIC
    assert current.canonical_state == before.canonical_state and current.character_states == before.character_states
    assert current.timed_plot == before.timed_plot
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "雾后余烛 · 34 / 100" in keeper and "上次登记：67 → 34" in keeper
    assert "检查暗号&lt;勿发&gt;" in keeper and REASON in keeper
    for actor in ACTORS[:2]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        visible, = view.public_shared_tracks
        assert visible.title == PUBLIC["title"] and visible.value == 3 and view.own_investigator_tracks[0].value == 2
        with _network_client(client.app) as player:
            player.headers["origin"] = LOCAL_ORIGIN
            _join(player, actor, sid)
            assert _record(player, current, 12) == 403
            path = f"/app/sessions/{sid}/investigator/{actor}"
            page = player.get(path)
            assert page.status_code == 200 and "<strong>渡船席位</strong> · 3 / 8" in page.text
            recap = player.get(path + "/recap/export?format=json&scope=public")
            assert recap.status_code == 200 and "6 → 3" in recap.text
            for response in (view.model_dump_json(), page.text, recap.text):
                assert not any(secret in response for secret in (REASON, HIDDEN["title"], HIDDEN["keeper_note"],
                               PUBLIC["keeper_note"], "检查暗号", "雾里隐藏", "shared_track_values", "shared_branch"))
    assert state(client, sid) == current


def test_stale_wrong_scope_and_malformed_records_cannot_change_any_track(client: TestClient) -> None:
    sid = _start(client)
    game = state(client, sid)
    for bad in ({"confirmed": "false"}, {"public": "true"}, {"public": ""}, {"track_key": "2"},
                {"track_key": "9"}, {"reason": " "}, {"actor_id": ACTORS[0]}):
        assert _record(client, game, 4, **bad) == 400
    for value in (-1, 101, 67):
        assert _record(client, game, value) == 400
    assert state(client, sid) == game
    assert _record(client, game, 0) == 303
    assert _record(client, game, 1) == 409
    assert state(client, sid).shared_track_values == {1: 0}


def test_one_shared_reading_across_seats_and_live_individual_values(client: TestClient) -> None:
    sid = _start(client)
    assert _record(client, state(client, sid), 0) == 303
    before = state(client, sid)
    path = event_path(before, 0)
    first = request_data(before, recipient_actor_id=ACTORS[0], text=ENCOUNTERS[0], expected_track_value=2)
    assert client.post(path, json=first).status_code == 409
    assert client.post(path, json=first | {"expected_shared_value": 67}).status_code == 409
    assert state(client, sid) == before
    assert client.post(path, json=first | {"expected_shared_value": 0}).status_code == 201
    sent = state(client, sid)
    assert sent.timed_plot[0].shared_at_delivery == 0
    assert _record(client, sent, 35) == 303
    personal = _change(state(client, sid), actor_id=ACTORS[1], value="3")
    assert client.post(_route(sid), data=personal, follow_redirects=False).status_code == 303
    next_seat = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "首次发布时全桌计量「雾后余烛」0" in page and "调查员 2 · 潮引 3" in page
    assert 'name="expected_shared_value" value="0"' in page
    second = request_data(next_seat, recipient_actor_id=ACTORS[1], text=ENCOUNTERS[1], expected_track_value=3)
    assert client.post(path, json=second | {"expected_shared_value": 35}).status_code == 409
    assert client.post("/app" + path, data=second | {
        "confirmed": "true", "expected_shared_value": "0",
    }, follow_redirects=False).status_code == 303
    final = state(client, sid)
    entry, = final.timed_plot
    assert entry.status == "narrated" and entry.shared_at_delivery == 0 and final.shared_track_values == {1: 35}
    assert entry.track_at_delivery == {ACTORS[0]: 2, ACTORS[1]: 3}
    assert_views(client.app, sid, received=2, count=2)
    assert SessionState.model_validate_json(final.model_dump_json()) == final
    for field, value in (("shared_at_delivery", None), ("shared_at_delivery", 101), ("shared_branch", BRANCH | {"threshold": 2})):
        tampered = final.model_dump(mode="json")
        tampered["timed_plot"][0][field] = value
        with pytest.raises(ValidationError, match="计量"):
            SessionState.model_validate(tampered)


def test_shared_branch_can_go_to_table_without_revealing_hidden_counter(client: TestClient) -> None:
    sid = _start(client, individual=False)
    assert _record(client, state(client, sid), 35) == 303
    game = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "当前全桌计量「雾后余烛」35（达到阈值 35）" in page and BRANCH["reached_note"] in page
    path = event_path(game, 0)
    assert client.post(path, json=request_data(game, decision="skip", expected_shared_value=35)).status_code == 400
    assert client.post(path, json=request_data(game, expected_shared_value=35, text="走廊传来钟声。")).status_code == 201
    final = state(client, sid)
    event = final.timeline[-1]
    assert event.visibility_scope == VisibilityScope.PUBLIC and event.text == "走廊传来钟声。"
    assert set(event.structured_payload) == {"type"}
    assert final.timed_plot[0].shared_at_delivery == 35 and not final.timed_plot[0].personal_receipts
    assert _record(client, final, 100) == 303
    saved = state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": saved.keeper_id, "expected_state_version": saved.state_version,
        "conclusion_id": saved.scenario.conclusions[0].conclusion_id, "public_epilogue": "本案收束。",
        "override_reason": "核对阶段结果，转入下一案。", "override_confirmed": True, "resolution_confirmed": True,
    })
    assert result.status_code == 201
    completed = state(client, sid)
    new = _draft().model_copy(update={"title": "次案不继承旧计量"})
    child_id = _create_follow_up(client, sid, _form(client, sid) | draft_form_values(new))
    assert not state(client, child_id).shared_track_values
    assert state(client, sid) == completed and completed.shared_track_values == {1: 100}
