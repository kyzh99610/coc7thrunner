from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_seek import VisitPlan, visit_cue, visit_still_live
from coc_runner.main import create_app
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_schedule import _execute, _register
from tests.test_npc_letters import A, B, C, D, PRIVATE, _advance, _fix_roll, _join, _post, desk, move, ready, root, seal, seat, state
from tests.test_npc_private_address import address


WORDS = "校准室的 <旧挂钟> 少了一根针。"


def arrange(client: TestClient, s: SessionState, **options: str) -> Response:
    data = {"recipient": A, "interval": "0", "alone": "yes", "start": "00:00", "end": "00:00"}
    return _post(client, s, "seek", **(data | options))


def invite(client: TestClient, s: SessionState, **options: str) -> Response:
    data = {"recipient": A, "message": WORDS, "scene_id": s.scenario.scenes[0].scene_id}
    return _post(client, s, "invite", **(data | options))


def answer(p: TestClient, s: SessionState, actor: str = A, **options: str) -> Response:
    form = {"expected_state_version": str(s.state_version), "decision": "listen",
            "invitation_id": s.npc_investigations[0].seek.invitation.letter_id}
    return p.post(root(s.session_id, actor) + "/answer-visit", data=form | options, follow_redirects=False)


def test_plan_stops_clock_but_only_participant_can_hear_approved_report(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    initial = ready(client, 4)
    sid = initial.session_id
    move(client, sid, [A], 2)
    split = state(client, sid)
    assert arrange(client, split, interval="10", start="16:51", end="18:00").status_code == 303
    before = state(client, sid)
    assert before.timeline == split.timeline and before.canonical_state == split.canonical_state
    assert before.authoritative_actions == split.authoritative_actions
    assert "5 分钟后停表" in client.get(desk(sid)).text
    there = split.scenario.scenes[1].scene_id
    travel = {"arrival_confirmed": "true", "scene_id": there, "enclose_clue": "true"}
    assert invite(client, before, **travel).status_code == 409
    assert plan(client, sid, "start", hours=0, minutes=9, label="检查挂钟").status_code == 303
    moment = state(client, sid)
    assert moment.pending_clock_plan.remaining_minutes == 4
    assert moment.canonical_state.npc_runtime == split.canonical_state.npc_runtime
    assert moment.scenario == split.scenario
    assert "让同伴上前邀谈" in client.get(desk(sid)).text
    for change in ({"arrival_confirmed": "false"}, {"recipient": B}, {"scene_id": split.scenario.scenes[0].scene_id}):
        assert invite(client, moment, **(travel | change)).status_code == 409
    with seat(client, sid, A) as player:
        assert invite(player, moment, **travel).status_code == 403
        assert "听听看" not in player.get(root(sid, A)).text
    assert state(client, sid) == moment
    assert invite(client, moment, **travel).status_code == 303
    offered = state(client, sid)
    task = offered.npc_investigations[0]
    token = task.seek.invitation.letter_id
    assert offered.scenario.clues == initial.scenario.clues
    assert offered.canonical_state.npc_runtime[task.npc_id].active_scene_id == there
    assert offered.investigator_scenes == split.investigator_scenes and offered.current_scene == split.current_scene
    assert offered.pending_clock_plan == moment.pending_clock_plan
    assert visit_still_live(offered, task)
    assert _post(client, offered, "withhold", reason="收回").status_code == 409
    assert seal(client, offered).status_code == 400
    assert _post(client, offered, "report", delivery="remote", narration="不能改用其他方式",
                 **{f"recipient__{B}": "true"}).status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as host:
        _join(host, "keeper", sid)
        assert state(host, sid) == offered
        for actor in (A, B, C, D):
            with seat(host, sid, actor) as p:
                page = p.get(root(sid, actor))
                assert page.status_code == 200
                assert ("林霜想和你谈谈" in page.text) == (actor == A)
                assert (token in page.text) == (actor == A)
                assert not any(mark in page.text for mark in (task.task_id, PRIVATE, escape(WORDS), task.seek.invitation.enclosure))
                if actor != A:
                    assert answer(p, offered, actor).status_code == 409
                    assert answer(p, offered, A).status_code == 403
        with seat(host, sid, A) as p:
            for edit in ({"decision": "auto"}, {"message": "改写"}, {"recipient": B}, {"enclose_clue": "true"}):
                assert answer(p, offered, **edit).status_code == 400
            assert answer(p, offered, invitation_id="not-the-offer").status_code == 409
            assert state(host, sid) == offered
            assert answer(p, offered).status_code == 303
            assert answer(p, offered).status_code == 409
        heard = state(host, sid)
        assert heard.npc_investigations[0].status == "reported"
        assert heard.timeline[-1].visible_to == [A] and heard.timeline[-1].text.endswith(WORDS)
        assert heard.scenario.clues[0].owner_actor_ids == [A] and calls == [60]
        assert plan(host, sid, "resume").status_code == 303
        assert state(host, sid).pending_clock_plan is None
        for actor in (A, B):
            with seat(host, sid, actor) as p:
                for path in ("", "/recap"):
                    html = p.get(root(sid, actor) + path).text
                    assert (escape(WORDS) in html) == (actor == A)
                    assert not any(mark in html for mark in (WORDS, PRIVATE, token, "听听看"))
        public = host.get(f"/app/sessions/{sid}/recap/export?scope=public&format=json")
        assert public.status_code == 200 and WORDS not in str(public.json())


def test_personal_statement_can_be_quoted_only_after_listening(client: TestClient) -> None:
    initial = ready(client, 2)
    sid = initial.session_id
    assert arrange(client, initial, alone="no").status_code == 303
    assert invite(client, state(client, sid), record_statement="true").status_code == 303
    offered = state(client, sid)
    assert not offered.npc_conversations
    with seat(client, sid, A) as p:
        assert answer(p, offered).status_code == 303
    heard = state(client, sid)
    record, = heard.npc_conversations
    assert record.report_delivery == "visit" and record.text == WORDS and record.heard_by_actor_ids == [A]
    assert record.source_scene_id == initial.scenario.scenes[0].scene_id
    for actor in (B, A):
        with seat(client, sid, actor) as player:
            url = root(sid, actor)
            page = player.get(url).text
            assert ("同伴主动邀谈" in page) == (actor == A)
            assert (f'id="npc-conversation-{record.record_id}"' in page) == (actor == A)
            assert (escape(WORDS) in page) == (actor == A)
            response = player.post(url + "/action", data={
                "expected_state_version": str(heard.state_version), "action_text": "我追问她，发现时还有谁在附近？",
                "npc_conversation_record_id": record.record_id,
            }, follow_redirects=False)
            if actor == B:
                assert response.status_code in {400, 403} and escape(WORDS) not in response.text
                assert state(client, sid) == heard
            else:
                assert response.status_code in {200, 201, 303}
    action, = inspect_player_turn(state(client, sid)).source_actions
    assert action.structured_action["npc_conversation_reference"]["text"] == WORDS


def test_only_this_persons_in_person_exchange_resets_interval(client: TestClient) -> None:
    s = ready(client, 2, delay=3)
    sid = s.session_id
    assert arrange(client, s, interval="9", alone="no").status_code == 303
    for actor, wait in ((B, 3), (A, 9)):
        now = state(client, sid)
        assert address(client, now, npc_id=s.scenario.npcs[0].npc_id, text="别在走廊谈。", private_listener_id=actor) == 303
        now = state(client, sid)
        cue = visit_cue(now, now.npc_investigations[0])
        assert cue.minutes == wait and cue.since_contact == (None if actor == B else 0)
    _advance(client, sid, 8)
    assert invite(client, state(client, sid)).status_code == 409
    _advance(client, sid, 1)
    assert invite(client, state(client, sid)).status_code == 303


def test_daily_hours_midnight_and_rejection_of_incomplete_plans(client: TestClient) -> None:
    s = ready(client, 2, private=True)
    for patch in ({"start": "22:60"}, {"end": "24:00"}, {"start": "4:03"}, {"interval": "-1"},
                  {"start": "12:00", "end": "12:00"}, {"alone": ""}, {"confirmed": "false"},
                  {"extra": "true"}, {"recipient": B}, {"recipient": "unknown"}):
        assert arrange(client, s, **patch).status_code in {400, 409}
    assert state(client, s.session_id) == s
    assert arrange(client, s, start="22:00", end="01:00", alone="no").status_code == 303
    now = state(client, s.session_id)
    cue = visit_cue(now, now.npc_investigations[0])
    assert cue.minutes == 314
    hours = VisitPlan(recipient=A, interval=60, alone=True, start=1320, end=60)
    assert [hours.until_window(m) for m in (1319, 1320, 1439, 1440, 1499, 1500)] == [1, 0, 0, 0, 0, 1260]


def test_due_schedule_and_other_actors_take_precedence(client: TestClient) -> None:
    s = ready(client, 2)
    sid = s.session_id
    npc = s.scenario.npcs[0].npc_id
    site = s.scenario.scenes[1].scene_id
    assert arrange(client, s).status_code == 303
    assert "等对方落单，现场还有其他调查员" in client.get(desk(sid)).text
    assert invite(client, state(client, sid)).status_code == 409
    move(client, sid, [A], 2)
    entry = _register(client, sid, npc_id=npc, expected_origin_scene_id=s.scenario.scenes[0].scene_id,
                      target_scene_id=site, game_day=1, hour=16, minute=48)
    _advance(client, sid, 2)
    assert "已到点的日程" in client.get(desk(sid)).text
    assert invite(client, state(client, sid), scene_id=site, arrival_confirmed="true").status_code == 409
    assert _execute(client, sid, entry).status_code == 201
    assert invite(client, state(client, sid), scene_id=site).status_code == 303


@pytest.mark.parametrize("reason", ["leave", "interrupted", "time", "withdraw", "decline"])
def test_interrupted_or_declined_invitation_does_not_reopen(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, reason: str,
) -> None:
    calls = _fix_roll(monkeypatch)
    initial = ready(client, 2)
    sid = initial.session_id
    move(client, sid, [B], 2)
    assert arrange(client, state(client, sid)).status_code == 303
    waiting = state(client, sid)
    assert invite(client, waiting, enclose_clue="true").status_code == 400
    assert invite(client, waiting, record_statement="true").status_code == 303
    offered = state(client, sid)
    with seat(client, sid, A) as p:
        if reason == "leave":
            move(client, sid, [A], 2)
            move(client, sid, [A], 1)
        elif reason == "interrupted":
            move(client, sid, [B], 1)
            move(client, sid, [B], 2)
        elif reason == "time":
            _advance(client, sid, 1)
        elif reason == "withdraw":
            assert _post(client, offered, "dismiss").status_code == 303
        else:
            assert answer(p, offered, decision="decline").status_code == 303
            assert "对方选择先不谈" in client.get(desk(sid)).text
            assert invite(client, state(client, sid)).status_code == 409
        current = state(client, sid)
        assert current.npc_conversations == initial.npc_conversations
        assert answer(p, offered, expected_state_version=str(current.state_version)).status_code == 409
        assert "听听看" not in p.get(root(sid, A)).text
        assert escape(WORDS) not in p.get(root(sid, A) + "/recap").text
        assert client.post(f"/sessions/{sid}/rollback", json={"target_version": offered.state_version}).status_code == 200
        reset = state(client, sid)
        assert not reset.npc_investigations[0].seek and reset.scenario == initial.scenario and calls == [60]
        assert answer(p, offered, expected_state_version=str(reset.state_version)).status_code == 409


def test_write_fault_and_double_response_preserve_single_approval(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = ready(client, 3)
    sid = s.session_id
    move(client, sid, [A], 2)
    assert arrange(client, state(client, sid)).status_code == 303
    now = state(client, sid)
    fields = {"arrival_confirmed": "true", "scene_id": now.scenario.scenes[1].scene_id}

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("injected failure")

    with monkeypatch.context() as m:
        m.setattr(client.app.state.session_service.repository, "save", fail)
        with pytest.raises(RuntimeError, match="injected failure"):
            invite(client, now, **fields)
    assert state(client, sid) == now
    assert invite(client, now, **fields).status_code == 303
    offered = state(client, sid)
    for key, value in (("recipient", B), ("alone", False), ("interval", 12)):
        data = offered.model_dump()
        data["npc_investigations"][0]["seek"][key] = value
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
    with seat(client, sid, A) as p, seat(client, sid, A) as q, ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda player: answer(player, offered), [p, q]))
        assert sorted(r.status_code for r in responses) == [303, 409]
    final = state(client, sid)
    assert final.state_version == offered.state_version + 1 and len(final.timeline) == len(offered.timeline) + 1
    data = final.model_dump()
    data["timeline"][-1]["visible_to"] = [A, B]
    with pytest.raises(ValidationError):
        SessionState.model_validate(data)


def test_guest_can_decline_without_seeing_the_report(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    cfg = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(cfg)) as host:
        s = ready(host, 1)
        sid = s.session_id
        assert arrange(host, s).status_code == 303
        assert invite(host, state(host, sid)).status_code == 303
        current = state(host, sid)
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(cfg, investigator_guest=access), base_url=origin, client=("192.168.24.15", 42000)) as p:
            assert p.get(access.join_path).status_code == 200
            p.headers["origin"] = origin
            joined = p.post(access.join_path, data={"code": host.app.state.session_role_access.code_for(sid, A)},
                            follow_redirects=False)
            assert joined.status_code == 303
            assert "听听看" in p.get(root(sid, A)).text
            assert answer(p, current, decision="decline").status_code == 303
            assert escape(WORDS) not in p.get(root(sid, A)).text
        assert state(host, sid).npc_investigations[0].seek.outcome == "declined"
