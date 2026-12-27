from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import (
    draft_form_values, parse_draft, read_last_goodnight, read_three_minute_tide,
)
from coc_runner.domain.joint_resolution import confirmed_together
from coc_runner.domain.models import AuditActionType, ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_opening_time import activate
from tests.test_authored_split_group_decisions import SEATS, payload, send
from tests.test_authored_timed_plot_ending import conclude, ending_card
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create
from tests.test_simultaneous_narration import HiddenFields, editor, path, preview
from tests.test_web_session_role_access import _network_client


def gates(client: TestClient, count: int) -> str:
    url = "/app/scenarios/examples/last-goodnight"
    assert url in client.get("/app/scenarios/new").text
    page = client.get(url)
    assert page.status_code == 200 and "分队须同次揭晓" in page.text
    fields = EditorForm(page.text).values
    assert parse_draft(fields) == read_last_goodnight()
    sid = create(client, fields | {
        "keeper_name": "守秘人", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
        **{f"investigator_{i}_name": f"工友{i}" for i in range(1, count + 1)},
    })
    activate(client, sid)
    return sid


def split_gates(client: TestClient, sid: str, count: int) -> list[str]:
    for i, actor in enumerate(SEATS[:count]):
        move(client, state(client, sid), actor, 1 if i < count // 2 else 2)
    return [submit_choice(client, sid, seat, f"私下约定{i}：看信号后拉绳。")
            for i, seat in enumerate(SEATS[:count])]


def test_only_a_published_batch_unlocks_the_ending_and_preserves_each_audience(client: TestClient) -> None:
    sid = gates(client, 4)
    split_gates(client, sid, 4)
    before = state(client, sid)
    assert "缺少同次揭晓记录" in ending_card(client, before)
    assert "单独确认后" in client.get(f"/app/sessions/{sid}/keeper").text
    lines = ("只听到「妈，今天」。", "只听到「我自己走」。")
    form = editor(client, sid) | {"text_0": lines[0], "text_1": lines[1]}
    partial = client.post(path(sid), data=form | {"beat_1": ""})
    assert "现在发送将错过这个结局" in partial.text and "还缺西门磅房" in partial.text
    assert "本次已配齐" in client.post(path(sid), data=form).text
    assert state(client, sid) == before
    confirm = preview(client, sid, form)
    assert client.post(path(sid), data=confirm, follow_redirects=False).status_code == 303
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert assess_scenario_conclusion(after, after.scenario.conclusions[0]).eligible
    assert "已同次揭晓" in ending_card(client, after)
    assert client.post(path(sid), data=confirm).status_code == 409
    assert state(client, sid) == after
    for i, actor in enumerate(SEATS):
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        )
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            recap = player.get(f"/app/sessions/{sid}/investigator/{actor}/recap")
            assert recap.status_code == 200
            for visible in (view.model_dump_json(), recap.text):
                assert lines[i // 2] in visible and lines[1 - i // 2] not in visible
                assert all(s not in visible for s in ("同步条件", "一声铃响", "simultaneous_outcomes", "她拆自己的工作服"))
    move(client, after, SEATS[0], 0)
    assert conclude(client, state(client, sid)).status_code == 201


def test_branches_cannot_reuse_sync_or_join_results_in_the_same_game_minute(client: TestClient) -> None:
    sid = gates(client, 2)
    sources = split_gates(client, sid, 2)
    before = state(client, sid)
    confirmation = preview(client, sid, editor(client, sid))
    assert client.post(path(sid), data=confirmation, follow_redirects=False).status_code == 303
    published = state(client, sid)
    keys = published.scenario.conclusions[0].simultaneous_beat_ids
    assert confirmed_together(published, keys)
    for change in ("link", "actor", "event", "removed"):
        copy = published.model_copy(deep=True)
        entry, = [e for e in copy.audit_log if e.action == AuditActionType.SIMULTANEOUS_OUTCOMES]
        if change == "link":
            entry.details["results"][keys[1]] = entry.details["results"][keys[0]]
        elif change == "actor":
            entry.actor_id = SEATS[0]
        elif change == "event":
            copy.timeline[-1].text = "另一条记录"
        else:
            copy.audit_log.remove(entry)
        assert not confirmed_together(copy, keys)
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    assert client.post(path(sid), data=confirmation).status_code == 409
    for i, source in enumerate(sources):
        assert send(client, state(client, sid), i, [source], [SEATS[i]]).status_code == 201
    current = state(client, sid)
    assert set(keys) <= set(current.progress_state.completed_beats)
    assert assess_scenario_conclusion(current, current.scenario.conclusions[0]).missing_simultaneous_outcomes
    card = ending_card(client, current)
    assert "不能补记同步" in card and 'name="override_confirmed"' not in card
    refused = conclude(client, current, override_confirmed=True, override_reason="游戏时间相同。")
    assert refused.status_code == 400 and "分队同时揭晓" in refused.text
    assert state(client, sid) == current
    assert conclude(client, current, 2).status_code == 201


def test_single_investigator_can_return_the_pen(client: TestClient) -> None:
    sid = gates(client, 1)
    card = ending_card(client, state(client, sid))
    assert "本桌人数不足" in card and path(sid) not in card and "去记录实际剧情结果" not in card
    source = submit_choice(client, sid, SEATS[0], "请母亲放下代签，从窗缝递进笔。")
    current = state(client, sid)
    result = record(
        client, current, confirmed_beat_id=current.scenario.conclusions[1].required_completed_beat_ids[0],
        narration_text="窗内有人写下向左倾的签名。", source_player_action_ids=[source],
        visibility_scope="investigator_private", recipient_actor_id=SEATS[0], recipient_actor_ids=[],
    )
    assert result.status_code == 201, result.text
    assert conclude(client, state(client, sid), 1).status_code == 201


def sites(count: int) -> dict[str, Any]:
    data = payload()
    data["timed_plot"] = []
    data["scenes"][2]["entry_policy"] = "open"
    if count == 4:
        data["scenes"].append(data["scenes"][2] | {"key": 4, "title": "邮局前台"})
    for key in range(3, count + 1):
        data["keeper_outcomes"].append(data["keeper_outcomes"][0] | {"key": key, "scene": key, "title": f"现场{key}"})
    data["endings"][0].update(
        required_timed_events=[], required_outcomes=[], simultaneous_outcomes=list(range(1, count + 1)),
    )
    data["endings"].append({"key": 2, "title": "分头撤退", "outcome": "abandoned", "epilogue": "各自返回了家中。"})
    return data


@pytest.mark.parametrize("count", [2, 3, 4])
def test_one_ruling_can_link_two_to_four_locations(client: TestClient, count: int) -> None:
    sid = start(client, data=sites(count), count=count)
    for i in range(1, count):
        move(client, state(client, sid), SEATS[i], i)
    for actor in SEATS[:count]:
        submit_choice(client, sid, actor, "核对现场。")
    page = client.get(path(sid))
    draft = HiddenFields(page.text).values | {"intent": "preview"}
    for i, key in enumerate(state(client, sid).scenario.conclusions[0].simultaneous_beat_ids):
        draft.update({f"beat_{i}": key, f"text_{i}": f"现场回执{i}"})
    result = client.post(path(sid), data=preview(client, sid, draft), follow_redirects=False)
    assert result.status_code == 303
    assert conclude(client, state(client, sid)).status_code == 201


@pytest.mark.parametrize("refs", [[1], [1, 1], [1, 3], [True, 2], [1, "2"]])
def test_reject_unusable_group_references(refs: list[object]) -> None:
    data = sites(2)
    data["endings"][0]["simultaneous_outcomes"] = refs
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_editor_and_compiled_import_require_compatible_sites_and_an_alternative() -> None:
    draft = read_last_goodnight()
    values = draft_form_values(draft)
    key = "ending_1_simultaneous_outcomes"
    assert parse_draft(values | {key: "1，2"}) == draft
    with pytest.raises(ValueError, match="同次揭晓"):
        parse_draft(values | {key: "1,,2"})
    for field, value in (("result_1_scene", "3"), ("result_1_requires_scene_player_declarations", ""),
                         ("ending_1_excluded_outcomes", "1")):
        with pytest.raises(ValueError):
            parse_draft(values | {field: value})
    with pytest.raises(ValidationError, match="保留至少一个"):
        ScenarioAuthoringDraft.model_validate(draft.model_dump() | {"endings": draft.endings[:1]})
    compiled = draft.compile("b" * 32).model_dump()
    with pytest.raises(ValidationError, match="保留至少一个"):
        ScenarioScaffold.model_validate(compiled | {"conclusions": compiled["conclusions"][:1]})
    compiled["conclusions"][0]["required_completed_beat_ids"] = []
    with pytest.raises(ValidationError, match="必要结果"):
        ScenarioScaffold.model_validate(compiled)
    old = read_three_minute_tide()
    assert "simultaneous_outcomes" not in old.model_dump_json()
    assert "simultaneous_beat_ids" not in old.compile("c" * 32).model_dump_json()
