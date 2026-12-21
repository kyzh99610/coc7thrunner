from html import escape
import re

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.scenario_authoring import export_authored_draft
from coc_runner.domain.scenario_authoring_limits import MAX_CLUE_HANDOUT_LENGTH
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from tests.test_handout_delivery import FIRST, LAST, TITLE, manuscript
from tests.test_long_scenario_authoring import EditorForm


def test_round_trip_insert_through_editor_saved_work_and_compiled_run_sheet(client: TestClient) -> None:
    draft = manuscript()
    assert export_authored_draft(draft.compile("c" * 32)) == draft
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("waterline.json", draft.portable_json().encode(), "application/json"),
    })
    assert imported.status_code == 200
    assert TITLE in imported.text and escape(FIRST) in imported.text and FIRST not in imported.text
    fields = EditorForm(imported.text).values
    fields["clue_1_insert_text"] = FIRST.replace("\n", "\r\n")
    fields["clue_1_insert_revised_text"] = LAST.replace("\n", "\r\n")
    actions = re.findall(r'formaction="([^"]+)"', imported.text)
    assert {"/app/scenarios/create", "/app/scenarios/export", "/app/scenarios/workcopies/save"} <= set(actions)
    assert all(path.startswith("/app/scenarios/") for path in actions)
    assert 'action="/app/scenarios/preview"' in imported.text
    saved = client.post(next(path for path in actions if path.endswith("/workcopies/save")), data=fields)
    assert saved.status_code == 200
    edited = EditorForm(saved.text).values
    assert parse_draft(edited) == draft
    exported = client.post(next(path for path in actions if path.endswith("/export")), data=edited)
    assert exported.status_code == 200 and exported.json() == draft.model_dump(mode="json")
    assert not client.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("invalid", [
    {"player_handout": ""}, {"insert_title": "  "}, {"insert_text": ""}, {"insert_requires_clue": "1"},
    {"insert_requires_clue": "4"}, {"insert_requires_clue": "2,3"}, {"insert_day": "0"},
    {"insert_time": "24:00"}, {"insert_revised_text": ""}, {"insert_time": "", "insert_day": ""},
])
def test_reject_incomplete_or_ambiguous_insert(invalid: dict[str, str]) -> None:
    fields = draft_form_values(manuscript())
    with pytest.raises(ValueError):
        parse_draft(fields | {f"clue_1_{key}": value for key, value in invalid.items()})


def test_full_length_insert_can_be_saved_after_windows_newline_normalization() -> None:
    exact = "乙\n" * (MAX_CLUE_HANDOUT_LENGTH // 2 - 1) + "原件"
    for key in ("clue_1_insert_text", "clue_1_insert_revised_text"):
        assert ScenarioWorkCopy(fields={key: exact.replace("\n", "\r\n")}).fields == {key: exact}
        with pytest.raises(ValidationError):
            ScenarioWorkCopy(fields={key: exact + "超"})
