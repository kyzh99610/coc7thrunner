from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import PlayerActionRequest, SessionState
from coc_runner.domain.npc_agenda import next_searches, search_priorities
from coc_runner.domain.npc_conversation import prepare_npc_conversation_share
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_investigation import start
from tests.test_npc_agenda import choose
from tests.test_npc_briefing_investigation import ALAN, LEDGER, MESSAGE, SHIFT, shift_case
from tests.test_npc_clue_briefing import SHEN, meet, show
from tests.test_npc_investigation_promises import follow
from tests.test_npc_letters import A, B, C, D, _advance, _fix_roll, _post, desk, root, seat, state
from tests.test_npc_seek import answer, arrange, invite
from tests.test_personal_npc_pledges import scoped
from tests.test_web_session_role_access import LOCAL_ORIGIN


ASK = "请先查 <交班> 的时间，别惊动门房。"
YES = "等柜台空了我先去翻那张签条。"
NO = "今天轮到我值夜，不能离开。"


def ask(
    client: TestClient, s: SessionState, actor: str = A, npc: str = ALAN, *, evidence: bool = True, **edits: str,
) -> Response:
    fields = {"expected_state_version": str(s.state_version), "action_text": ASK, "favor_to_npc_id": npc}
    if evidence:
        fields.update(clue_id=MESSAGE, show_to_npc_id=npc)
    with seat(client, s.session_id, actor) as player:
        return player.post(root(s.session_id, actor) + "/action", data=fields | edits, follow_redirects=False,
                           headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"})


def respond(
    client: TestClient, s: SessionState, actor: str = A, npc: str = ALAN, plan: str = SHIFT, **edits: str,
) -> Response:
    act = next(a for a in inspect_player_turn(s).source_actions if a.actor_id == actor)
    fields = {"operator_id": s.keeper_id, "expected_state_version": str(s.state_version),
              "npc_id": npc, "source_player_action_id": act.action_id, "text": YES if plan else NO,
              "favor_plan_id": plan, "dialogue_confirmed": "true"}
    if act.structured_action.get("clue_reference"):
        fields["clue_seen"] = "true"
    with seat(client, s.session_id, "keeper") as keeper:
        return keeper.post(desk(s.session_id) + "/npc-dialogue-resolution", data=fields | edits, follow_redirects=False)


def test_private_favor_from_material_to_return_visit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = shift_case(client)
    calls = _fix_roll(monkeypatch, total_at_most=30)
    first = state(client, sid)
    with seat(client, sid, A) as player:
        assert 'name="favor_to_npc_id"' in player.get(root(sid, A)).text
    assert ask(client, first).status_code == 201
    pending = state(client, sid)
    assert pending.canonical_state == first.canonical_state and pending.progress_state == first.progress_state
    assert not search_priorities(pending) and not pending.npc_conversations
    assert pending.timeline[-1].visible_to == [A]
    assert ask(client, pending).status_code == 409
    keeper = client.get(desk(sid)).text
    assert "私下拜托 阿岚" in keeper and escape(ASK) in keeper and ASK not in keeper
    assert "答应优先查：阿岚比对换班签条" in keeper
    assert 'type="radio" name="favor_plan_id" value="" checked' in keeper
    assert '["favor_plan_id", "clue_seen"].includes(event.target.name)' in keeper
    assert respond(client, pending, clue_seen="false").status_code == 400
    assert respond(client, pending, dialogue_confirmed="false").status_code == 400
    assert state(client, sid) == pending
    assert respond(client, pending).status_code == 303
    assert respond(client, pending).status_code == 409
    with TestClient(create_app(client.app.state.settings)) as reopened:
        s = state(reopened, sid)
        assert s.state_version == pending.state_version + 1
        accepted, = s.npc_conversations
        assert accepted.heard_by_actor_ids == [A] and accepted.briefed_clue_id == MESSAGE
        assert accepted.investigation_plan_id == SHIFT
        assert search_priorities(s) == {ALAN: SHIFT} and not calls and not s.npc_investigations
        assert any(row.priority and not row.blocker and row.plan.plan_id == SHIFT for row in next_searches(s))
        assert "私下委托人：" in reopened.get(desk(sid)).text
        with seat(reopened, sid, A) as p:
            html = p.get(root(sid, A)).text
            assert "我的委托 · 当时答应优先查访" in html and escape(ASK) in html and YES in html
            assert ASK not in html and SHIFT not in html
        assert SHIFT not in scoped(reopened, sid, A)
        for other in (B, C, D):
            private = scoped(reopened, sid, other) + reopened.get(root(sid, other) + "/recap").text
            assert all(t not in private for t in (ASK, escape(ASK), YES, "favor_response", SHIFT, accepted.record_id))
        copy = prepare_npc_conversation_share(accepted, actor_id=A, target_actor_ids=[B], colocated_actor_ids=[A, B])
        assert ASK not in str(copy) and SHIFT not in str(copy)
        assert start(reopened, s, -1).status_code == 303
        assert not search_priorities(state(reopened, sid))
        assert "私下委托人：" in reopened.get(desk(sid)).text
        _advance(reopened, sid, 15)
        assert _post(reopened, state(reopened, sid), "roll").status_code == 303
        assert calls == [55]
        with seat(reopened, sid, "keeper") as keeper:
            assert arrange(keeper, state(reopened, sid), alone="no").status_code == 303
            assert invite(keeper, state(reopened, sid), scene_id=s.current_scene.scene_id,
                          enclose_clue="true", message="交班记录在背面。").status_code == 303
        with seat(reopened, sid, A) as p:
            assert answer(p, state(reopened, sid)).status_code == 303
        assert LEDGER in scoped(reopened, sid, A) and LEDGER not in scoped(reopened, sid, B)
        assert calls == [55]


def test_request_is_not_a_promise_or_an_unchecked_plan_selector(client: TestClient) -> None:
    sid = shift_case(client)
    meet(client, sid, SHEN)
    s = state(client, sid)
    for edit in ({"show_to_npc_id": SHEN}, {"show_to_npc_id": ""}, {"pledge_to_npc_id": ALAN},
                 {"clue_id": LEDGER}, {"favor_plan_id": SHIFT}, {"favor_to_npc_id": "unknown"}):
        assert ask(client, s, **edit).status_code == 400
    assert state(client, sid) == s
    assert ask(client, s).status_code == 201
    pending = state(client, sid)
    act, = inspect_player_turn(pending).source_actions
    payload = {"expected_state_version": str(pending.state_version), "operator_id": s.keeper_id,
               "source_player_action_id": act.action_id, "npc_id": ALAN, "clue_seen": "true",
               "text": YES, "dialogue_confirmed": "true"}
    path = desk(sid) + "/npc-dialogue-resolution"
    with seat(client, sid, B) as peer:
        assert peer.post(path, data=payload | {"favor_plan_id": SHIFT}, follow_redirects=False).status_code == 403
    assert client.post(path, data=payload | {"kind": "statement"}).status_code == 400
    assert state(client, sid) == pending
    for edit in ({"npc": SHEN}, {"plan": s.scenario.npc_investigation_plans[0].plan_id},
                 {"plan": "missing"}, {"kind": "promise"}, {"investigation_plan_id": SHIFT}):
        assert respond(client, pending, **edit).status_code == 400
    assert state(client, sid) == pending
    assert respond(client, pending, plan="").status_code == 303
    declined = state(client, sid)
    assert declined.npc_conversations[-1].briefed_clue_id == MESSAGE
    assert not search_priorities(declined) and start(client, declined, -1).status_code == 400
    assert "我的委托 · 当时未接下" in client.get(root(sid, A)).text
    assert show(client, declined, MESSAGE) == 303
    plain = state(client, sid)
    assert respond(client, plain).status_code == 400
    assert state(client, sid) == plain


def test_priority_never_replaces_another_investigators_pending_favor(client: TestClient) -> None:
    sid = shift_case(client)
    assert ask(client, state(client, sid)).status_code == 201
    assert ask(client, state(client, sid), B, action_text="另一个人单独委托").status_code == 201
    assert respond(client, state(client, sid)).status_code == 303
    one = state(client, sid)
    assert respond(client, one, B).status_code == 400
    assert state(client, sid) == one
    assert respond(client, one, B, plan="").status_code == 303
    assert "另一个人单独委托" not in scoped(client, sid, A)
    assert ASK not in scoped(client, sid, B)
    assert search_priorities(state(client, sid)) == {ALAN: SHIFT}


def test_non_contract_favor_survives_restore_until_keeper_closes_or_replaces_it(client: TestClient) -> None:
    sid = shift_case(client)
    meet(client, sid, SHEN)
    s = state(client, sid)
    plan = s.scenario.npc_investigation_plans[0]
    assert choose(client, s, 1).status_code == 303
    assert ask(client, state(client, sid), npc=SHEN, evidence=False).status_code == 201
    waiting = state(client, sid)
    assert respond(client, waiting, npc=SHEN, plan=plan.plan_id).status_code == 400
    assert choose(client, waiting, 1, clear=True).status_code == 303
    assert respond(client, state(client, sid), npc=SHEN, plan=plan.plan_id).status_code == 303
    original = state(client, sid)
    assert not original.npc_conversations[-1].investigation_plan_id
    row = next(row for row in next_searches(original) if row.plan == plan)
    assert row.priority and not row.blocker
    save = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, form = restore_form(client, sid, "autosave", save.snapshot_id)
    restored = client.post(path, data=form | {"expected_snapshot_version": str(save.version)}, follow_redirects=False)
    assert restored.status_code == 303
    other = state(client, restored.headers["location"].split("/")[3])
    assert search_priorities(other) == {SHEN: plan.plan_id}
    assert follow(client, other, "closed", "不再追查。").status_code == 303
    assert not search_priorities(state(client, other.session_id))
    assert state(client, sid) == original
    assert choose(client, original, 1).status_code == 303
    assert follow(client, state(client, sid), "closed", "原委托结束。").status_code == 303
    assert search_priorities(state(client, sid)) == {SHEN: s.scenario.npc_investigation_plans[1].plan_id}


def test_one_atomic_reply_and_no_reuse_of_forged_evidence(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = shift_case(client)
    s = state(client, sid)
    with pytest.raises(ValidationError):
        PlayerActionRequest(actor_id=A, action_text=ASK, favor_to_npc_id=ALAN, expected_state_version=s.state_version)
    with pytest.raises(PermissionError):
        client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
            actor_id=A, action_text=ASK, favor_to_npc_id=ALAN, expected_state_version=s.state_version,
            visibility_scope="investigator_private", visible_to=[A],
        ))
    assert ask(client, s).status_code == 201
    pending = state(client, sid)

    def fault(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(type(client.app.state.session_service.repository), "save", fault)
        with pytest.raises(RuntimeError, match="injected failure"):
            respond(client, pending)
    assert state(client, sid) == pending
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: respond(client, pending).status_code, range(2)))
    assert sorted(results) == [303, 409]
    final = state(client, sid)
    assert final.state_version == pending.state_version + 1 and len(final.npc_conversations) == 1
    for edit in ("actor", "observer", "missing", "plan", "target", "decision", "approval"):
        bad = final.model_dump(mode="json")
        source, response, private = bad["timeline"][-3:]
        if edit == "actor":
            source["actor_id"] = B
        elif edit == "observer":
            response["visible_to"].append(B)
        elif edit == "missing":
            bad["timeline"].pop()
        elif edit == "plan":
            private["npc_search_choice"]["plan_id"] = "plan.other"
        elif edit == "target":
            source["structured_payload"]["favor_to"]["npc_id"] = SHEN
        elif edit == "decision":
            response["structured_payload"]["favor_response"] = "declined"
        else:
            bad["audit_log"] = [r for r in bad["audit_log"] if "favor_plan_id" not in r["details"]]
        with pytest.raises(ValidationError):
            SessionState.model_validate(bad)
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": s.state_version}).status_code == 200
    reset = state(client, sid)
    assert not search_priorities(reset) and not reset.npc_conversations
    assert respond(client, pending).status_code == 409
