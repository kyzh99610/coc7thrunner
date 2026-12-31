from __future__ import annotations

from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import investigator_personal_ending_choices, keeper_confirmed_beat_ids
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_alternative_outcome_routes import confirm, routes_payload, start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


GROUP = "潮边抉择 <主持人分组>"
COPY = ("你留下了那盏灯 <第一席>。", "雨中有人为你让出归路 <第二席>。", "你把手交给了海 <第三席>。")


def personal_ending_payload() -> dict[str, Any]:
    data = routes_payload()
    data["keeper_outcomes"] += [
        {"key": key, "scene": 1, "title": label, "keeper_note": "只确认本人明确作出的最后选择。",
         "requires_player_declaration": True, "personal_ending_group": GROUP}
        for key, label in ((15, "灯下告别"), (16, "同行入潮"))
    ]
    return data


def test_personal_ending_authoring_import_workcopy_export(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(personal_ending_payload())
    assert parse_draft(draft_form_values(draft)) == draft
    restored = ScenarioScaffold.model_validate_json(draft.compile("a" * 32).model_dump_json())
    assert restored.beats[-1].keeper_outcome.personal_ending_group == GROUP
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("ending.json", draft.portable_json().encode(), "application/json"),
    })
    assert imported.status_code == 200 and escape(GROUP) in imported.text
    saved = client.post("/app/scenarios/workcopies/save", data=story(EditorForm(imported.text).values))
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    sid = start(client, data=personal_ending_payload())
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200 and exported.json() == draft.model_dump(mode="json")
    assert "personal_ending_group" not in ScenarioAuthoringDraft.model_validate(routes_payload()).portable_json()


@pytest.mark.parametrize(("field", "value"), [
    ("required_outcomes", [15]), ("excluded_outcomes", [15]), ("alternative_outcome_routes", [[15], [12]]),
])
def test_personal_ending_cannot_drive_shared_conclusion(field: str, value: list[object]) -> None:
    data = personal_ending_payload()
    data["endings"][0][field] = value
    with pytest.raises(ValidationError, match="不能要求个人结局"):
        ScenarioAuthoringDraft.model_validate(data)


def test_personal_ending_requires_own_declaration_and_cannot_unlock_shared_beats() -> None:
    data = personal_ending_payload()
    data["keeper_outcomes"][-1]["requires_player_declaration"] = False
    with pytest.raises(ValidationError, match="个人结局要勾"):
        ScenarioAuthoringDraft.model_validate(data)
    compiled = ScenarioAuthoringDraft.model_validate(personal_ending_payload()).compile("a" * 32)
    record_data = compiled.model_dump(mode="json")
    beat = compiled.beats[-1].beat_id
    record_data["conclusions"][0]["excluded_keeper_outcome_ids"] = [beat]
    with pytest.raises(ValidationError, match="全队结局不能以个人结局为条件"):
        ScenarioScaffold.model_validate(record_data)
    record_data["conclusions"][0].pop("excluded_keeper_outcome_ids")
    record_data["beats"][0]["block_conditions"] = {"beat_status_is": {"beat_id": beat, "status": "completed"}}
    with pytest.raises(ValidationError, match="不能用个人结局的状态触发全桌剧情节点"):
        ScenarioScaffold.model_validate(record_data)


def test_same_and_opposite_personal_endings_remain_private_across_reopen_and_conclusion(client: TestClient) -> None:
    sid = start(client, data=personal_ending_payload(), count=4)
    discover_clue(client, sid)
    for key in (3, 12):
        confirm(client, state(client, sid), key)
    baseline = state(client, sid)
    shared = baseline.scenario.conclusions[0]
    confirmed_shared = keeper_confirmed_beat_ids(baseline)
    assert assess_scenario_conclusion(baseline, shared).eligible
    actors = tuple(f"investigator-{number}" for number in range(1, 5))
    sources = [submit_choice(client, sid, who, f"我亲自表达我的第 {number} 项潮边选择。")
               for number, who in enumerate(actors[:3], 1)]
    names = {person.actor_id: person.display_name for person in baseline.participants}

    def choose(browser: TestClient, index: int, branch: int, source: str, **changes: Any) -> Response:
        current = state(browser, sid)
        values = dict(
            confirmed_beat_id=f"{current.scenario.scenario_id}.outcome.{branch}", source_player_action_ids=[source],
            visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id=actors[index],
            narration_text=COPY[index],
        )
        return record(browser, current, **(values | changes))

    pending = state(client, sid)
    assert choose(client, 0, 15, sources[0], visibility_scope="shared_subset", recipient_actor_id=None,
                  recipient_actor_ids=actors[:2], audience_expansion_confirmed=True).status_code == 400
    assert choose(client, 0, 15, sources[0], recipient_actor_id=actors[1]).status_code == 400
    assert state(client, sid) == pending
    first = choose(client, 0, 15, sources[0])
    assert first.status_code == 201, first.text
    assert inspect_player_turn(state(client, sid)).source_action_ids == tuple(sources[1:])
    assert conclude(client, state(client, sid)).status_code == 409
    assert choose(client, 1, 15, sources[1]).status_code == 201
    assert choose(client, 2, 16, sources[2]).status_code == 201
    before_repeat = state(client, sid)
    repeat = submit_choice(client, sid, actors[0], "我尝试把刚确认的结果改成另一分支。")
    after_repeat = state(client, sid)
    assert choose(client, 0, 16, repeat).status_code == 409
    assert state(client, sid) == after_repeat
    rolled = client.post(f"/sessions/{sid}/rollback", json={"target_version": before_repeat.state_version})
    assert rolled.status_code == 200, rolled.text
    settled = state(client, sid)
    assert keeper_confirmed_beat_ids(settled) == confirmed_shared
    assert settled.progress_state == baseline.progress_state and settled.character_states == baseline.character_states
    assert settled.investigator_scenes == baseline.investigator_scenes
    assert assess_scenario_conclusion(settled, shared).eligible
    choices = investigator_personal_ending_choices(settled)
    assert {who: choices[(who, GROUP)].narration for who in actors[:3]} == dict(zip(actors[:3], COPY, strict=True))
    assert choices[(actors[0], GROUP)].beat_id == choices[(actors[1], GROUP)].beat_id != choices[(actors[2], GROUP)].beat_id

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        current = state(reopened, sid)
        assert investigator_personal_ending_choices(current) == choices
        keeper = reopened.get(f"/app/sessions/{sid}/keeper").text
        assert f"已经选过：{escape(names[actors[0]])}、{escape(names[actors[1]])}。" in keeper
        assert f"已经选过：{escape(names[actors[2]])}。" in keeper
        result = conclude(reopened, current)
        assert result.status_code == 201, result.text
        assert state(reopened, sid).scenario_resolution.conclusion_id == shared.conclusion_id
        for index, actor in enumerate(actors):
            with _network_client(reopened.app) as player:
                join = f"/app/sessions/{sid}/join"
                code = client.app.state.session_role_access.code_for(sid, actor)
                assert player.get(join).status_code == 200
                assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                                   follow_redirects=False).status_code == 303
                path = f"/app/sessions/{sid}/investigator/{actor}/recap"
                response = player.get(path)
                assert response.status_code == 200 and ("我的结局" in response.text) == (index < 3)
                assert escape(GROUP) not in response.text
                assert player.get(path.replace(actor, actors[(index + 1) % len(actors)])).status_code == 403
                for owner, copy in enumerate(COPY):
                    assert (escape(copy) in response.text) == (owner == index)
            scoped = reopened.app.state.session_service.get_session_view(
                sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            assert GROUP not in scoped
            for owner, copy in enumerate(COPY):
                assert (copy in scoped) == (owner == index)
        public = reopened.app.state.session_service.export_readable_session_record(sid).model_dump_json()
        assert GROUP not in public and all(copy not in public for copy in COPY)

        service = reopened.app.state.session_service
        sessions = len(service.repository.list_session_ids())
        backup = state(reopened, sid).model_dump(mode="json")
        with pytest.raises(ValueError, match="备份里有只给个人看的内容"):
            service.import_session(backup)
        assert len(service.repository.list_session_ids()) == sessions
        restored = reopened.post("/sessions/import", json=backup)
        assert restored.status_code == 201, restored.text
        copied = restored.json()["new_session_id"]
        assert service.can_deliver_personal_epilogues(copied)
        assert investigator_personal_ending_choices(state(reopened, copied)) == choices
