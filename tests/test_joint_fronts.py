from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.domain.models import ScenarioScaffold
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from tests.helpers import story
from tests.test_long_scenario_authoring import EditorForm


def test_joint_fronts_round_trip_without_starting_a_session(client: TestClient) -> None:
    draft = read_bundled_draft("three-minute-tide.json")
    compiled = draft.compile("a" * 32)
    assert export_authored_draft(ScenarioScaffold.model_validate_json(compiled.model_dump_json())) == draft
    assert "joint_fronts" not in compiled.conclusions[-1].model_dump()
    assert parse_draft(draft_form_values(draft)) == draft
    path = "/app/scenarios/examples/three-minute-tide"
    preview = client.get(path)
    assert preview.status_code == 200
    saved = client.post("/app/scenarios/workcopies/save", data=story(EditorForm(preview.text).values))
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    assert client.app.state.session_service.repository.list_session_ids() == []


@pytest.mark.parametrize("change", [
    {"joint_outcome": None}, {"joint_outcome": 9}, {"joint_successes": []}, {"joint_failures": [4]},
    {"joint_successes": [4, 4]}, {"joint_successes": [1]}, {"joint_outcome": True},
    {"joint_successes": ["4"]}, {"excluded_outcomes": [1]},
])
def test_joint_requirements_cannot_be_ambiguous(change: dict[str, Any]) -> None:
    data = read_bundled_draft("three-minute-tide.json").model_dump(mode="json")
    data["endings"][0].update(change)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("change", [{"npc": 1}, {"scene": 2}, {"scene": 1}])
def test_joint_fronts_require_distinct_people_and_locations(change: dict[str, int]) -> None:
    data = read_bundled_draft("three-minute-tide.json").model_dump(mode="json")
    data["npc_investigation_plans"][1].update(change)
    with pytest.raises(ValidationError, match="不同地点"):
        ScenarioAuthoringDraft.model_validate(data)


def test_joint_fronts_require_real_scene_decisions_even_on_compiled_import() -> None:
    draft = read_bundled_draft("three-minute-tide.json")
    data = draft.model_dump(mode="json")
    data["keeper_outcomes"][0]["requires_scene_player_declarations"] = False
    with pytest.raises(ValidationError, match="多线结局要对应一个由现场每个人各自决定的重大结果"):
        ScenarioAuthoringDraft.model_validate(data)
    compiled = draft.compile("b" * 32).model_dump(mode="json")
    compiled["conclusions"][0]["required_completed_beat_ids"] = []
    with pytest.raises(ValidationError):
        ScenarioScaffold.model_validate(compiled)
