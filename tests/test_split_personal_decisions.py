"""A shared trigger may reach several rooms, but a personal answer belongs to just one."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_beat_outcome import investigator_personal_ending_choices
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion, keeper_afterword_suggestions
from coc_runner.main import create_app
from tests.test_authored_afterwords import publish, start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_schedule import clock
from tests.test_authored_timed_plot_ending import conclude
from tests.test_document_consultation import A, B, C, D, root, seat, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_private_scene_decisions import GROUP, answer, ask, form, open_desk, send, settle


def test_each_declared_place_must_have_its_own_branch_and_round_trip() -> None:
    draft = read_bundled_draft("last-goodnight.json")
    fields = draft_form_values(draft)
    key = "timed_1_additional_decision_scenes"
    assert parse_draft(fields | {key: "2、3"}) == draft
    case = draft.compile("a" * 32)
    assert case.timed_plot[0].delivery_scenes == tuple(scene.scene_id for scene in case.scenes)
    for bad in ("", "1,2,3", "2,2,3", "2", "2,3,4", "2,,3", "大厅", "0,3"):
        with pytest.raises(ValueError):
            parse_draft(fields | {key: bad})
    with pytest.raises(ValueError, match="对应哪一组个人结局"):
        parse_draft(fields | {"timed_1_decision_group": ""})


def test_single_room_legacy_receipts_stay_readable_and_local(client: TestClient) -> None:
    data = read_bundled_draft("last-goodnight.json").model_dump()
    data["timed_plot"][0].pop("additional_decision_scenes")
    data["keeper_outcomes"] = [o for o in data["keeper_outcomes"] if o["key"] <= 7]
    data["endings"][0]["personal_afterwords"] = data["endings"][0]["personal_afterwords"][:4]
    sid = start(client, data=data, count=2)
    assert clock(client, sid, 1).status_code == 201
    move(client, state(client, sid), B, 1)
    current = ask(client, state(client, sid), A, "你会留下吗？")
    assert client.post(event_path(current, 0), json=request_data(current, recipient_actor_id=B, text="不能送达")).status_code == 400
    choice = answer(client, current, A, "我带走。")
    assert settle(client, state(client, sid), A, choice, 6).status_code == 201
    saved = state(client, sid).model_dump_json()
    assert "decision_locations" not in saved and "additional_decision_scene" not in saved
    assert (A, GROUP) in investigator_personal_ending_choices(SessionState.model_validate_json(saved))


def test_split_table_reopens_and_rings_together_after_four_private_endings(client: TestClient) -> None:
    sid = open_desk(client, 4).session_id
    actors = (A, B, C, D)
    replies = ("缝好衣兜", "把扣子收起来", "留给接班人", "称完带回家")
    for i, actor in enumerate(actors):
        move(client, state(client, sid), actor, 1 + i // 2)
    desk = client.get(f"/app/sessions/{sid}/keeper").text
    assert "工友1 · 东门更衣间" in desk and "工友4 · 西门磅房" in desk
    for i, actor in enumerate(actors):
        ask(client, state(client, sid), actor, f"你的私问{i}，交给谁？")
    now = state(client, sid)
    entry, = now.timed_plot
    assert entry.status == "narrated"
    assert entry.decision_locations == {actor: entry.delivery_scenes[1 + i // 2] for i, actor in enumerate(actors)}
    refs = [answer(client, state(client, sid), actor, replies[i]) for i, actor in enumerate(actors)]
    pending = state(client, sid)
    assert not investigator_personal_ending_choices(pending)
    for actor, wrong in ((A, 10), (C, 9), (B, 7)):
        result = settle(client, pending, actor, refs[actors.index(actor)], wrong)
        assert result.status_code == 400 and "要等本人私下回应这件事" in result.text
    assert state(client, sid) == pending
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        _join(resumed, "keeper", sid)
        desk = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert "工友1（东门更衣间）" in desk and "工友4（西门磅房）" in desk
        for i, actor in enumerate(actors):
            result = settle(resumed, state(resumed, sid), actor, refs[i], 8 + i, narration_text=f"私下收尾{i}。")
            assert result.status_code == 201, result.text
        current = state(resumed, sid)
        assert len(investigator_personal_ending_choices(current)) == 4
        assert not assess_scenario_conclusion(current, current.scenario.conclusions[0]).eligible
        for actor in actors:
            submit_choice(resumed, sid, actor, "听到信号就拉绳。")
        together = publish(resumed, sid)
        ending = together.scenario.conclusions[0]
        assert assess_scenario_conclusion(together, ending).eligible
        drafts = keeper_afterword_suggestions(together, ending)
        lines = {a.outcome: a.text for a in read_bundled_draft("last-goodnight.json").endings[0].personal_afterwords}
        for i, actor in enumerate(actors):
            assert {d.text for d in drafts[actor]} == {lines[1 + i // 2], lines[8 + i]}
        assert conclude(resumed, together).status_code == 201
        for i, actor in enumerate(actors):
            with seat(resumed, sid, actor) as player:
                page = player.get(root(sid, actor) + "/personal-decisions").text
                public = player.get(root(sid, actor) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                assert "收到问题时：" + ("东门更衣间" if i < 2 else "西门磅房") in page
                for j in range(4):
                    for line in (f"你的私问{j}", replies[j], f"私下收尾{j}"):
                        assert (line in page) == (i == j)
                        assert line not in public.text
                    assert lines[8 + j] not in page + public.text


def test_moving_between_valid_rooms_neither_reissues_nor_reassigns_the_choice(client: TestClient) -> None:
    sid = open_desk(client, 2).session_id
    move(client, state(client, sid), A, 1)
    east = ask(client, state(client, sid), A, "你会把衣扣留下吗？")
    move(client, east, A, 2)
    west = state(client, sid)
    assert client.post(event_path(west, 0), json=request_data(west, recipient_actor_id=A, text="再次提问")).status_code == 400
    with seat(client, sid, A) as player:
        page = player.get(root(sid, A) + "/personal-decisions").text
        assert "收到问题时：东门更衣间" in page and "回到收到" in page and "私下回应</button>" not in page
        assert send(player, west, A, **form(west, A, "改主意")).status_code == 409
    assert state(client, sid) == west
    move(client, west, A, 1)
    reply = answer(client, state(client, sid), A, "我带走衣扣。")
    assert settle(client, state(client, sid), A, reply, 9).status_code == 201


def test_foreign_receipts_and_shifted_rooms_do_not_restore(client: TestClient) -> None:
    sid = open_desk(client, 2).session_id
    move(client, state(client, sid), A, 1)
    delivered = ask(client, state(client, sid), A, "交给谁？")
    entry = delivered.timed_plot[0]
    for locations in ({}, {B: entry.scene_id}, {A: "elsewhere"}, {A: entry.delivery_scenes[2]}):
        data = delivered.model_dump(mode="json")
        data["timed_plot"][0]["decision_locations"] = locations
        with pytest.raises(ValidationError, match="个人抉择"):
            SessionState.model_validate(data)
    data = delivered.model_dump(mode="json")
    data["audit_log"][-1]["details"]["decision_actor_id"] = B
    with pytest.raises(ValidationError, match="交付记录"):
        SessionState.model_validate(data)
    data = delivered.model_dump(mode="json")
    real = data["audit_log"][-1]
    conflict = real | {"details": real["details"] | {"decision_scene_id": entry.delivery_scenes[2]}}
    for pair in ([real, conflict], [conflict, real]):
        with pytest.raises(ValidationError, match="重复的主持人交付记录"):
            SessionState.model_validate(data | {"audit_log": data["audit_log"][:-1] + pair})


def test_expired_room_cannot_borrow_another_rooms_open_window(client: TestClient) -> None:
    data = read_bundled_draft("last-goodnight.json").model_dump()
    data["timed_plot"].append(dict(key=2, scene=2, title="锁门", keeper_note="锁门。", game_day=1, hour=23, minute=25))
    for branch in data["keeper_outcomes"]:
        if branch["key"] in (8, 9):
            branch["deadline_timed_event"] = 2
    sid = start(client, data=data, count=2)
    assert clock(client, sid, 1).status_code == 201
    move(client, state(client, sid), A, 1)
    move(client, state(client, sid), B, 2)
    east = ask(client, state(client, sid), A, "衣扣？")
    both = ask(client, east, B, "饭盒？")
    with seat(client, sid, A) as player:
        assert "时限已过" in player.get(root(sid, A) + "/personal-decisions").text
        assert send(player, both, A, **form(both, A, "已过期")).status_code == 409
    assert answer(client, both, B, "留给接班人。")
