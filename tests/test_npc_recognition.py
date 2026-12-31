from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_approach import approach_cues
from coc_runner.domain.npc_conversation import prepare_npc_conversation_share, project_common_npc_conversations
from coc_runner.domain.npc_recognition import recognition_gaps
from coc_runner.main import create_app
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_document_consultation import root, seat
from tests.test_keeper_npc_schedule import _advance, _clock
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _share
from tests.test_keeper_timed_plot import move
from tests.test_npc_clue_briefing import meet
from tests.test_npc_initiative import invite, settle
from tests.test_npc_private_address import address
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_personal_npc_pledges import A, B, ACTION, YES, accept, answer, offer, scoped, setup, state

PAST = "墨水瓶藏在老窗台底下。"
STRANGER = "我们见过吗？<script>bad()</script>"
REMIND = "我让她看手上沾的蓝墨水。"
RECOVERED = "原来是借笔的孩子。"


def shared(c: TestClient, sid: str, npc: str) -> str:
    assert address(c, state(c, sid), npc_id=npc, private_listener_id="", publish_to_witnesses="true", text=PAST) == 303
    return state(c, sid).npc_conversations[-1].record_id


def change(c: TestClient, s: SessionState, npc: str, memory: str, kind: str = "forgot_you",
           actor: str = A, **opts: str) -> int:
    fields = {"private_listener_id": actor, "npc_id": npc, "memory_record_id": memory, "recognition_change": kind,
              "text": RECOVERED if kind == "recognized" else STRANGER, "recognition_confirmed": "true"}
    return address(c, s, **(fields | opts))


def remind(c: TestClient, sid: str, memory: str, npc: str, actor: str = A) -> SessionState:
    assert offer(c, sid, npc, actor=actor, text=REMIND, record=memory).status_code == 303
    pending = state(c, sid)
    assert pending.timeline[-1].visible_to == [actor]
    return pending


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_only_the_original_pair_can_reconnect_without_rewriting_shared_history(client: TestClient, count: int) -> None:
    sid, npc = setup(client, count)
    ref = shared(client, sid, npc)
    keeper = f"/app/sessions/{sid}/keeper"
    assert "故人相见" in client.get(keeper).text
    initial = state(client, sid)
    assert change(client, initial, npc, ref) == 303
    lost = state(client, sid)
    gap = recognition_gaps(lost)[npc, A]
    assert lost.npc_conversations[0] == initial.npc_conversations[0]
    assert initial.canonical_state == lost.canonical_state and not lost.personal_npc_attitudes()
    assert [r.record_id for r in project_common_npc_conversations(lost.npc_conversations, viewer_ids=[A])] == [ref]
    with pytest.raises(ValueError):
        prepare_npc_conversation_share(gap, actor_id=A, target_actor_ids=[B], colocated_actor_ids=[A, B])
    with seat(client, sid, A) as p:
        html = p.get(root(sid, A)).text
        assert "对方没认出你" in html and "引用这句旧话，私下试探" in html and PAST in html
        assert STRANGER not in html and escape(STRANGER) in html
        assert 'name="recognition_change"' not in html
        assert change(p, lost, npc, ref, "recognized") == 403
    pending = remind(client, sid, ref, npc)
    assert 'value="recognize"' in client.get(keeper).text
    assert answer(client, pending, npc, "recognize", dialogue_confirmed="false").status_code == 400
    assert state(client, sid) == pending
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: answer(client, pending, npc, "recognize", text=RECOVERED).status_code, range(2)))
    assert statuses == [303, 409]
    final = state(client, sid)
    assert final.npc_conversations[:2] == lost.npc_conversations and not recognition_gaps(final)
    assert final.canonical_state == initial.canonical_state and final.scenario == initial.scenario
    assert final.npc_conversations[-1].reply_to_record_id == ref
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as host:
        assert state(host, sid) == final
        for i in range(1, count + 1):
            actor = f"investigator-{i}"
            with seat(host, sid, actor) as p:
                page = p.get(root(sid, actor)).text
                assert "data-recognition-reminder" not in page and PAST in page
                assert ("已重新相认" in page) == (actor == A)
                public = p.get(root(sid, actor) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                for term in ("我们见过吗", REMIND, RECOVERED, gap.record_id, final.npc_conversations[-1].record_id):
                    assert term not in public.text
                    assert (term in scoped(host, sid, actor)) == (actor == A)
                    if actor != A:
                        assert term not in page and term not in p.get(root(sid, actor) + "/recap").text


def test_recognition_is_not_pledge_fulfillment_and_may_fail(client: TestClient) -> None:
    sid, npc = setup(client)
    ref = accept(client, sid, npc)
    assert change(client, state(client, sid), npc, ref) == 303
    first = remind(client, sid, ref, npc)
    assert answer(client, first, npc, "fulfilled").status_code == 400
    assert answer(client, first, npc, "statement", text="想不起来。").status_code == 303
    assert recognition_gaps(state(client, sid))
    second = remind(client, sid, ref, npc)
    assert answer(client, second, npc, "recognize", text=RECOVERED).status_code == 303
    awake = state(client, sid)
    assert awake.npc_conversations[0].status == "open" and not awake.personal_npc_attitudes()
    assert not recognition_gaps(awake)
    assert offer(client, sid, npc, text=ACTION, record=ref).status_code == 303
    assert answer(client, state(client, sid), npc, "fulfilled").status_code == 303
    assert state(client, sid).npc_conversations[0].status == "fulfilled"


@pytest.mark.parametrize("kind,blocked", [("forgot_you", True), ("unfamiliar", False)])
def test_only_the_npcs_lapse_suspends_earned_invitations(client: TestClient, kind: str, blocked: bool) -> None:
    sid, npc = setup(client)
    _clock(client, sid)
    settle(client, sid, npc)
    before = state(client, sid)
    memory = before.npc_conversations[0].record_id
    assert change(client, before, npc, memory, kind) == 303
    _advance(client, sid, 5)
    s = state(client, sid)
    assert bool(approach_cues(s)) is not blocked
    if blocked:
        assert invite(client, s) == 400
        assert change(client, s, npc, memory, "recognized") == 303
        s = state(client, sid)
    assert invite(client, s) == 303
    assert not approach_cues(state(client, sid))


def test_two_witnesses_have_independent_memories_and_rollback(client: TestClient) -> None:
    sid, npc = setup(client)
    ref = shared(client, sid, npc)
    s = state(client, sid)
    assert change(client, s, npc, ref) == 303
    assert change(client, s, npc, ref, actor=B) == 409
    assert change(client, state(client, sid), npc, ref, "unfamiliar", actor=B, text="你真的不记得我了？") == 303
    both = state(client, sid)
    assert len(recognition_gaps(both)) == 2
    assert STRANGER not in scoped(client, sid, B) and "真的不记得" not in scoped(client, sid, A)
    assert change(client, both, npc, ref, "recognized") == 303
    assert set(recognition_gaps(state(client, sid))) == {(npc, B)}
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": both.state_version}).status_code == 200
    back = state(client, sid)
    assert recognition_gaps(back) == recognition_gaps(both)
    assert change(client, both, npc, ref, "recognized", actor=B) == 409
    assert change(client, back, npc, ref, "recognized", actor=B) == 303
    assert set(recognition_gaps(state(client, sid))) == {(npc, A)}


def test_prior_declaration_does_not_restore_a_later_lapse(client: TestClient) -> None:
    sid, npc = setup(client, 1)
    ref = accept(client, sid, npc)
    pending = remind(client, sid, ref, npc)
    assert change(client, pending, npc, ref) == 303
    after = state(client, sid)
    assert answer(client, after, npc, "recognize").status_code == 400
    assert state(client, sid) == after


def test_public_memory_anchor_is_frozen_but_its_verification_can_change(client: TestClient) -> None:
    sid, npc = setup(client)
    ref = shared(client, sid, npc)
    assert change(client, state(client, sid), npc, ref) == 303
    lost = state(client, sid)
    forged = lost.model_dump(mode="json")
    forged["npc_conversations"][0]["text"] = "更换旧证词"
    with pytest.raises(ValidationError, match="相认"):
        SessionState.model_validate(forged)
    res = client.post(f"/app/sessions/{sid}/keeper/npc-conversations/{ref}/follow-up", data={
        "operator_id": lost.keeper_id, "expected_state_version": lost.state_version,
        "status": "corroborated", "note": "在原处找到。", "follow_up_confirmed": "true",
    }, follow_redirects=False)
    assert res.status_code == 303 and recognition_gaps(state(client, sid))


def test_not_by_hearsay_remote_missing_or_wrong_person(client: TestClient) -> None:
    sid, npc = setup(client)
    other = state(client, sid).scenario.npcs[1].npc_id
    meet(client, sid, other)
    assert address(client, state(client, sid), npc_id=npc, text=PAST) == 303
    ref = state(client, sid).npc_conversations[-1].record_id
    assert _share(client, ref, actor=A, targets=(B,), session_id=sid).status_code == 200
    assert _decide(client, ref, session_id=sid, operator_id=state(client, sid).keeper_id).status_code == 200
    s = state(client, sid)
    assert PAST in scoped(client, sid, B)
    assert change(client, s, npc, ref, actor=B) == 400
    assert change(client, s, other, ref) == 400
    for bad in ({"recognition_confirmed": ""}, {"recognition_confirmed": "false"}, {"record_confirmed": ""},
                {"publish_to_witnesses": "true"}, {"kind": "promise"}, {"memory_record_id": "no-such-record"},
                {"private_listener_id": ""}, {"recognition_change": "rewritten"}):
        assert change(client, s, npc, ref, **bad) == 400
    assert state(client, sid) == s
    assert change(client, s, npc, ref) == 303
    lost = state(client, sid)
    assert change(client, lost, npc, ref) == 400
    pending = remind(client, sid, ref, npc)
    assert answer(client, pending, other, "recognize").status_code == 400
    assert answer(client, pending, npc, "recognize", clue_seen="true").status_code == 400
    assert state(client, sid) == pending
    assert answer(client, pending, npc, "statement", text="我还是没想起来。").status_code == 303
    move(client, state(client, sid), A, 1)
    assert change(client, state(client, sid), npc, ref, "recognized") == 400


def test_private_state_cannot_be_injected_into_unrelated_shared_quote_or_rewritten(client: TestClient) -> None:
    sid, npc = setup(client)
    assert address(client, state(client, sid), npc_id=npc, text=PAST) == 303
    ref = state(client, sid).npc_conversations[0].record_id
    assert _share(client, ref, actor=A, targets=(B,), session_id=sid).status_code == 200
    assert change(client, state(client, sid), npc, ref) == 303
    assert answer(client, remind(client, sid, ref, npc), npc, "recognize", text=RECOVERED).status_code == 303
    good = state(client, sid)
    for defect in ("lost", "reassigned", "wrong", "event", "answered", "role", "words", "share", "proof"):
        data = good.model_dump(mode="json")
        orig, gap, recovered = data["npc_conversations"]
        if defect == "lost":
            gap.pop("recognition")
        elif defect == "reassigned":
            gap["heard_by_actor_ids"] = [B]
        elif defect == "wrong":
            gap["recognition"]["kind"] = "unfamiliar"
        elif defect == "event":
            data["timeline"][-1]["visible_to"] = [A, B]
        elif defect == "answered":
            recovered["recognition"]["memory_id"] = gap["record_id"]
        elif defect == "role":
            data["authoritative_actions"][-2]["structured_action"].clear()
        elif defect == "words":
            recovered["text"] = "替换回复"
        elif defect == "share":
            orig["shares"][0]["snapshot"]["recognition"] = gap["recognition"]
        else:
            data["audit_log"][-1]["details"].pop("recognition_proof")
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_follow_up_preserves_personal_gap_without_reviving_old_invitation(client: TestClient) -> None:
    sid, npc = setup(client)
    ref = accept(client, sid, npc)
    assert change(client, state(client, sid), npc, ref) == 303
    assert conclude(client, state(client, sid), 2).status_code == 201
    original = state(client, sid)
    child = _create_follow_up(client, sid, _form(client, sid))
    activate(client, child)
    s = state(client, child)
    assert set(recognition_gaps(s)) == {(npc, A)}
    assert not approach_cues(s) and YES not in scoped(client, child, B)
    path = f"/app/sessions/{child}/keeper/npcs/{npc}/recall"
    assert client.post(path, data={"operator_id": s.keeper_id, "expected_state_version": s.state_version,
                                  "source_session_id": sid, "recall_confirmed": "true"},
                       follow_redirects=False).status_code == 303
    meet(client, child, npc)
    pending = remind(client, child, ref, npc)
    assert answer(client, pending, npc, "recognize", text=RECOVERED).status_code == 303
    assert not recognition_gaps(state(client, child)) and state(client, sid) == original
