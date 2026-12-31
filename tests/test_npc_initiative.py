from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_approach import approach_cues
from coc_runner.domain.scenario_authoring import export_authored_draft
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_npc_investigation import start
from tests.test_authored_npc_placement import focus
from tests.test_authored_opening_time import activate
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _fix_roll, _post, _start
from tests.test_keeper_npc_schedule import _advance, _clock
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _share
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_clue_briefing import meet, reply, show
from tests.test_npc_private_address import address
from tests.test_original_scenario_authoring import create
from tests.test_personal_npc_pledges import A, B, accept, answer, offer, scoped, setup, state
from tests.test_simultaneous_endings import SEATS

INVITE = "我有点想念她写的字了。让我替你对对看？"
REQUEST = "劳驾，只拿手指比一比，别压坏纸。"
YES = "好，就在这儿，十分钟后回来找我。"


def settle(c: TestClient, sid: str, npc: str, outcome: str = "fulfilled", actor: str = A) -> None:
    original = accept(c, sid, npc, actor)
    assert not approach_cues(state(c, sid))
    assert offer(c, sid, npc, actor=actor, record=original, text="把笔还给秦阿姨。").status_code == 303
    assert not approach_cues(state(c, sid))
    assert answer(c, state(c, sid), npc, outcome, actor=actor, text="我记下了。").status_code == 303


def invite(c: TestClient, s: SessionState, listener: str = A) -> int:
    task, = s.scenario.npc_investigation_plans
    return address(c, s, npc_id=task.npc_id, approach_plan_id=task.plan_id, private_listener_id=listener, text=INVITE)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_offer_waits_for_personal_reply_then_separate_departure_and_scoped_report(
    client: TestClient, count: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    success = count % 2 == 0
    rolls = _fix_roll(monkeypatch, total_at_most=20 if success else None)
    sid, npc = setup(client, count)
    keeper = f"/app/sessions/{sid}/keeper"
    _clock(client, sid)
    settle(client, sid, npc)
    if count > 1:
        move(client, state(client, sid), B, 1)
        focus(client, sid, B)
    before = state(client, sid)
    task, = before.scenario.npc_investigation_plans
    cue, = approach_cues(before)
    assert cue.waiting_minutes == 5 and cue.listener_id == A
    assert invite(client, before) == 400 and state(client, sid) == before
    assert "还要等 5 分钟" in client.get(keeper).text
    assert plan(client, sid, "start", hours=0, minutes=25, label="找第二张纸").status_code == 303
    paused = state(client, sid)
    assert paused.pending_clock_plan.remaining_minutes == 20 and not paused.npc_investigations
    page = client.get(keeper).text
    assert "有人物想和调查员说话" in page and task.approach.line in page
    assert invite(client, paused, B) == 400
    assert address(client, paused, npc_id=npc, kind="promise", investigation_plan_id=task.plan_id) == 400
    assert _start(client, paused).status_code == 400
    assert state(client, sid) == paused
    assert invite(client, paused) == 303 and invite(client, paused) == 409
    invited = state(client, sid)
    invitation = invited.npc_conversations[-1]
    assert invitation.source_scene_id == task.scene_id
    assert invited.current_scene == before.current_scene
    assert not approach_cues(invited) and invite(client, invited) == 400
    assert start(client, invited).status_code == 400
    assert offer(client, sid, npc, record=invitation.record_id, text=REQUEST).status_code == 303
    pending = state(client, sid)
    assert f'<option value="{task.plan_id}">' in client.get(keeper).text
    assert answer(client, pending, npc, "promise", investigation_plan_id=task.plan_id, text=YES).status_code == 303
    with TestClient(create_app(client.app.state.settings)) as resumed:
        agreed = state(resumed, sid)
        assert not agreed.npc_investigations and not rolls and not approach_cues(agreed)
        assert start(resumed, agreed).status_code == 303
        for remaining in (15, 10):
            assert plan(resumed, sid, "resume").status_code == 303
            due = state(resumed, sid)
            assert due.pending_clock_plan.remaining_minutes == remaining
            assert not rolls and not due.npc_investigations[0].midway_receipt
        assert _post(resumed, due, "roll").status_code == 303
        rolled = state(resumed, sid)
        assert rolls == [55] and rolled.scenario == before.scenario
        message = "看，这是她的收笔。" if success else "灰沾上去了，去衣兜里找领料条吧。"
        fields = {"delivery": "in_person", "recipient__investigator-1": "true", "narration": message}
        shared = _post(resumed, rolled, "report", share_linked_clue="true", **fields)
        if not success:
            assert shared.status_code == 400 and state(resumed, sid) == rolled
            assert _post(resumed, rolled, "report", **fields).status_code == 303
        else:
            assert shared.status_code == 303
        final = state(resumed, sid)
        assert final.scenario.clues[0].owner_actor_ids == ([A] if success else [])
        assert final.current_scene == before.current_scene
        for actor in SEATS[:count]:
            view = scoped(resumed, sid, actor)
            for line in (INVITE, REQUEST, YES, message):
                assert (line in view) == (actor == A)
            assert all(x not in view for x in (task.title, task.assignment, task.approach.line,
                                                task.midway_message, task.plan_id, "requires_kept_pledge"))


@pytest.mark.parametrize("decision", ["broken", "closed"])
def test_disappointment_is_not_credit(client: TestClient, decision: str) -> None:
    sid, npc = setup(client)
    _clock(client, sid)
    settle(client, sid, npc, decision)
    _advance(client, sid, 55)
    s = state(client, sid)
    assert not approach_cues(s) and invite(client, s) == 400 and start(client, s).status_code == 400
    assert state(client, sid) == s


def test_untimed_promise_and_secondhand_quote_do_not_grant_permission(client: TestClient) -> None:
    sid, npc = setup(client)
    settle(client, sid, npc)
    keeper = f"/app/sessions/{sid}/keeper"
    assert "先设好剧情时间" in client.get(keeper).text and invite(client, state(client, sid)) == 400
    _clock(client, sid)
    _advance(client, sid, 5)
    ready = state(client, sid)
    key = ready.scenario.npc_investigation_plans[0].plan_id
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: invite(client, ready), range(2))) == [303, 409]
    rid = state(client, sid).npc_conversations[-1].record_id
    assert _share(client, rid, actor=A, targets=(B,), session_id=sid).status_code == 200
    assert _decide(client, rid, session_id=sid, operator_id=ready.keeper_id).status_code == 200
    assert INVITE in scoped(client, sid, B)
    assert offer(client, sid, npc, actor=B, record=rid, text=REQUEST).status_code == 303
    attempt = state(client, sid)
    assert f'<option value="{key}">' not in client.get(keeper).text
    assert answer(client, attempt, npc, "promise", actor=B, investigation_plan_id=key).status_code == 400
    assert state(client, sid) == attempt
    assert answer(client, attempt, npc, "statement", actor=B, text="还是请他自己来。").status_code == 303
    assert offer(client, sid, npc, record=rid, text="我宁可自己查。").status_code == 303
    assert answer(client, state(client, sid), npc, "statement", text="那我就不插手了。").status_code == 303
    assert start(client, state(client, sid)).status_code == 400


def test_restore_checks_order_private_source_and_exact_offer(client: TestClient) -> None:
    sid, npc = setup(client)
    _clock(client, sid)
    settle(client, sid, npc)
    _advance(client, sid, 5)
    assert invite(client, state(client, sid)) == 303
    invited = state(client, sid)
    key = invited.scenario.npc_investigation_plans[0].plan_id
    rid = invited.npc_conversations[-1].record_id
    assert offer(client, sid, npc, record=rid, text=REQUEST).status_code == 303
    assert answer(client, state(client, sid), npc, "promise", text=YES, investigation_plan_id=key).status_code == 303
    current = state(client, sid)
    assert SessionState.model_validate_json(current.model_dump_json()) == current
    for fault in ("listener", "order", "reference", "proof", "source", "clock", "public"):
        data = current.model_dump(mode="json")
        rows, events = data["npc_conversations"], data["timeline"]
        if fault == "listener":
            rows[-2]["heard_by_actor_ids"] = events[-3]["visible_to"] = [B]
        elif fault == "order":
            events.insert(-3, events.pop(-2))
        elif fault == "reference":
            rows[-1]["reply_to_record_id"] = rows[0]["record_id"]
        elif fault == "proof":
            data["authoritative_actions"][-2]["structured_action"].pop(PLAYER_DECLARATION_ROLE_PROOF)
        elif fault == "source":
            events[-1]["structured_payload"]["source_player_action_ids"] = []
        elif fault == "clock":
            events[-3]["recorded_world_time"]["minute_of_day"] -= 1
        else:
            events[-2]["visible_to"] = [A, B]
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
    assert start(client, current).status_code == 303
    data = state(client, sid).model_dump(mode="json")
    data["timeline"].insert(-2, data["timeline"].pop())
    with pytest.raises(ValidationError, match="出发前"):
        SessionState.model_validate(data)


def test_personal_credit_is_not_pooled_with_someone_elses_briefing(client: TestClient) -> None:
    fields = EditorForm(client.get("/app/scenarios/examples/last-goodnight").text).values
    sid = create(client, fields | {
        "keeper_name": "主持人", "financial_reference": "modern", "campaign_era_review_confirmed": "true",
        "investigator_1_name": "李一", "investigator_2_name": "蒋二",
        "search_1_briefing_clue": "2",
    })
    activate(client, sid)
    npc = state(client, sid).scenario.npcs[0].npc_id
    meet(client, sid, npc)
    _clock(client, sid)
    settle(client, sid, npc)
    _advance(client, sid, 20)
    s = state(client, sid)
    clue = s.scenario.clues[1].clue_id
    assert client.post(f"/app/sessions/{sid}/keeper/reveal/clues/{clue}", data={
        "operator_id": s.keeper_id, "expected_state_version": s.state_version, "reveal_confirmed": "true",
    }, follow_redirects=False).status_code == 303
    for actor in (B, A):
        assert not approach_cues(state(client, sid))
        assert show(client, state(client, sid), clue, actor=actor, npc=npc) == 303
        assert reply(client, state(client, sid), npc_id=npc) == 303
    cue, = approach_cues(state(client, sid))
    assert cue.listener_id == A and cue.waiting_minutes == 5
    move(client, state(client, sid), A, 1)
    _advance(client, sid, 5)
    assert not approach_cues(state(client, sid))
    move(client, state(client, sid), A, 0)
    assert invite(client, state(client, sid)) == 303


def test_authoring_saves_kept_pledge_gate_without_inventing_materials(client: TestClient) -> None:
    draft = read_bundled_draft("last-goodnight.json")
    fields = EditorForm(client.get("/app/scenarios/examples/last-goodnight").text).values
    assert fields["search_1_approach_requires_kept_pledge"] == "true"
    assert export_authored_draft(parse_draft(fields).compile("c" * 32)) == draft
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields))
    opened = client.get("/app/scenarios/workcopies/" + EditorForm(saved.text).values["workcopy_id"])
    assert parse_draft(EditorForm(opened.text).values) == draft
    for field, value in (("approach_requires_kept_pledge", ""), ("approach_requires_kept_pledge", "false"),
                         ("requires_witnessed_promise", ""), ("approach_line", "")):
        with pytest.raises(ValueError, match="他要主动来找玩家|要说的话|选项读不出来"):
            parse_draft(draft_form_values(draft) | {f"search_1_{field}": value})
