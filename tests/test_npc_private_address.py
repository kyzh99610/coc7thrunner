from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionState
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start
from tests.test_investigator_travel_request import choose, view
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _share
from tests.test_npc_clue_briefing import ALAN, SHEN, meet, reply


LINE = "你先别走，我想单独问问那张字条。"
RESPONSE = "我压低声音，问她还记得那天的纸袋吗？"
FIRST, SECOND = "investigator-1", "investigator-2"


def address(client: TestClient, current: SessionState, **options: str) -> int:
    fields = {"operator_id": current.keeper_id, "expected_state_version": str(current.state_version),
              "npc_id": ALAN, "kind": "statement", "text": LINE, "private_listener_id": FIRST,
              "record_confirmed": "true"}
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-conversations",
                       data=fields | options, follow_redirects=False).status_code


def respond(client: TestClient, current: SessionState, key: str, actor: str = FIRST) -> int:
    return choose(client, current, actor=actor, action_text=RESPONSE, travel_destination_scene_id="",
                  npc_conversation_record_id=key).status_code


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_only_the_named_listener_gets_a_private_invitation(client: TestClient, count: int) -> None:
    sid, keeper, actors = _create_session(client, *(f"受邀者{i}" for i in range(count)))
    _start(client, sid, keeper)
    meet(client, sid)
    assert 'name="private_listener_id"' in client.get(f"/app/sessions/{sid}/keeper").text
    current = state(client, sid)
    for invalid in ({"npc_id": SHEN}, {"publish_to_witnesses": "true"}, {"private_listener_id": "not-here"},
                    {"record_confirmed": "false"}):
        assert address(client, current, **invalid) == 400
    assert state(client, sid) == current
    assert address(client, current) == 303
    with TestClient(create_app(client.app.state.settings)) as reopened:
        after = state(reopened, sid)
        record, = after.npc_conversations
        assert record.private_address and record.heard_by_actor_ids == [FIRST]
        assert not inspect_player_turn(after).source_actions and not after.npc_investigations
        assert '"addressed_to_you":true' in view(reopened, sid, FIRST)
        page = f"/app/sessions/{sid}/investigator/"
        assert "单独找你谈" in reopened.get(page + FIRST).text
        for bystander in actors[1:]:
            assert LINE not in reopened.get(page + bystander).text
            assert LINE not in view(reopened, sid, bystander)
            assert respond(reopened, after, record.record_id, bystander) == 400
        assert respond(reopened, after, record.record_id) == 303
        pending = state(reopened, sid)
        assert reply(reopened, pending, clue_seen="false") == 303
        assert "单独找你谈" not in reopened.get(page + FIRST).text
        assert state(reopened, sid).npc_conversations[-1].reply_to_record_id == record.record_id


def test_relaying_the_quote_never_relays_the_invitation_or_future_answers(client: TestClient) -> None:
    sid, keeper, _ = _create_session(client, "闻秋", "陆安")
    _start(client, sid, keeper)
    meet(client, sid)
    initial = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: address(client, initial), range(2))) == [303, 409]
    saved = state(client, sid)
    record, = saved.npc_conversations
    for part in ("timeline", "npc_conversations"):
        bad = saved.model_dump(mode="json")
        bad[part][-1]["visible_to" if part == "timeline" else "heard_by_actor_ids"] = [SECOND]
        with pytest.raises(ValidationError, match="单独交谈"):
            SessionState.model_validate(bad)
    assert _share(client, record.record_id, actor=FIRST, targets=(SECOND,), session_id=sid).status_code == 200
    assert _decide(client, record.record_id, session_id=sid, operator_id=keeper).status_code == 200
    assert LINE in view(client, sid, SECOND) and "addressed_to_you" not in view(client, sid, SECOND)
    assert respond(client, state(client, sid), record.record_id) == 303
    pending = state(client, sid)
    action, = inspect_player_turn(pending).source_actions
    assert action.visible_to == [FIRST] and RESPONSE not in view(client, sid, SECOND)
    assert reply(client, pending, clue_seen="false", text="我记得是蓝色的。") == 303
    assert "我记得是蓝色的" not in view(client, sid, SECOND)
