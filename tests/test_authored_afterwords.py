from __future__ import annotations

import re
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.api.web_scenario_manual import render_run_sheet
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.domain.scenario_resolution import keeper_afterword_suggestions, keeper_ending_options
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_personal_epilogues import key
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_missing_rainfall_playable import confirm_outcome
from tests.test_original_scenario_authoring import create
from tests.test_simultaneous_endings import gates, split_gates
from tests.test_simultaneous_narration import SEATS, editor, path, preview
from tests.test_web_session_role_access import _network_client


def recommended(page: str) -> list[str]:
    """Titles of the endings the desk opens for the Keeper."""
    return re.findall(r'<details class="keeper-tool" open>\s*<summary>\s*<strong>([^<]+)', page)


def draft_data() -> dict[str, Any]:
    return read_bundled_draft("last-goodnight.json").model_dump()


def start(client: TestClient, *, data: dict[str, Any], count: int) -> str:
    draft = ScenarioAuthoringDraft.model_validate(data)
    response = client.post("/app/scenarios/import", files={
        "scenario_file": ("case.json", draft.portable_json().encode(), "application/json"),
    })
    assert response.status_code == 200
    sid = create(client, EditorForm(response.text).values | {
        "keeper_name": "主持人", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true",
        **{f"investigator_{i}_name": f"工友{i}" for i in range(1, count + 1)},
    })
    activate(client, sid)
    return sid


def desk(client: TestClient, sid: str) -> str:
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200 and "no-store" in page.headers["cache-control"]
    return page.text.split('id="keeper-scenario-resolution"', 1)[1].split("</article>", 1)[0]


def publish(client: TestClient, sid: str) -> SessionState:
    draft = editor(client, sid) | {"text_0": "东门的私密回答", "text_1": "西门的私密回答"}
    form = preview(client, sid, draft)
    assert client.post(path(sid), data=form, follow_redirects=False).status_code == 303
    return state(client, sid)


def test_form_round_trip_including_literal_separators_html_and_legacy_cases(client: TestClient) -> None:
    values = draft_form_values(read_bundled_draft("last-goodnight.json"))
    text = '灯下｜一段回信。</textarea><script>私下的记录</script>'
    values["ending_1_personal_afterwords"] = f"1|{text}\r\n2｜另一条路。"
    draft = parse_draft(values)
    assert draft.endings[0].personal_afterwords[0].text == text
    result = client.post("/app/scenarios/import", files={
        "scenario_file": ("original.json", draft.portable_json().encode(), "application/json"),
    })
    assert result.status_code == 200 and escape(text) in result.text and text not in result.text
    saved = client.post("/app/scenarios/workcopies/save", data=story(EditorForm(result.text).values))
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    compiled = draft.compile("c" * 32)
    assert compiled == ScenarioScaffold.model_validate_json(compiled.model_dump_json())
    assert "排在它后面的结局永远轮不到推荐" not in render_run_sheet(compiled)
    values["ending_3_recommendation_priority"] = "1"
    values["ending_1_recommendation_priority"] = "3"
    assert "排在它后面的结局永远轮不到推荐" in render_run_sheet(parse_draft(values).compile("b" * 32))
    old = read_bundled_draft("three-minute-tide.json")
    assert parse_draft(draft_form_values(old)) == old
    for legacy in (old.model_dump_json(), old.compile("a" * 32).model_dump_json()):
        assert all(k not in legacy for k in ("recommendation_priority", "personal_afterwords", "afterword_by_beat_id"))


@pytest.mark.parametrize("value", [0, 17, True, "3", 1])
def test_invalid_or_repeated_priority_in_source_and_compiled_case(value: object) -> None:
    data = draft_data()
    data["endings"][1]["recommendation_priority"] = value
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)
    compiled = read_bundled_draft("last-goodnight.json").compile("a" * 32).model_dump()
    compiled["conclusions"][1]["recommendation_priority"] = value
    with pytest.raises(ValidationError):
        ScenarioScaffold.model_validate(compiled)


@pytest.mark.parametrize("value", ["0｜错号", "4｜未定义", "1｜", "1｜重复\n1｜重复", "1｜一行\n多余", "1｜" + "长"*401])
def test_invalid_editor_lines_cannot_silently_reassign_an_afterword(value: str) -> None:
    with pytest.raises(ValueError):
        parse_draft(draft_form_values(read_bundled_draft("last-goodnight.json")) | {"ending_1_personal_afterwords": value})


def test_no_draft_for_npc_party_wide_unwitnessed_or_excluded_events() -> None:
    data = draft_data()
    for fields in ({"reporter_npc": 1}, {"requires_all_player_declarations": True}, {}):
        data["keeper_outcomes"][2] = {"key": 3, "scene": 1, "title": "另一条路", "keeper_note": "核实。", **fields}
        with pytest.raises(ValidationError, match="个人后日谈"):
            ScenarioAuthoringDraft.model_validate(data)
    compiled = read_bundled_draft("last-goodnight.json").compile("a" * 32).model_dump()
    compiled["conclusions"][1]["excluded_keeper_outcome_ids"] = [compiled["conclusions"][0]["simultaneous_beat_ids"][0]]
    with pytest.raises(ValidationError, match="已排除"):
        ScenarioScaffold.model_validate(compiled)


def test_authored_order_is_advice_not_a_barrier_or_a_preselected_decision(client: TestClient) -> None:
    data = draft_data()
    data["endings"][0]["recommendation_priority"] = 3
    sid = start(client, data=data, count=2)
    split_gates(client, sid, 2)
    current = publish(client, sid)
    assert recommended(desk(client, sid)) == ["一声铃响"]
    move(client, current, SEATS[0], 0)
    source = submit_choice(client, sid, SEATS[0], "再给她递笔。")
    pending = state(client, sid)
    assert record(client, pending, confirmed_beat_id=pending.scenario.conclusions[1].required_completed_beat_ids[0],
                  source_player_action_ids=[source], visibility_scope="investigator_private",
                  recipient_actor_ids=[], recipient_actor_id=SEATS[0]).status_code == 201
    ready = state(client, sid)
    options = keeper_ending_options(ready)
    assert [e.title for e, a in options if a.eligible] == ["她自己的字", "一声铃响", "留一扇门"]
    page = desk(client, sid)
    assert recommended(page) == ["她自己的字"]
    assert 'name="resolution_confirmed" value="true" checked' not in page
    assert state(client, sid) == ready
    assert conclude(client, ready, 0).status_code == 201
    resolved = state(client, sid).scenario_resolution
    assert resolved.conclusion_title == "一声铃响" and not resolved.personal_epilogues and not resolved.override_reason


def test_approved_original_seats_not_current_location_or_unverified_evidence(client: TestClient) -> None:
    sid = gates(client, 4)
    sources = split_gates(client, sid, 4)
    before = state(client, sid)
    assert "data-afterword-draft" not in desk(client, sid)
    current = publish(client, sid)
    move(client, current, SEATS[0], 2)
    moved = state(client, sid)
    ending = moved.scenario.conclusions[0]
    choices = keeper_afterword_suggestions(moved, ending)
    for index, actor in enumerate(SEATS):
        suggestion, = choices[actor]
        assert suggestion.text == read_bundled_draft("last-goodnight.json").endings[0].personal_afterwords[index // 2].text
    for damage in ("proof", "event", "void"):
        invalid = moved.model_copy(deep=True)
        source = next(a for a in invalid.authoritative_actions if a.action_id == sources[0])
        if damage == "proof":
            source.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
        elif damage == "event":
            next(e for e in invalid.timeline if e.text == "东门的私密回答").visible_to = [SEATS[2]]
        else:
            source.invalidated_by_rollback_version = invalid.state_version
        assert set(keeper_afterword_suggestions(invalid, ending)) == set(SEATS[2:])
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    assert not keeper_afterword_suggestions(state(client, sid), ending)
    assert "data-afterword-draft" not in desk(client, sid)


def test_opposite_personal_decisions_offer_different_drafts_without_driving_group_ending(client: TestClient) -> None:
    data = draft_data()
    for outcome in (4, 5):
        data["keeper_outcomes"].append({
            "key": outcome, "title": f"私下选择{outcome}", "scene": 1, "keeper_note": "只收本人回应。",
            "requires_player_declaration": True, "personal_ending_group": "留不留旧钥匙",
        })
    data["endings"][2]["personal_afterwords"] = [
        {"outcome": 4, "text": "只给留下钥匙的人。"}, {"outcome": 5, "text": "只给带走钥匙的人。"},
    ]
    sid = start(client, data=data, count=3)
    for number, actor in enumerate(SEATS[:2], 4):
        confirm_outcome(client, sid, actor, number, "我选择自己的去留。", "主持人确认了你的决定。")
    current = state(client, sid)
    assert not current.progress_state.completed_beats
    suggestions = keeper_afterword_suggestions(current, current.scenario.conclusions[2])
    assert {actor: rows[0].text for actor, rows in suggestions.items()} == {
        SEATS[0]: "只给留下钥匙的人。", SEATS[1]: "只给带走钥匙的人。",
    }
    assert "2 条后日谈草稿" in desk(client, sid)


def test_only_edited_text_reaches_its_investigator_after_restart(client: TestClient) -> None:
    sid = gates(client, 4)
    split_gates(client, sid, 4)
    ready = publish(client, sid)
    snippets = [a.text for e in read_bundled_draft("last-goodnight.json").endings for a in e.personal_afterwords]
    page = desk(client, sid)
    assert "4 条后日谈草稿" in page
    assert page.count(snippets[0]) == page.count(snippets[1]) == 2
    assert all(s not in page for s in snippets[2:])
    base = f"/app/sessions/{sid}"
    for actor in SEATS:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert all(s not in view.model_dump_json() for s in snippets)
        assert f'name="{key(actor)}" rows="3" maxlength="1200"></textarea>' in page
    private = {SEATS[0]: "你带走的是那枚衣扣。", SEATS[3]: "你独自听见了一声回响。"}
    fields = {
        "operator_id": ready.keeper_id, "expected_state_version": str(ready.state_version),
        "conclusion_id": ready.scenario.conclusions[0].conclusion_id, "public_epilogue": "院门开了。",
        "resolution_confirmed": "true", **{key(actor): text for actor, text in private.items()},
    }
    assert client.post(base + "/keeper/scenario-resolution", data=fields, follow_redirects=False).status_code == 303
    resolved = state(client, sid)
    assert resolved.scenario_resolution.personal_epilogues == private
    assert not any(t in resolved.timeline[-1].model_dump_json() for t in [*snippets, *private.values()])
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restored:
        for actor in SEATS:
            with _network_client(restored.app) as player:
                _join(player, actor, sid)
                url = base + f"/investigator/{actor}/recap"
                local = player.get(url)
                assert local.status_code == 200 and all(t not in local.text for t in snippets)
                for other, text in private.items():
                    assert (text in local.text) == (other == actor)
                public = player.get(url + "/export?format=json&scope=public")
                assert public.status_code == 200 and all(t not in public.text for t in [*snippets, *private.values()])
