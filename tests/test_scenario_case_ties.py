from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.application.setup_seat_card import setup_card_fingerprint
from coc_runner.config import Settings
from coc_runner.domain.case_ties import CaseTieChoice, CaseTieDistribution
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_investigator_tracks import _change, _route
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_manual_investigator_creation import _draft as character_draft
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_personal_timed_plot import ACTORS, ENCOUNTERS
from tests.test_timed_track_branch import _data
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TIES = [
    {"key": 5, "title": "失约的故交", "motivation": "追查一封退信。", "prior_knowledge": "半点钟声<img src=x>",
     "keeper_note": "寄件人从未上岸", "track_key": 1, "initial": 3},
    {"key": 1, "title": "旧站值班员", "motivation": "保住值夜的工作。", "track_key": 1, "initial": 0},
    {"key": 12, "title": "沿岸写生者", "motivation": "找回丢失的速写本。"},
    {"key": 9, "title": "未到的旅客", "motivation": "查看最后一张票。"},
]


def _draft() -> ScenarioAuthoringDraft:
    return ScenarioAuthoringDraft.model_validate(_data() | {"case_ties": TIES})


def _plan(client: TestClient, count: int) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=count) | draft_form_values(_draft()))
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert keeper.status_code == 200 and 'name="case_ties_confirmed"' in keeper.text
    assert keeper.text.count('name="case_tie__') == count and "<img src=x>" not in keeper.text
    assert '<option value="1">1. 旧站值班员</option>' in keeper.text and "起始 0 / 12" in keeper.text
    return sid


def _opening(game: SessionState) -> dict[str, str]:
    choices = {f"case_tie__{actor}": choice for actor, choice in
               zip(ACTORS[:len(game.participants)], ("5", "1", "12", "skip"))}
    return {"operator_id": game.keeper_id, "target_status": "active", "case_ties_confirmed": "true",
            "expected_state_version": str(game.state_version), **choices}


def test_editor_preserves_sparse_order_private_notes_and_zero(client: TestClient) -> None:
    draft = _draft()
    assert export_authored_draft(draft.compile("f" * 32)) == draft
    page = client.post("/app/scenarios/import", files={
        "scenario_file": ("ties.json", draft.model_dump_json(), "application/json"),
    })
    assert page.status_code == 200
    assert "半点钟声&lt;img src=x&gt;" in page.text and "<img src=x>" not in page.text
    fields = EditorForm(page.text).values
    assert fields["tie_order"] == "5,1,12,9" and fields["tie_1_initial"] == "0"
    assert parse_draft(fields) == draft
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields | {"tie_5_initial": ""}))
    assert saved.status_code == 200
    backup = client.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"] + "/export")
    copy = ScenarioWorkCopy.model_validate_json(backup.content)
    with pytest.raises(ValueError, match="哪一项计数"):
        parse_draft(copy.fields)
    assert parse_draft(copy.fields | {"tie_5_initial": "3"}) == draft


@pytest.mark.parametrize("bad", [
    {"title": " 旧站值班员 "}, {"key": 1}, {"key": 13}, {"key": True}, {"motivation": " "},
    {"track_key": 2}, {"initial": 13}, {"initial": False}, {"initial": None}, {"actor_id": ACTORS[0]},
    {"repeatable": "true"}, {"repeatable": 1},
])
def test_module_cannot_assign_recipients_or_invalid_initial_values(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(_data() | {"case_ties": [TIES[0] | bad, TIES[1]]})


def test_repeatable_is_a_per_brief_opt_in_preserved_by_editor_and_workcopy(client: TestClient) -> None:
    original = _draft()
    assert "repeatable" not in original.model_dump_json()
    fields = draft_form_values(original)
    with pytest.raises(ValueError, match="开场关系"):
        parse_draft(fields | {"tie_5_repeatable": "yes"})
    draft = parse_draft(fields | {"tie_5_repeatable": "true"})
    page = client.post("/app/scenarios/import", files={
        "scenario_file": ("friends.json", draft.model_dump_json(), "application/json"),
    })
    assert page.status_code == 200 and "失约的故交 · 可以多人选" in page.text
    edited = EditorForm(page.text).values
    assert edited["tie_5_repeatable"] == "true" and "tie_1_repeatable" not in edited
    saved = client.post("/app/scenarios/workcopies/save", data=story(edited))
    assert saved.status_code == 200
    backup = client.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"] + "/export")
    assert parse_draft(ScenarioWorkCopy.model_validate_json(backup.content).fields) == draft
    del edited["tie_5_repeatable"]
    assert parse_draft(edited) == original


def test_repeated_opening_stays_private_and_tracks_are_independent(client: TestClient) -> None:
    fields = draft_form_values(_draft()) | {"tie_5_repeatable": "true"}
    sid = create(client, form_payload(count=4) | fields)
    path = f"/app/sessions/{sid}/keeper"
    assert client.get(path).text.count("5. 失约的故交 · 可以多人选</option>") == 4
    before = state(client, sid)
    form = _opening(before) | {"case_tie__" + ACTORS[1]: "5"}
    duplicate = form | {"case_tie__" + ACTORS[3]: "12", "tie_12_repeatable": "true"}
    assert client.post(path + "/lifecycle", data=duplicate).status_code == 400
    assert state(client, sid) == before
    assert client.post(path + "/lifecycle", data=form, follow_redirects=False).status_code == 303
    opened = state(client, sid)
    assert opened.case_tie_keys == {ACTORS[0]: 5, ACTORS[1]: 5, ACTORS[2]: 12}
    assert export_authored_draft(opened.scenario) == parse_draft(fields)
    assert opened.investigator_track_values == {ACTORS[0]: {1: 3}, ACTORS[1]: {1: 3}}
    assert client.post(_route(sid), data=_change(opened, value="5"), follow_redirects=False).status_code == 303
    saved = state(client, sid)
    assert saved.investigator_track_values == {ACTORS[0]: {1: 5}, ACTORS[1]: {1: 3}}
    assert SessionState.model_validate_json(saved.model_dump_json()) == saved
    tampered = saved.model_dump(mode="json")
    del tampered["scenario"]["authoring_source"]["case_ties"][0]["repeatable"]
    with pytest.raises(ValidationError, match="只能选一个人"):
        SessionState.model_validate(tampered)

    for index, actor in enumerate(ACTORS):
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        )
        content = view.model_dump_json()
        assert ("失约的故交" in content) == (index < 2)
        assert ("半点钟声" in content) == (index < 2)
        assert ("沿岸写生者" in content) == (index == 2)
        assert "寄件人从未上岸" not in content and "case_tie_keys" not in content
        assert "repeatable" not in content
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            home = f"/app/sessions/{sid}/investigator/{actor}"
            page = player.get(home)
            assert page.status_code == 200
            assert ("半点钟声&lt;img src=x&gt;" in page.text) == (index < 2)
            assert "可以多人选" not in page.text and "寄件人从未上岸" not in page.text
            public = player.get(home + "/recap/export?format=json&scope=public")
            assert public.status_code == 200
            assert "半点钟声" not in public.text and "失约的故交" not in public.text


def test_opening_requires_explicit_unique_selections_and_current_cards(client: TestClient) -> None:
    sid = _plan(client, 2)
    path = f"/app/sessions/{sid}/keeper"
    before = state(client, sid)
    form = _opening(before)
    first = "case_tie__" + ACTORS[0]
    for bad in (
        {k: v for k, v in form.items() if not k.startswith("case_tie")},
        {k: v for k, v in form.items() if k != first},
        {k: v for k, v in form.items() if k != "expected_state_version"},
        form | {"case_ties_confirmed": "false"}, form | {first: "1"}, form | {first: "7"},
        form | {first: ""}, form | {"case_tie__keeper": "skip"},
    ):
        result = client.post(path + "/lifecycle", data=bad, follow_redirects=False)
        assert result.status_code in {400, 409, 422}
    duplicate = client.post(path + "/lifecycle", content=urlencode([*form.items(), (first, "skip")]),
                            headers={"content-type": "application/x-www-form-urlencoded"})
    assert duplicate.status_code == 400
    assert state(client, sid) == before
    source = client.app.state.knowledge_service.create_manual_investigator(character_draft()).source
    assert client.post(path + "/setup-cards", data={
        "actor_id": ACTORS[0], "card": f"{source.source_id}.{setup_card_fingerprint(source)}",
        "expected_state_version": str(before.state_version), "assignment_confirmed": "true",
    }, follow_redirects=False).status_code == 303
    changed = state(client, sid)
    assert client.post(path + "/lifecycle", data=form, follow_redirects=False).status_code == 409
    assert state(client, sid) == changed and not changed.case_tie_keys
    valid = _opening(changed)
    assert client.post(path + "/lifecycle", data=valid, follow_redirects=False).status_code == 303
    active = state(client, sid)
    assert active.case_tie_keys == {ACTORS[0]: 5, ACTORS[1]: 1}
    assert client.post(path + "/lifecycle", data=valid, follow_redirects=False).status_code in {400, 409}
    assert state(client, sid) == active


def test_individual_thresholds_inform_keeper_but_never_auto_publish(client: TestClient) -> None:
    sid = _plan(client, 3)
    path = f"/app/sessions/{sid}/keeper"
    ready = state(client, sid)
    assert client.post(path + "/lifecycle", data=_opening(ready), follow_redirects=False).status_code == 303
    opened = state(client, sid)
    assert opened.investigator_track_values == {ACTORS[0]: {1: 3}, ACTORS[1]: {1: 0}}
    assert opened.canonical_state.model_dump(exclude={"scene_runtime"}) == ready.canonical_state.model_dump(
        exclude={"scene_runtime"},
    )
    assert opened.timed_plot == ready.timed_plot
    assert clock(client, sid).status_code == 201
    _advance(client, sid, minutes=1140)
    current = state(client, sid)
    assert not current.timed_plot[0].personal_receipts
    panel = client.get(path).text
    assert "调查员 1 · 潮引 3（达到 3）" in panel
    assert "调查员 2 · 潮引 0（不到 3）" in panel
    assert "调查员 3 · 潮引 2（不到 3）" in panel
    delivery = request_data(current, recipient_actor_id=ACTORS[0], text=ENCOUNTERS[0], expected_track_value=3)
    assert client.post(event_path(current, 0), json=delivery | {"expected_track_value": 2}).status_code == 409
    assert client.post(event_path(current, 0), json=delivery).status_code == 201
    assert state(client, sid).timed_plot[0].track_at_delivery == {ACTORS[0]: 3}


def _assert_private(app: FastAPI, sid: str) -> None:
    service = app.state.session_service
    for i, actor in enumerate(ACTORS):
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        if i == 3:
            assert view.own_case_tie is None
        else:
            assert view.own_case_tie.model_dump() == {
                k: v for k, v in TIES[i].items() if k in {"title", "motivation", "prior_knowledge"}
            }
        with _network_client(app) as player:
            _join(player, actor, sid)
            path = f"/app/sessions/{sid}/investigator/"
            assert player.get(path + ACTORS[(i + 1) % 4]).status_code == 403
            assert player.get(f"/app/sessions/{sid}/keeper/module/export").status_code == 403
            page = player.get(path + actor)
            assert page.status_code == 200 and _draft().hook in page.text
            assert ('id="investigator-case-tie"' in page.text) is (i != 3)
            assert ("半点钟声&lt;img src=x&gt;" in page.text) is (i == 0)
            assert "<img src=x>" not in page.text
            public = player.get(path + actor + "/recap/export?format=json&scope=public")
            assert public.status_code == 200
            for content in (page.text, view.model_dump_json(), public.text):
                assert "寄件人从未上岸" not in content and "case_tie_keys" not in content
                for index, tie in enumerate(TIES):
                    if index != i or index == 3 or content == public.text:
                        assert tie["title"] not in content and tie["motivation"] not in content


def test_private_briefs_survive_archive_and_resume_without_overwriting_play(tmp_path: Path) -> None:
    home = tmp_path / "original"
    db = home / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    app = create_app(Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper:
        keeper.headers["origin"] = LOCAL_ORIGIN
        sid = _plan(keeper, 4)
        path = f"/app/sessions/{sid}/keeper/lifecycle"
        before = state(keeper, sid)
        form = _opening(before)
        with _network_client(app) as player:
            _join(player, ACTORS[0], sid)
            player.headers["origin"] = LOCAL_ORIGIN
            assert player.post(path, data=form).status_code == 403
            assert state(keeper, sid) == before
        assert keeper.post(path, data=form, follow_redirects=False).status_code == 303
        opened = state(keeper, sid)
        assert opened.case_tie_keys == {ACTORS[0]: 5, ACTORS[1]: 1, ACTORS[2]: 12}
        assert export_authored_draft(opened.scenario) == _draft()
        _assert_private(app, sid)
        for field, value in (("case_tie_keys", {ACTORS[1]: 5, ACTORS[0]: 1, ACTORS[2]: 12}),
                             ("case_tie_keys", {}), ("investigator_track_values", {})):
            with pytest.raises(ValidationError, match="开场关系"):
                SessionState.model_validate(opened.model_dump(mode="json") | {field: value})
        assert keeper.post(_route(sid), data=_change(opened, value="5"), follow_redirects=False).status_code == 303
        assert keeper.post(path, data={
            "operator_id": before.keeper_id, "target_status": "paused",
            "expected_state_version": state(keeper, sid).state_version,
        }, follow_redirects=False).status_code == 303
        saved = state(keeper, sid)
    bundle = export_campaign_bundle(home, tmp_path / "ties.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as archive:
        copy = archive.restore().restored_path
    reopened = create_app(Settings(db_url=f"sqlite:///{copy.as_posix()}", local_llm_enabled=False))
    with _network_client(reopened) as keeper:
        keeper.headers["origin"] = LOCAL_ORIGIN
        _join(keeper, "keeper", sid)
        assert state(keeper, sid) == saved
        assert keeper.post(path, data=_opening(saved), follow_redirects=False).status_code == 400
        assert state(keeper, sid) == saved
        assert keeper.post(path, data={
            "operator_id": saved.keeper_id, "target_status": "active", "expected_state_version": saved.state_version,
        }, follow_redirects=False).status_code == 303
        resumed = state(keeper, sid)
        assert resumed.case_tie_keys == opened.case_tie_keys
        assert resumed.investigator_track_values == {ACTORS[0]: {1: 5}, ACTORS[1]: {1: 0}}
        _assert_private(reopened, sid)


def test_new_case_requires_fresh_choice_even_for_same_player(client: TestClient) -> None:
    sid = _plan(client, 1)
    initial = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data=_opening(initial),
                       follow_redirects=False).status_code == 303
    parent = state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": parent.keeper_id, "expected_state_version": parent.state_version,
        "conclusion_id": parent.scenario.conclusions[0].conclusion_id, "public_epilogue": "本局收束。",
        "override_reason": "已与玩家确认收束。", "override_confirmed": True, "resolution_confirmed": True,
    })
    assert result.status_code == 201
    child_id = _create_follow_up(client, sid, _form(client, sid) | draft_form_values(_draft()))
    child = state(client, child_id)
    assert not child.case_tie_keys and not child.investigator_track_values
    form = _opening(child) | {"case_tie__" + ACTORS[0]: "skip"}
    assert client.post(f"/app/sessions/{child_id}/keeper/lifecycle", data=form,
                       follow_redirects=False).status_code == 303
    opened = state(client, child_id)
    assert not opened.case_tie_keys and not opened.investigator_track_values
    assert state(client, sid).case_tie_keys == {ACTORS[0]: 5}


@pytest.mark.parametrize("count", (1, 3, 4))
def test_everybody_is_dealt_a_card_of_their_own_unless_somebody_picks(client: TestClient, count: int) -> None:
    sid = _plan(client, count)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert page.count('<option value="deal" selected>') == count and "开场时随机发给每人一份" in page
    before = state(client, sid)
    form = _opening(before) | {f"case_tie__{actor}": "deal" for actor in ACTORS[:count]}
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data=form, follow_redirects=False).status_code == 303
    keys = state(client, sid).case_tie_keys
    assert len(keys) == len(set(keys.values())) == count and set(keys.values()) <= {5, 1, 12, 9}


def test_what_one_of_them_has_picked_is_dealt_to_nobody_else() -> None:
    once, always = _draft().case_ties[:2], ScenarioAuthoringDraft.model_validate(_data() | {"case_ties": [*TIES[:2], TIES[2] | {"repeatable": True}]}).case_ties
    people = {"a", "b", "c", "d"}
    for _ in range(20):
        given = CaseTieDistribution(confirmed=True, choices=[CaseTieChoice(actor_id="a", tie_key=5), *(CaseTieChoice(actor_id=one, tie_key=None, dealt=True) for one in "bcd")])
        few, enough = given.resolve(once, people, {}), given.resolve(always, people, {})
        assert few["a"].key == 5 and len(few) == 2 and {tie.key for actor, tie in few.items() if actor != "a"} == {1}, "two cards for four people: two have none"
        assert sorted(tie.key for tie in enough.values()) == [1, 5, 12, 12]
    with pytest.raises(ValidationError):
        CaseTieChoice(actor_id="a", tie_key=5, dealt=True)
