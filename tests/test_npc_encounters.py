from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_conversation import prepare_npc_conversation_share, project_common_npc_conversations
from coc_runner.main import create_app
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_document_consultation import root, seat
from tests.test_keeper_timed_plot import move
from tests.test_npc_clue_briefing import meet
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_personal_npc_pledges import A, B, C, D, answer, offer, scoped, setup, state

BEFORE = "冬生，还是你替我值夜？"
AFTER = "这位先生是来交班的？<script>bad()</script>"
QUESTION = "我拿出两人合签的值夜表。"
REPLY = "认得了，你以前总把表的日期填错。"


def night_shift(client: TestClient, n: int = 4) -> tuple[str, str, str]:
    sid, first = setup(client, n)
    second = state(client, sid).scenario.npcs[1].npc_id
    meet(client, sid, second)
    return sid, first, second


def observe(client: TestClient, s: SessionState, speaker: str, peer: str, *witnesses: str,
            manner: str = "familiar", **changes: str) -> int:
    data = {
        "operator_id": s.keeper_id, "expected_state_version": str(s.state_version),
        "npc_id": speaker, "peer_npc_id": peer, "encounter_manner": manner, "kind": "statement",
        "text": BEFORE if manner == "familiar" else AFTER,
        "encounter_confirmed": "true", "record_confirmed": "true",
        **{f"witness_{i}": actor for i, actor in enumerate(witnesses, 1)},
    }
    return client.post(f"/app/sessions/{s.session_id}/keeper/npc-conversations",
                       data=data | changes, follow_redirects=False).status_code


def surprise(client: TestClient, n: int = 4) -> tuple[str, str, str, str]:
    sid, first, second = night_shift(client, n)
    assert observe(client, state(client, sid), first, second, A) == 303
    before = state(client, sid)
    assert observe(client, before, first, second, A, manner="stranger") == 303
    return sid, first, second, before.npc_conversations[-1].record_id


def test_what_each_witness_can_piece_together_and_ask_about(client: TestClient) -> None:
    sid, first, second = night_shift(client)
    initial = state(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    assert 'data-encounter-pair' in client.get(keeper).text
    assert observe(client, initial, first, second, A, B) == 303
    past = state(client, sid)
    anchor = past.npc_conversations[0].record_id
    assert observe(client, past, first, second, A, C, manner="stranger") == 303
    now = state(client, sid)
    assert observe(client, now, second, first, D, text="我当然记得她。") == 303
    after = state(client, sid)
    assert after.canonical_state == initial.canonical_state
    assert after.npc_conversations[1].encounter.peer_id == second
    assert "秦阿姨 没认出 裴冬生" in client.get(keeper).text
    assert "裴冬生 认得 秦阿姨" in client.get(keeper).text
    for actor in (A, B, C, D):
        with seat(client, sid, actor) as p:
            html = p.get(root(sid, actor)).text
            assert ('data-encounter-contrast' in html) == (actor == A)
            assert (BEFORE in html) == (actor in {A, B})
            assert AFTER not in html and (escape(AFTER) in html) == (actor in {A, C})
            assert ("我当然记得她。" in html) == (actor == D)
            assert 'data-encounter-pair' not in html
            assert (anchor in html) == (actor in {A, B})
            assert (now.npc_conversations[-1].record_id in html) == (actor in {A, C})
            assert observe(p, after, second, first, actor) == 403
    assert offer(client, sid, first, actor=C, record=anchor, text="猜测原话").status_code == 400
    assert offer(client, sid, first, record=anchor, text=QUESTION).status_code == 303
    pending = state(client, sid)
    assert pending.timeline[-1].visible_to == [A]
    review = client.get(keeper).text
    assert 'value="reunite"' in review and "这次回答只告诉提问者" in review
    assert answer(client, pending, second, "reunite", text=REPLY).status_code == 400
    assert answer(client, pending, first, "reunite", text=REPLY, dialogue_confirmed="false").status_code == 400
    assert state(client, sid) == pending
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: answer(client, pending, first, "reunite", text=REPLY).status_code, range(2)))
    assert statuses == [303, 409]
    final = state(client, sid)
    assert final.npc_conversations[:-1] == after.npc_conversations
    assert final.npc_conversations[-1].reply_to_record_id == anchor
    assert final.npc_conversations[-1].encounter == past.npc_conversations[0].encounter
    assert final.canonical_state == initial.canonical_state and not final.personal_npc_attitudes()
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as app:
        assert state(app, sid) == final
        for actor in (A, B, C, D):
            with seat(app, sid, actor) as p:
                html = p.get(root(sid, actor)).text
                assert 'data-encounter-contrast' not in html
                public = p.get(root(sid, actor) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                for term in (QUESTION, REPLY):
                    assert term not in public.text
                    assert (term in scoped(app, sid, actor)) == (actor == A)
                    if actor != A:
                        assert term not in html and term not in p.get(root(sid, actor) + "/recap").text


def test_speaking_is_not_recognition_and_a_latecomer_cannot_supply_the_missing_scene(client: TestClient) -> None:
    sid, first, second = night_shift(client, 2)
    assert observe(client, state(client, sid), first, second, A, B) == 303
    past = state(client, sid)
    ref = past.npc_conversations[-1].record_id
    assert offer(client, sid, first, record=ref).status_code == 303
    assert observe(client, state(client, sid), first, second, A, manner="stranger") == 303
    gap = state(client, sid)
    assert answer(client, gap, first, "reunite").status_code == 400
    assert answer(client, gap, first, "statement").status_code == 303
    for actor in (B, A):
        assert offer(client, sid, first, actor=actor, record=ref).status_code == 303
        s = state(client, sid)
        if actor == B:
            assert answer(client, s, first, "reunite", actor=B).status_code == 400
        assert answer(client, s, first, "statement", actor=actor, text="我想不起来。").status_code == 303
    assert offer(client, sid, first, record=ref).status_code == 303
    assert answer(client, state(client, sid), first, "reunite", text=REPLY).status_code == 303
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": gap.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.npc_conversations == gap.npc_conversations
    assert answer(client, restored, first, "reunite").status_code == 400


def test_meeting_requires_both_people_and_unique_firsthand_witnesses(client: TestClient) -> None:
    sid, first = setup(client, 2)
    s = state(client, sid)
    second = s.scenario.npcs[1].npc_id
    assert observe(client, s, first, second, A) == 400
    assert state(client, sid) == s
    meet(client, sid, second)
    ready = state(client, sid)
    assert observe(client, ready, first, first, A) == 400
    assert observe(client, ready, first, second) == 400
    assert observe(client, ready, first, second, A, A) == 400
    for extra in ({"witness_2": "keeper"}, {"encounter_confirmed": "false"}, {"record_confirmed": "false"},
                  {"encounter_manner": "decided_by_model"}, {"publish_to_witnesses": "true"},
                  {"private_listener_id": A}, {"kind": "promise"}, {"peer_npc_id": "absent"}):
        assert observe(client, ready, first, second, A, **extra) == 400
    assert state(client, sid) == ready
    move(client, ready, B, 1)
    apart = state(client, sid)
    assert observe(client, apart, first, second, A, B) == 400
    assert observe(client, apart, first, second, A) == 303
    assert observe(client, apart, first, second, A) == 409
    known = state(client, sid)
    record = known.npc_conversations[-1]
    with pytest.raises(ValueError):
        prepare_npc_conversation_share(record, actor_id=A, target_actor_ids=[B], colocated_actor_ids=[A, B])
    assert not project_common_npc_conversations([record], viewer_ids=[A])
    assert BEFORE not in scoped(client, sid, B)
    assert not known.personal_npc_attitudes()


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_a_private_reunion_never_updates_another_witness_by_magic(client: TestClient, n: int) -> None:
    sid, first, second = night_shift(client, n)
    cast = (A, B, C, D)[:n]
    assert observe(client, state(client, sid), first, second, *cast) == 303
    past = state(client, sid)
    ref = past.npc_conversations[-1].record_id
    assert observe(client, past, first, second, *cast, manner="stranger") == 303
    assert offer(client, sid, first, record=ref, text=QUESTION).status_code == 303
    assert answer(client, state(client, sid), first, "reunite", text=REPLY).status_code == 303
    for actor in cast:
        with seat(client, sid, actor) as player:
            html = player.get(root(sid, actor)).text
            assert ('data-encounter-contrast' in html) == (actor != A)
            assert (REPLY in html) == (actor == A)
            assert escape(AFTER) in html and BEFORE in html
            export = player.get(root(sid, actor) + "/recap/export?scope=public&format=json")
            assert export.status_code == 200 and REPLY not in export.text and QUESTION not in export.text
    if n > 1:
        assert offer(client, sid, first, actor=B, record=ref).status_code == 303
        assert "提问的人没见过" in client.get(f"/app/sessions/{sid}/keeper").text
        assert REPLY not in scoped(client, sid, B)
        assert answer(client, state(client, sid), first, "statement", actor=B).status_code == 303
    assert observe(client, state(client, sid), first, second, *cast, text="他总是晚五分钟。") == 303
    with seat(client, sid, cast[-1]) as player:
        assert "data-encounter-contrast" not in player.get(root(sid, cast[-1])).text


def test_only_a_real_encounter_and_its_receipt_survive_reload(client: TestClient) -> None:
    sid, first, second, ref = surprise(client)
    assert offer(client, sid, first, record=ref, text=QUESTION).status_code == 303
    assert answer(client, state(client, sid), first, "reunite", text=REPLY).status_code == 303
    good = state(client, sid)
    for defect in ("peer", "name", "order", "heard", "both", "reply", "claim", "record", "source", "event", "quote"):
        data = good.model_dump(mode="json")
        before, gap, reply = data["npc_conversations"]
        if defect == "peer":
            gap["encounter"]["peer_id"] = first
        elif defect == "name":
            gap["encounter"]["peer_name"] = "完全不同的人"
        elif defect == "order":
            data["npc_conversations"][:2] = [gap, before]
        elif defect == "heard":
            gap["heard_by_actor_ids"].append(B)
        elif defect == "both":
            gap["heard_by_actor_ids"].append(B)
            event = next(e for e in data["timeline"] if e["event_id"] == gap["source_event_id"])
            event["visible_to"].append(B)
        elif defect == "reply":
            reply["reply_to_record_id"] = gap["record_id"]
        elif defect == "claim":
            gap["encounter"]["manner"] = "familiar"
        elif defect == "record":
            gap.pop("encounter")
        elif defect == "source":
            data["authoritative_actions"][-2]["visible_to"].append(B)
        elif defect == "event":
            data["timeline"][-1]["structured_payload"].pop("npc_encounter")
        else:
            data["authoritative_actions"][-2]["structured_action"]["npc_conversation_reference"]["text"] = "假话"
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_follow_up_requires_both_original_npcs_before_intervention(client: TestClient) -> None:
    sid, first, second, ref = surprise(client, 2)
    assert conclude(client, state(client, sid), 2).status_code == 201
    parent = state(client, sid)
    child = _create_follow_up(client, sid, _form(client, sid))
    damaged = state(client, child).model_dump(mode="json")
    damaged["npc_conversations"][-1]["heard_by_actor_ids"].append(B)
    with pytest.raises(ValidationError, match="上一场移交的碰面经过与目击者不符。"):
        SessionState.model_validate(damaged)
    activate(client, child)
    for npc in (first, second):
        s = state(client, child)
        path = f"/app/sessions/{child}/keeper/npcs/{npc}/recall"
        assert client.post(path, data={"operator_id": s.keeper_id, "expected_state_version": s.state_version,
                                      "source_session_id": sid, "recall_confirmed": "true"},
                           follow_redirects=False).status_code == 303
        meet(client, child, npc)
        if npc == first:
            assert offer(client, child, first, record=ref).status_code == 303
            pending = state(client, child)
            assert answer(client, pending, first, "reunite").status_code == 400
            assert answer(client, pending, first, "statement", text="我得见他一面。").status_code == 303
    assert offer(client, child, first, record=ref).status_code == 303
    assert answer(client, state(client, child), first, "reunite", text=REPLY).status_code == 303
    assert REPLY in scoped(client, child, A) and REPLY not in scoped(client, child, B)
    assert state(client, sid) == parent
