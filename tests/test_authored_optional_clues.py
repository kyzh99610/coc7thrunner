from __future__ import annotations

from html import escape
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from tests.helpers import story
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload
from tests.test_keeper_supervised_scenario_resolution import _start_session
from tests.test_scenario_workcopies import _item, _partial, ROOT


def payload() -> dict:
    draft = draft_payload()
    draft["clues"].append({
        "key": 2, "title": "磨损的邮袋搭扣", "text": "搭扣上有一段旧修补线，不能据此认定经手人。",
        "core_clue_flag": False, "primary_scene": 1,
        "primary_method": "征得值班员同意，查看桌上的空邮袋搭扣。",
    })
    return draft


def test_optional_clue_compiles_one_path_without_core_progression() -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    module = draft.compile("a" * 32)
    core, optional = module.clues
    assert core.core_clue_flag is True and optional.core_clue_flag is False
    assert optional.alternate_paths == [draft.clues[1].primary_method]
    assert optional.fail_forward_text is None and optional.visibility_scope.value == "kp_only"
    assert [scene.scene_id for scene in module.scenes if optional.clue_id in scene.linked_clue_ids] == [module.start_scene_id]
    assert len(module.beats) == 1
    assert optional.clue_id not in json.dumps([beat.model_dump(mode="json") for beat in module.beats])
    assert module.conclusions[0].required_discovered_clue_ids == [core.clue_id]
    assert export_authored_draft(module) == draft


def test_old_authored_json_remains_core_with_two_paths() -> None:
    old = draft_payload()
    assert "core_clue_flag" not in old["clues"][0]
    draft = ScenarioAuthoringDraft.model_validate(old)
    assert draft.clues[0].core_clue_flag is True
    assert len(draft.compile("a" * 32).clues[0].alternate_paths) == 2
    form = draft_form_values(draft)
    del form["clue_1_core_clue_flag"]
    assert parse_draft(form) == draft


@pytest.mark.parametrize("mutation", ["no_alternate_scene", "no_alternate_method", "no_fail_forward", "same_scene", "same_method"])
def test_core_policy_cannot_be_weakened(mutation: str) -> None:
    draft = payload()
    core = draft["clues"][0]
    if mutation == "no_alternate_scene":
        core.pop("alternate_scene")
    elif mutation == "no_alternate_method":
        core.pop("alternate_method")
    elif mutation == "no_fail_forward":
        core.pop("fail_forward")
    elif mutation == "same_scene":
        core["alternate_scene"] = core["primary_scene"]
    else:
        core["alternate_method"] = core["primary_method"]
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(draft)


@pytest.mark.parametrize("mutation", ["unknown_primary", "unknown_alternate", "partial_alternate", "required_by_scene", "required_by_ending", "string_flag"])
def test_optional_clue_references_and_classification_fail_closed(mutation: str) -> None:
    draft = payload()
    optional = draft["clues"][1]
    if mutation == "unknown_primary":
        optional["primary_scene"] = 8
    elif mutation == "unknown_alternate":
        optional.update(alternate_scene=8, alternate_method="询问另一名在场人员。")
    elif mutation == "partial_alternate":
        optional["alternate_method"] = "只写方法，没有地点。"
    elif mutation == "required_by_scene":
        draft["scenes"][2].update(entry_policy="clues", required_clues=[2])
    elif mutation == "required_by_ending":
        draft["endings"][0]["required_clues"] = [2]
    else:
        optional["core_clue_flag"] = "false"
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(draft)


def test_optional_clue_form_round_trip_and_empty_rows() -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    form = draft_form_values(draft)
    assert form["clue_1_core_clue_flag"] == "true" and form["clue_2_core_clue_flag"] == "false"
    assert form["clue_2_alternate_scene"] == ""
    for number in range(3, 17):
        form.update({f"clue_{number}_core_clue_flag": "false", f"clue_{number}_primary_scene": "1", f"clue_{number}_alternate_scene": "2"})
    assert parse_draft(form) == draft
    assert ScenarioWorkCopy(fields=form).fields["clue_2_core_clue_flag"] == "false"
    form["clue_2_core_clue_flag"] = "not-a-classification"
    with pytest.raises(ValueError, match="有多重要”读不出来"):
        parse_draft(form)


def test_preview_import_and_private_workcopy_keep_optional_type(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    initial = _partial(client)
    form = draft_form_values(draft) | {key: initial[key] for key in ("start_request_id", "workcopy_id", "workcopy_revision")}
    preview = client.post("/app/scenarios/preview", data=story(form))
    assert preview.status_code == 200
    assert 'name="clue_2_core_clue_flag"' in preview.text
    assert client.post(ROOT + "/save", data=form).status_code == 200
    saved = _item(client, initial["workcopy_id"])
    assert saved.content.fields["clue_2_core_clue_flag"] == "false"
    assert parse_draft(saved.content.fields) == draft
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("module.json", draft.model_dump_json().encode(), "application/json")})
    assert imported.status_code == 200 and EditorForm(imported.text).values["clue_2_core_clue_flag"] == "false"
    assert not client.app.state.session_service.repository.list_session_ids()


@pytest.mark.parametrize("count", [1, 4])
def test_optional_discovery_does_not_complete_core_beat_or_reveal_other_evidence(client: TestClient, count: int) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    form = draft_form_values(draft) | {"start_request_id": "b" * 32, "keeper_name": "普通线索主持人"}
    form.update({f"investigator_{i}_name": f"调查员 {i}" for i in range(1, count + 1)})
    sid = create(client, form)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    _start_session(client, sid, state.keeper_id)
    before = service.repository.get(sid)
    core, optional = before.scenario.clues
    for i in range(1, count + 1):
        view = service.get_session_view(sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        assert optional.text not in view.model_dump_json()
    result = client.post(f"/app/sessions/{sid}/keeper/reveal/clues/{optional.clue_id}", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version, "reveal_confirmed": "true",
    })
    assert result.status_code == 200
    after = service.repository.get(sid)
    assert after.character_states == before.character_states
    assert after.progress_state.completed_beats == before.progress_state.completed_beats
    assert after.progress_state.current_beat == before.progress_state.current_beat
    assert after.scenario.clues[0] == core
    for i in range(1, count + 1):
        view = service.get_session_view(sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        assert optional.text in view.model_dump_json() and core.text not in view.model_dump_json()
    assert client.get(f"/app/sessions/{sid}/keeper/module/export").json() == draft.model_dump(mode="json")


def test_optional_content_still_escapes_in_keeper_preview(client: TestClient) -> None:
    draft = payload()
    draft["clues"][1]["text"] = '<img src="https://example.invalid/x" onerror="bad()">'
    form = draft_form_values(ScenarioAuthoringDraft.model_validate(draft)) | {"start_request_id": "c" * 32}
    result = client.post("/app/scenarios/preview", data=story(form))
    assert result.status_code == 200 and escape(draft["clues"][1]["text"]) in result.text
    assert draft["clues"][1]["text"] not in result.text
