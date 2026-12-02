from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.canonical_state import CanonicalSceneGateSource, CanonicalSceneGateStatus
from coc_runner.domain.models import ClueProgressState, ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_discovery_routes import discovery_route_recipients
from coc_runner.domain.scenario_runtime import scene_entry_source
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_authored_scene_entry import _discovery_receipt, _state
from tests.test_keeper_supervised_clue_discovery_resolution import _declare_and_check, _resolve, _start_session
from tests.test_original_scenario_authoring import create, draft_payload, form_payload


def route_payload() -> dict:
    payload = draft_payload()
    payload["scenes"][1].update(entry_policy="open")
    payload["scenes"][2].update(entry_policy="clues", required_clues=[1], alternative_clue_routes=[[2], [3, 4]])
    for key, title in enumerate(("校时证词", "航道图 <旧版>", "信号灯编号"), 2):
        payload["clues"].append(dict(
            payload["clues"][0], key=key, title=title, text=f"未公开物证 {key}",
            primary_method=f"在旧仓查阅物证 {key}", alternate_method=f"在候船厅核查副本 {key}",
        ))
    return payload


def test_author_can_preview_save_and_reimport_the_same_routes(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(route_payload())
    fields = draft_form_values(draft)
    assert fields["scene_3_alternative_clue_routes"] == "2;3,4"
    chinese_fields = fields | {"scene_3_alternative_clue_routes": "2；3、4"}
    saved = ScenarioWorkCopy.model_validate_json(ScenarioWorkCopy(fields=chinese_fields).model_dump_json())
    assert parse_draft(saved.fields) == draft

    form = form_payload() | chinese_fields
    preview = client.post("/app/scenarios/preview", data=form)
    assert preview.status_code == 200
    assert "核实全部共同线索：双份挂号凭条；并核实任一完整取证路线" in preview.text
    assert "（校时证词） 或 （航道图 &lt;旧版&gt;、信号灯编号）" in preview.text
    bad = client.post("/app/scenarios/preview", data=form | {"scene_3_alternative_clue_routes": "2；提示词"})
    assert bad.status_code == 400
    assert "备选取证路线请填数字" in bad.text and 'value="2；提示词"' in bad.text
    assert client.app.state.session_service.repository.list_sessions() == []

    sid = create(client, form)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200 and ScenarioAuthoringDraft.model_validate(exported.json()) == draft
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("case.json", exported.content, "application/json"),
    })
    assert imported.status_code == 200
    assert 'name="scene_3_alternative_clue_routes" value="2;3,4"' in imported.text
    assert len(client.app.state.session_service.repository.list_sessions()) == 1


@pytest.mark.parametrize(("branches", "mode", "message"), [
    ([[2]], "clues", "少于两条"),
    ([[2, 2], [3, 4]], "clues", "重复"),
    ([[2, 3], [3, 2]], "clues", "重复"),
    ([[2], [2, 3]], "clues", "互相包含"),
    ([[1, 2], [3, 4]], "clues", "共同条件"),
    ([[2], [12]], "clues", "引用了未填写"),
    ([[2], [3, 4]], "open", "请选择按线索开放"),
    ([[2], ["3", 4]], "clues", "valid integer"),
])
def test_misleading_or_invalid_route_combinations_are_rejected(branches: list, mode: str, message: str) -> None:
    payload = route_payload()
    payload["scenes"][2].update(entry_policy=mode, alternative_clue_routes=branches)
    with pytest.raises(ValidationError, match=message):
        ScenarioAuthoringDraft.model_validate(payload)


def test_non_core_clue_cannot_gate_an_alternative() -> None:
    payload = route_payload()
    payload["clues"][1]["core_clue_flag"] = False
    with pytest.raises(ValidationError, match="普通线索不能"):
        ScenarioAuthoringDraft.model_validate(payload)


def test_one_legitimate_branch_does_not_hide_another_branch_that_requires_entering_first() -> None:
    payload = route_payload()
    payload["scenes"].append(dict(payload["scenes"][2], key=4, required_clues=[5],
                                  alternative_clue_routes=[], title="灯塔地下机房"))
    payload["scenes"].append(dict(payload["scenes"][3], key=5, title="灯塔附属水房"))
    payload["clues"][3].update(primary_scene=3, alternate_scene=4)
    # The second branch needs proof from the lighthouse or one of its annexes.
    payload["clues"].append(dict(payload["clues"][0], key=5, primary_scene=3, alternate_scene=5))
    with pytest.raises(ValidationError, match="场景 3 的第 2 条备选取证路线需要先进入"):
        ScenarioAuthoringDraft.model_validate(payload)


@pytest.mark.parametrize(("confirmed", "partial", "expected"), [
    ((2, 3, 4), (), ()),
    ((1, 3), (), ()),
    ((1, 3), (4,), ()),
    ((1, 2), (), (1, 2)),
    ((1, 3, 4), (), (1, 3, 4)),
    ((1, 2, 3, 4), (), (1, 2)),
])
def test_only_complete_routes_can_supply_one_deterministic_entry_proof(
    confirmed: tuple[int, ...], partial: tuple[int, ...], expected: tuple[int, ...],
) -> None:
    scenario = ScenarioAuthoringDraft.model_validate(route_payload()).compile("a" * 32)
    scenario = ScenarioScaffold.model_validate_json(scenario.model_dump_json())
    for index, clue in enumerate(scenario.clues, 1):
        if index in confirmed:
            clue.status = ClueProgressState.DISCOVERED
        elif index in partial:
            clue.status = ClueProgressState.PARTIALLY_UNDERSTOOD
    source, refs = scene_entry_source(scenario.scenes[2], scenario)
    assert source == (CanonicalSceneGateSource.CLUE_DISCOVERY if expected else CanonicalSceneGateSource.UNKNOWN)
    assert refs == [scenario.clues[index - 1].clue_id for index in expected]


def test_alternatives_may_stand_alone_and_legacy_documents_do_not_gain_empty_fields() -> None:
    payload = route_payload()
    payload["scenes"][2]["required_clues"] = []
    scenario = ScenarioAuthoringDraft.model_validate(payload).compile("a" * 32)
    scenario.clues[1].status = ClueProgressState.DISCOVERED
    assert scene_entry_source(scenario.scenes[2], scenario) == (
        CanonicalSceneGateSource.CLUE_DISCOVERY, [scenario.clues[1].clue_id],
    )
    old = ScenarioAuthoringDraft.model_validate(draft_payload())
    assert "alternative_clue_routes" not in old.model_dump_json()
    assert "entry_clue_routes" not in old.compile("b" * 32).model_dump_json()


def test_private_branches_never_merge_player_knowledge_and_only_the_witness_gets_the_site(client: TestClient) -> None:
    scenario = ScenarioAuthoringDraft.model_validate(route_payload()).compile("a" * 32)
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode="json"))
    first = _state(client, sid)
    start, _, target = scenario.scenes
    events: list[str] = []
    for number, (seat, clue) in enumerate(zip((2, 1, 2, 2), scenario.clues, strict=True), 1):
        source, receipt = _declare_and_check(
            client, sid, actor_id=f"investigator-{seat}", action_text=f"我核对第 {number} 份物证的编号。",
        )
        result = _resolve(client, sid, source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
                          clue_id=clue.clue_id, outcome="private_to_investigator")
        assert result.status_code == 201, result.text
        event_id = result.json()["authoritative_event"]["event_id"]
        events.append(event_id)
        saved = _state(client, sid)
        gate = saved.canonical_state.scene_gate_runtime[target.scene_id]
        assert gate.status == (CanonicalSceneGateStatus.LOCKED if number == 1 else CanonicalSceneGateStatus.AVAILABLE)
        assert saved.investigator_scenes == first.investigator_scenes
        assert saved.current_scene.scene_id == start.scene_id
        if number in (2, 3):
            assert not any(discovery_route_recipients(saved, event) for event in events)
    assert gate.source_refs == [clue.clue_id for clue in scenario.clues[:2]]
    assert not discovery_route_recipients(saved, events[1])
    assert discovery_route_recipients(saved, events[-1]) == {target.scene_id: ("investigator-2",)}
    panel = _discovery_receipt(client, sid, events[-1]).split('id="keeper-discovery-route-introductions"', 1)[1]
    panel = panel.split("</article>", 1)[0]
    assert 'name="introduce_actor__investigator-2"' in panel
    assert 'name="introduce_actor__investigator-1"' not in panel

    url = f"/app/sessions/{sid}/keeper/scenes/{target.scene_id}/introduction"
    form = {
        "operator_id": saved.keeper_id, "expected_state_version": str(saved.state_version),
        "source_discovery_event_id": events[-1], "introduction_confirmed": "true",
    }
    wrong = client.post(url, data=form | {"introduce_actor__investigator-1": "true"}, follow_redirects=False)
    assert wrong.status_code == 400 and _state(client, sid) == saved
    right = client.post(url, data=form | {"introduce_actor__investigator-2": "true"}, follow_redirects=False)
    assert right.status_code == 303
    after = _state(client, sid)
    assert after.scenario.clues == saved.scenario.clues
    assert after.investigator_scenes == saved.investigator_scenes
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _state(restarted, sid) == after
        for seat in range(1, 5):
            actor = f"investigator-{seat}"
            view = restarted.app.state.session_service.get_session_view(
                sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            assert (target.title in view) is (seat == 2)
            assert (scenario.clues[1].clue_id in view) is (seat == 1)
            assert (scenario.clues[2].clue_id in view) is (seat == 2)
            assert "entry_clue_routes" not in view and "alternative_clue_routes" not in view
