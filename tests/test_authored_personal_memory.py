from __future__ import annotations

from html import escape

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from coc_runner.api.scenario_form import parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.helpers import story
from tests.test_authored_npc_schedule import clock, state
from tests.test_document_consultation import A, B, root, seat
from tests.test_keeper_timed_plot import event_path, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create
from tests.test_personal_memories import (
    ASK, DETAIL, SCENE, card, desk, keeper, offer, post, response, start,
)
from tests.test_simultaneous_endings import activate


def test_editor_keeps_the_prompt_private_and_optional_through_save_and_import(client: TestClient) -> None:
    draft = read_bundled_draft("last-goodnight.json")
    question = draft.timed_plot[0].memory_question
    assert "厂门钥匙" in question
    draft_form = EditorForm(client.get("/app/scenarios/examples/last-goodnight").text).values
    assert draft_form["timed_1_memory_question"] == question
    unsafe = "瓷杯上刻着什么？\n</textarea><script>问号</script>"
    draft_form["timed_1_memory_question"] = unsafe.replace("\n", "\r\n")
    draft_form.pop("timed_1_individual_narration")
    saved = client.post("/app/scenarios/workcopies/save", data=story(draft_form))
    assert saved.status_code == 200 and escape(unsafe) in saved.text and unsafe not in saved.text
    fields = EditorForm(saved.text).values
    fields["timed_1_individual_narration"] = "true"
    compiled = parse_draft(fields)
    assert compiled.timed_plot[0].memory_question == unsafe
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("test.json", compiled.portable_json())})
    assert parse_draft(EditorForm(imported.text).values) == compiled
    assert unsafe not in imported.text
    fields.pop("timed_1_memory_question")
    assert "memory_question" not in parse_draft(fields).model_dump_json()


def test_only_one_individual_window_and_no_silent_change_to_compiled_story() -> None:
    draft = read_bundled_draft("last-goodnight.json")
    data = draft.model_dump(mode="json")
    first = data["timed_plot"][0]
    first.pop("decision_group")
    first.pop("additional_decision_scenes")
    for edit in ({"individual_narration": False}, {"memory_question": "物" * 241}, {"memory_question": 123}):
        with pytest.raises(ValidationError):
            ScenarioAuthoringDraft.model_validate(data | {"timed_plot": [first | edit]})
    with pytest.raises(ValidationError, match="整个剧本只能有一件定时事件在开场时问小事"):
        ScenarioAuthoringDraft.model_validate(data | {"timed_plot": [first, first | {"key": 2}]})
    original = draft.compile("d" * 32).model_dump(mode="json")
    original["timed_plot"][0]["memory_question"] = "改写"
    with pytest.raises(ValidationError, match="私人伏笔"):
        ScenarioScaffold.model_validate(original)


def _two_windows(client: TestClient) -> str:
    data = read_bundled_draft("last-goodnight.json").model_dump(mode="json")
    first = data["timed_plot"][0]
    first.pop("decision_group")
    first.pop("additional_decision_scenes")
    data["timed_plot"].append(first | {"key": 2, "title": "另一个抽屉", "memory_question": ""})
    draft = ScenarioAuthoringDraft.model_validate(data)
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("case.json", draft.portable_json())})
    assert imported.status_code == 200
    return create(client, EditorForm(imported.text).values | {
        "keeper_name": "主持人", "financial_reference": "modern", "campaign_era_review_confirmed": "true",
        "investigator_1_name": "学徒", "investigator_2_name": "师傅",
    })


def _invite(client: TestClient, sid: str, actor: str = A) -> SessionState:
    now = state(client, sid)
    plan = now.scenario.timed_plot[0]
    assert post(client, desk(sid), keeper(now, actor) | {"recall_plan_id": plan.plan_id}).status_code == 303
    return state(client, sid)


def test_edited_question_before_clock_and_only_that_seat_in_that_scene(client: TestClient) -> None:
    sid = _two_windows(client)
    now = state(client, sid)
    plan, other = now.scenario.timed_plot
    html = client.get(desk(sid)).text
    assert plan.memory_question in html and plan.title in html and "23:05" in html and "收发室" in html
    assert not now.personal_memories
    assert post(client, desk(sid), keeper(now) | {"recall_plan_id": other.plan_id}).status_code == 409
    with seat(client, sid, A) as player:
        assert plan.memory_question not in player.get(card(sid)).text
        asked = _invite(client, sid)
        page = player.get(card(sid)).text
        assert ASK in page
        assert not any(s in page for s in (plan.plan_id, plan.title, plan.memory_question, "23:05"))
        assert post(player, card(sid), response(asked) | {"recall_plan_id": other.plan_id}).status_code == 400
        assert post(player, card(sid), response(asked)).status_code == 303
    activate(client, sid)
    assert clock(client, sid, 9).status_code == 201
    current = state(client, sid)
    revision = current.personal_memories[A].revision
    assert "想起来</button>" not in client.get(desk(sid)).text
    assert post(client, desk(sid), keeper(current, recall=True)).status_code == 409
    html = client.get(desk(sid).removesuffix("/memories")).text
    assert "第 9 天 23:05" in html and html.count(f'value="{revision}"') == 1
    payload = request_data(current, text=SCENE, recipient_actor_id=A, recall_revision=revision)
    assert client.post(event_path(current, 1), json=payload).status_code == 409
    assert client.post(event_path(current, 0), json=payload | {"recipient_actor_id": B}).status_code == 409
    assert state(client, sid) == current
    assert client.post(event_path(current, 0), json=payload).status_code == 201
    after = state(client, sid)
    assert after.timed_plot[0].personal_receipts[A] == after.personal_memories[A].event_id
    assert SessionState.model_validate_json(after.model_dump_json()) == after
    with seat(client, sid, B) as other_player:
        view = client.app.state.session_service.get_session_view(
            sid, viewer_role=ViewerRole.INVESTIGATOR, viewer_id=B,
        ).model_dump_json()
        pages = other_player.get(card(sid, B)).text + other_player.get(root(sid, B)).text
        assert not any(s in view + pages for s in (ASK, DETAIL, SCENE, plan.memory_question, plan.title, revision))
    for edit in ({"game_day": 1}, {"minute_of_day": 0}, {"memory_question": ""}):
        invalid = after.model_dump(mode="json")
        invalid["timed_plot"][0].update(edit)
        with pytest.raises(ValidationError, match="私人伏笔"):
            SessionState.model_validate(invalid)
    invalid = after.model_dump(mode="json")
    invalid["personal_memories"][A].pop("recall_plan_id")
    with pytest.raises(ValidationError):
        SessionState.model_validate(invalid)


def test_passing_the_moment_never_blocks_play_or_reuses_a_late_offer(client: TestClient) -> None:
    sid = start(client)
    asked = _invite(client, sid)
    with seat(client, sid, A) as player:
        assert post(player, card(sid), response(asked)).status_code == 303
    _invite(client, sid, B)
    activate(client, sid)
    assert clock(client, sid, 1).status_code == 201
    now = state(client, sid)
    assert client.post(event_path(now, 0), json=request_data(now, recipient_actor_id=A)).status_code == 201
    delivered = state(client, sid)
    assert not delivered.personal_memories[A].event_id
    assert delivered.timed_plot[0].status == "pending"
    with seat(client, sid, A) as player:
        html = player.get(card(sid)).text
        assert "已经结束" in html and "<textarea" not in html
        assert post(player, card(sid), response(delivered)).status_code == 409
        assert post(player, card(sid), response(delivered, detail="")).status_code == 303
        assert "没有回答 · 已经结束" in player.get(card(sid)).text
    now = state(client, sid)
    assert client.post(event_path(now, 0), json=request_data(now, decision="skip")).status_code == 201
    skipped = state(client, sid)
    with seat(client, sid, B) as other:
        assert "已经结束" in other.get(card(sid, B)).text
        assert post(other, card(sid, B), response(skipped, B)).status_code == 409
    assert state(client, sid) == skipped


def test_full_length_multiline_question_survives_browser_line_endings(client: TestClient) -> None:
    sid = start(client, 1)
    now = state(client, sid)
    prompt = "钥" * 119 + "\n" + "匙" * 120
    form = keeper(now) | {"recall_plan_id": now.scenario.timed_plot[0].plan_id,
                           "question": prompt.replace("\n", "\r\n")}
    assert post(client, desk(sid), form).status_code == 303
    assert state(client, sid).personal_memories[A].question == prompt


def test_rollback_clears_the_offer_without_widening_consent_and_free_asks_still_work(client: TestClient) -> None:
    sid = start(client)
    free = offer(client, sid, B).personal_memories[B]
    assert "recall_plan_id" not in free.model_dump()
    asked = _invite(client, sid)
    with seat(client, sid, A) as player:
        assert post(player, card(sid), response(asked)).status_code == 303
        offered = state(client, sid)
        assert post(player, card(sid), response(offered, detail="")).status_code == 303
        assert client.post(f"/sessions/{sid}/rollback", json={"target_version": offered.state_version}).status_code == 200
        reset = state(client, sid)
        assert reset.personal_memories[A] == asked.personal_memories[A]
        assert DETAIL not in player.get(card(sid)).text
        assert post(player, card(sid), response(reset)).status_code == 303
    activate(client, sid)
    now = state(client, sid)
    assert post(client, desk(sid), keeper(now, recall=True)).status_code == 409
    assert post(client, desk(sid), keeper(now, B, recall=True)).status_code == 303
