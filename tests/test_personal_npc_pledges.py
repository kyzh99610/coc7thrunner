from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.npc_conversation import prepare_npc_conversation_share, project_common_npc_conversations
from coc_runner.domain.npc_dialogue import npc_dialogue_witnesses
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.main import create_app
from tests.test_authored_afterwords import desk
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_npc_clue_briefing import meet
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_simultaneous_endings import SEATS, gates, state, submit_choice
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


A, B, C, D = SEATS
WORDS = "收工后我会把蓝笔还给您。<script>危险</script>"
YES = "我把台灯留到你回来。"
ACTION = "把借来的笔放回窗台。"
THANKS = "你果然没有忘记。"
TRUST = "肯让你单独进档案室"


def setup(client: TestClient, n: int = 2) -> tuple[str, str]:
    sid = gates(client, n)
    npc = state(client, sid).scenario.npcs[0].npc_id
    meet(client, sid, npc)
    return sid, npc


def offer(client: TestClient, sid: str, npc: str, *, actor: str = A, text: str = WORDS,
          record: str = "", **extras: str) -> Response:
    choice = {"npc_conversation_record_id": record} if record else {"pledge_to_npc_id": npc}
    with _network_client(client.app) as player:
        _join(player, actor, sid)
        return player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": str(state(client, sid).state_version), "action_text": text, **choice, **extras,
        }, headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"}, follow_redirects=False)


def answer(client: TestClient, current: SessionState, npc: str, decision: str, *,
           actor: str = A, text: str = YES, **extras: str) -> Response:
    act = next(a for a in inspect_player_turn(current).source_actions if a.actor_id == actor)
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-dialogue-resolution", data={
        "expected_state_version": str(current.state_version), "operator_id": current.keeper_id, "npc_id": npc,
        "kind": decision, "text": text, "source_player_action_id": act.action_id, "dialogue_confirmed": "true", **extras,
    }, follow_redirects=False)


def accept(client: TestClient, sid: str, npc: str, actor: str = A, text: str = WORDS) -> str:
    assert offer(client, sid, npc, actor=actor, text=text).status_code == 201
    pending = state(client, sid)
    assert answer(client, pending, npc, "accept", actor=actor).status_code == 303
    saved = state(client, sid)
    assert saved.state_version == pending.state_version + 1
    row = saved.npc_conversations[-1]
    assert row.pledged_words == text and row.text == YES and row.heard_by_actor_ids == [actor]
    return row.record_id


def scoped(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


@pytest.mark.parametrize("n,outcome,label", [
    (1, "fulfilled", "已兑现"), (2, "broken", "失约"), (3, "closed", "已解除"), (4, "fulfilled", "已兑现"),
])
def test_offer_is_private_and_needs_two_human_decisions(client: TestClient, n: int, outcome: str, label: str) -> None:
    sid, npc = setup(client, n)
    base = f"/app/sessions/{sid}"
    first = state(client, sid)
    with _network_client(client.app) as player:
        _join(player, A, sid)
        assert 'name="pledge_to_npc_id"' in player.get(f"{base}/investigator/{A}").text
    assert offer(client, sid, npc).status_code == 201
    pending = state(client, sid)
    assert not pending.npc_conversations and pending.progress_state == first.progress_state
    assert pending.timeline[-1].visible_to == [A]
    assert WORDS not in client.get(base + "/keeper").text
    assert 'value="accept"' in client.get(base + "/keeper").text
    assert answer(client, pending, npc, "fulfilled").status_code == 400
    assert answer(client, pending, npc, "accept", dialogue_confirmed="false").status_code == 400
    assert state(client, sid) == pending
    assert answer(client, pending, npc, "accept").status_code == 303
    assert answer(client, pending, npc, "accept").status_code == 409
    row = state(client, sid).npc_conversations[0]
    assert row.status == "open" and not row.follow_ups
    assert escape(WORDS) in desk(client, sid)
    assert "引用私约" in client.get(base + "/investigator/" + A).text
    with pytest.raises(ValueError):
        prepare_npc_conversation_share(row, actor_id=A, target_actor_ids=[B], colocated_actor_ids=[A, B])
    assert not project_common_npc_conversations([row], viewer_ids=[A])
    assert offer(client, sid, npc, record=row.record_id, text=ACTION).status_code == 201
    pending = state(client, sid)
    assert pending.npc_conversations == [row]
    assert "确认已兑现" in client.get(base + "/keeper").text
    assert answer(client, pending, npc, outcome, text=THANKS).status_code == 303
    result = state(client, sid)
    assert result.state_version == pending.state_version + 1
    assert result.canonical_state == first.canonical_state and not result.personal_npc_attitudes()
    original, reply = result.npc_conversations
    assert original.status == reply.pledge_outcome == outcome
    assert reply.reply_to_record_id == original.record_id and original.follow_ups[0].note == reply.text == THANKS
    assert not inspect_player_turn(result).source_actions
    assert label in desk(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == result
        for actor in SEATS[:n]:
            view = scoped(reopened, sid, actor)
            for sensitive in (WORDS, YES, ACTION, THANKS, row.record_id):
                assert (sensitive in view) == (actor == A)
        with _network_client(reopened.app) as player:
            _join(player, A, sid)
            url = base + "/investigator/" + A
            page = player.get(url)
            assert page.status_code == 200 and "引用私约" not in page.text and label in page.text
            public = player.get(url + "/recap/export?format=json&scope=public")
            assert public.status_code == 200
            assert all(word not in public.text for word in (WORDS, YES, ACTION, THANKS))
            personal = player.get(url + "/recap/export?format=json")
            assert personal.status_code == 200 and label in personal.text and WORDS in personal.text


def test_keeper_cannot_manufacture_pledge_or_substitute_another_speaker(client: TestClient) -> None:
    sid, npc = setup(client)
    other = state(client, sid).scenario.npcs[1].npc_id
    meet(client, sid, other)
    initial = state(client, sid)
    direct = client.post(f"/app/sessions/{sid}/investigator/{A}/action", data={
        "action_text": WORDS, "pledge_to_npc_id": npc, "expected_state_version": initial.state_version,
    })
    assert direct.status_code == 403
    assert offer(client, sid, "hidden-id").status_code == 400
    assert offer(client, sid, npc, clue_id="tamper").status_code == 400
    assert state(client, sid) == initial
    submit_choice(client, sid, A, "我只是来问一下。")
    pending = state(client, sid)
    assert answer(client, pending, npc, "accept").status_code == 400
    assert answer(client, pending, npc, "statement").status_code == 303
    assert offer(client, sid, npc).status_code == 201
    pending = state(client, sid)
    assert answer(client, pending, other, "accept").status_code == 400
    assert answer(client, pending, npc, "statement", text="不用了，谢谢。").status_code == 303
    assert not any(row.pledged_words for row in state(client, sid).npc_conversations)


def test_individual_outcomes_change_only_explicitly_reviewed_attitudes(client: TestClient) -> None:
    sid, npc = setup(client)
    first = accept(client, sid, npc)
    second = accept(client, sid, npc, B, "天黑前我一定回来。")
    before = state(client, sid)
    assert offer(client, sid, npc, actor=B, record=first, text=ACTION).status_code == 400
    assert client.post(f"/app/sessions/{sid}/keeper/npc-conversations/{first}/follow-up", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "status": "fulfilled", "note": "未经本人声明", "follow_up_confirmed": "true",
    }).status_code == 400
    assert state(client, sid) == before
    assert offer(client, sid, npc, record=first, text=ACTION).status_code == 201
    pending = state(client, sid)
    assert answer(client, pending, npc, "fulfilled", pledge_stance=TRUST).status_code == 400
    change = {"pledge_stance": TRUST, "pledge_stance_confirmed": "true"}
    assert answer(client, pending, npc, "statement", **change).status_code == 400
    assert state(client, sid) == pending
    assert answer(client, pending, npc, "fulfilled", text=THANKS, **change).status_code == 303
    assert offer(client, sid, npc, record=second, text="我误了末班车。", actor=B).status_code == 201
    assert answer(client, state(client, sid), npc, "broken", actor=B, text="说好的事没做到。").status_code == 303
    result = state(client, sid)
    assert [r.status for r in result.npc_conversations[:2]] == ["fulfilled", "broken"]
    assert result.personal_npc_attitudes() == {npc: {A: TRUST}}
    assert result.canonical_state == before.canonical_state
    assert TRUST in scoped(client, sid, A) and TRUST not in scoped(client, sid, B)
    submit_choice(client, sid, A, "我可以看一眼档案吗？")
    html = client.get(f"/app/sessions/{sid}/keeper").text.split("交往提醒 · 不会写入回答", 1)[1].split("</aside>", 1)[0]
    assert TRUST in html and THANKS in html and "误了末班车" not in html


def test_racing_and_rollback_leave_only_one_live_response(client: TestClient) -> None:
    sid, npc = setup(client)
    row = accept(client, sid, npc)
    assert offer(client, sid, npc, record=row, text=ACTION).status_code == 201
    pending = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda k: answer(client, pending, npc, k).status_code, ["broken", "fulfilled"]))
    assert sorted(results) == [303, 409]
    assert len(state(client, sid).npc_conversations[0].follow_ups) == 1
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": pending.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.npc_conversations == pending.npc_conversations
    assert answer(client, restored, npc, "closed").status_code == 303
    assert offer(client, sid, npc, record=row, text=ACTION).status_code == 201
    again = state(client, sid)
    assert answer(client, again, npc, "fulfilled").status_code == 400
    assert state(client, sid) == again


def test_defeated_npc_cannot_respond_to_a_pledge(client: TestClient) -> None:
    sid, npc = setup(client)
    row = accept(client, sid, npc)
    assert offer(client, sid, npc, record=row, text=ACTION).status_code == 201
    pending = state(client, sid)
    source, = inspect_player_turn(pending).source_actions
    assert npc_dialogue_witnesses(pending, source, npc) == [A]
    pending.canonical_state.npc_runtime[npc].combat_status = NpcCombatStatus.DEFEATED
    with pytest.raises(ValueError, match="履约"):
        npc_dialogue_witnesses(pending, source, npc)


def test_tamper_fails_closed(client: TestClient) -> None:
    sid, npc = setup(client)
    row = accept(client, sid, npc)
    assert offer(client, sid, npc, record=row, text=ACTION).status_code == 201
    assert answer(client, state(client, sid), npc, "broken").status_code == 303
    current = state(client, sid)
    for mode in ("audience", "words", "proof", "citation", "receipt", "omit", "settlement"):
        game = current.model_copy(deep=True)
        original, settled = game.npc_conversations
        if mode == "audience":
            original.heard_by_actor_ids = settled.heard_by_actor_ids = [B]
        if mode == "words":
            original.pledged_words = "改了"
        if mode == "proof":
            game.authoritative_actions[-4].structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
        if mode == "citation":
            game.authoritative_actions[-2].structured_action["npc_conversation_reference"]["record_id"] = "other"
        if mode == "receipt":
            game.timeline[-1].structured_payload["pledge_decision"] = "fulfilled"
        if mode == "omit":
            game.npc_conversations.clear()
        if mode == "settlement":
            settled.pledge_outcome = "fulfilled"
        with pytest.raises(ValidationError):
            SessionState.model_validate_json(game.model_dump_json())


def test_next_case_only_original_owner_can_continue_after_meeting_the_same_npc(client: TestClient) -> None:
    sid, npc = setup(client, 3)
    row = accept(client, sid, npc)
    retired_words = "我会来拿回饭盒。"
    accept(client, sid, npc, C, retired_words)
    assert conclude(client, state(client, sid), 2).status_code == 201
    original = state(client, sid)
    child = _create_follow_up(client, sid, _form(client, sid) | {
        "roster_investigator-3": "retire", "retirement_reason_investigator-3": "下一案不同行。",
        "replacement_1_name": "新记录员", "replacement_1_luck": "31", "roster_change_confirmed": "true",
    })
    activate(client, child)
    current = state(client, child)
    new, = current.continuity.new_actor_ids
    bad = current.model_dump(mode="json")
    bad["npc_conversations"][0]["heard_by_actor_ids"] = [new]
    with pytest.raises(ValidationError, match="不能把私约"):
        SessionState.model_validate(bad)
    assert all(t not in scoped(client, child, new) for t in [WORDS, retired_words])
    assert WORDS in scoped(client, child, A) and WORDS not in scoped(client, child, B)
    path = f"/app/sessions/{child}/keeper/npcs/{npc}/recall"
    result = client.post(path, data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "source_session_id": sid, "recall_confirmed": "true",
    }, follow_redirects=False)
    assert result.status_code == 303
    meet(client, child, npc)
    assert offer(client, child, npc, record=row, text=ACTION).status_code == 201
    assert answer(client, state(client, child), npc, "fulfilled", text=THANKS).status_code == 303
    assert state(client, child).npc_conversations[0].status == "fulfilled"
    assert state(client, sid) == original
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restored:
        assert THANKS in scoped(restored, child, A)
        assert THANKS not in scoped(restored, child, new)
