from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from tests.helpers import story
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _move, _resolve, _source
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload


THIRD_METHOD = "查看值夜手写班次 <未整理>"
FOURTH_METHOD = "在旧仓请档案员核对木箱上的编号"


def four_paths() -> dict[str, Any]:
    data = draft_payload()
    data["scenes"][1].update(entry_policy="open")
    data["scenes"][2].update(entry_policy="open", title="堤岸值夜室")
    data["scenes"].extend([
        dict(data["scenes"][2], key=4, title="封闭的缆车终点", entry_policy="clues", required_clues=[1]),
        dict(data["scenes"][2], key=5, title="与凭条无关的零件铺"),
    ])
    data["clues"][0]["additional_sources"] = [
        {"scene": 3, "method": THIRD_METHOD}, {"scene": 2, "method": FOURTH_METHOD},
    ]
    return data


def test_source_round_trip_reuses_one_clue_and_legacy_has_no_extra_key() -> None:
    draft = ScenarioAuthoringDraft.model_validate(four_paths())
    fields = draft_form_values(draft)
    assert fields["clue_1_additional_sources"] == f"3｜{THIRD_METHOD}\n2｜{FOURTH_METHOD}"
    assert parse_draft(fields | {"clue_1_additional_sources": f"3 | {THIRD_METHOD}\r\n2 ｜ {FOURTH_METHOD}"}) == draft
    scaffold = ScenarioScaffold.model_validate_json(draft.compile("a" * 32).model_dump_json())
    assert export_authored_draft(scaffold) == draft
    clue, = scaffold.clues
    assert clue.alternate_paths == [draft.clues[0].primary_method, draft.clues[0].alternate_method, THIRD_METHOD, FOURTH_METHOD]
    assert [index for index, scene in enumerate(scaffold.scenes, 1) if clue.clue_id in scene.linked_clue_ids] == [1, 2, 3]
    assert scaffold.scenes[1].linked_clue_ids.count(clue.clue_id) == 1
    old = ScenarioAuthoringDraft.model_validate(draft_payload())
    assert "additional_sources" not in old.model_dump_json()
    assert len(old.compile("b" * 32).clues[0].alternate_paths) == 2


@pytest.mark.parametrize(("source", "message"), [
    ({"scene": 4}, "核心线索"), ({"scene": 6}, "能找到的地方还没写"),
    ({"scene": "3"}, "valid integer"), ({"scene": True}, "valid integer"),
    ({"scene": 0}, "greater than"), ({"scene": 33}, "less than"),
    ({"method": " "}, "at least 1"), ({"method": "今夜\n明早"}, "match pattern"),
    ({"method": FOURTH_METHOD}, "找到它的办法有重复"),
])
def test_bad_or_circular_sources_fail_closed(source: dict[str, Any], message: str) -> None:
    payload = four_paths()
    payload["clues"][0]["additional_sources"][0].update(source)
    with pytest.raises(ValidationError, match=message):
        ScenarioAuthoringDraft.model_validate(payload)


def test_supplemental_sources_do_not_replace_the_two_independent_core_paths() -> None:
    payload = four_paths()
    payload["clues"][0].update(alternate_scene=None, alternate_method="")
    with pytest.raises(ValidationError, match="核心线索要能在两个地方找到"):
        ScenarioAuthoringDraft.model_validate(payload)


def test_keeper_import_workcopy_and_export_preserve_unpublished_sources(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(four_paths())
    results = client.post("/app/scenarios/import", files={"scenario_file": (
        "three-locations.json", draft.model_dump_json().encode(), "application/json",
    )})
    assert results.status_code == 200 and "堤岸值夜室：查看值夜手写班次 &lt;未整理&gt;" in results.text
    fields = EditorForm(results.text).values
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields))
    assert saved.status_code == 200
    key = EditorForm(saved.text).values["workcopy_id"]
    reopened = client.get(f"/app/scenarios/workcopies/{key}")
    assert parse_draft(EditorForm(reopened.text).values) == draft
    exported = client.post("/app/scenarios/export", data=story(fields))
    assert exported.status_code == 200 and exported.json() == draft.model_dump(mode="json")
    for wrong in ("看第三份记录", "3｜甲\n1｜乙\n2｜丙"):
        bad = client.post("/app/scenarios/preview", data=story(fields | {"clue_1_additional_sources": wrong}))
        assert bad.status_code == 400
    assert client.app.state.session_service.repository.list_session_ids() == []


def test_split_party_can_resolve_original_clue_from_third_scene_without_sharing(client: TestClient) -> None:
    form = form_payload(count=4) | draft_form_values(ScenarioAuthoringDraft.model_validate(four_paths()))
    sid = create(client, form)
    planned = state(client, sid)
    keeper = planned.keeper_id
    response = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": keeper, "expected_state_version": planned.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303
    _, _, third, hidden, unrelated = planned.scenario.scenes
    first, second = "investigator-1", "investigator-2"
    clue, = planned.scenario.clues
    assert _move(client, sid, keeper, [first], third.scene_id).status_code == 303
    assert _move(client, sid, keeper, [second], unrelated.scene_id).status_code == 303
    _submit(client, sid, first, "我在值夜室核对手写班次与留存副联。")
    _submit(client, sid, second, "我在零件铺询问是否有凭条副本。")
    before = state(client, sid)
    assert _resolve(client, sid, keeper, _source(client, sid, second), clue.clue_id).status_code == 400
    assert state(client, sid) == before
    assert _resolve(client, sid, keeper, _source(client, sid, first), clue.clue_id,
                    outcome="private_to_investigator").status_code == 303
    after = state(client, sid)
    confirmed, = after.scenario.clues
    assert confirmed.clue_id == clue.clue_id and confirmed.visible_to == [first]
    assert len(after.progress_state.completed_beats) == 1
    assert [action.actor_id for action in inspect_player_turn(after).source_actions] == [second]
    assert before.investigator_scenes == after.investigator_scenes
    assert not next(scene for scene in after.scenario.scenes if scene.scene_id == hidden.scene_id).revealed
    for role_index in range(1, 5):
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=f"investigator-{role_index}", viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert (clue.text in view) == (role_index == 1)
        assert THIRD_METHOD not in view and FOURTH_METHOD not in view
