from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_conversation import npc_conversation_reference_payload
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import _follow_up, _resolve
from tests.test_keeper_supervised_npc_conversation_actions import _question, _session
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _known, _share
from tests.test_keeper_supervised_npc_conversations import (
    KEEPER_ID, SOURCE_ID, STATEMENT, _follow, _move, _record, _snapshot,
)
from tests.test_keeper_supervised_npc_dialogue import ANSWER, _prepare, _reply
from tests.test_keeper_supervised_npc_registration import _register
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario


def _visible(client: TestClient, actor: str, session_id: str = SOURCE_ID) -> list[dict]:
    return _known(client, actor, session_id).get("visible_npc_conversations", [])


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_reply_thread_is_saved_without_rewriting_quote_status_or_world(client: TestClient, count: int) -> None:
    npc, original, action = _prepare(client, count)
    before = _snapshot(client)
    assert _reply(client, npc, action).status_code == 200
    after = _snapshot(client)
    reply = after["npc_conversations"][-1]
    assert reply["reply_to_record_id"] == original
    assert after["npc_conversations"][:-1] == before["npc_conversations"]
    assert after["state_version"] == before["state_version"] + 1
    for key in ("scenario", "canonical_state", "character_states", "progress_state", "behavior_memory"):
        assert after[key] == before[key]
    actor = "investigator-1" if count == 1 else "investigator-2"
    visible = _visible(client, actor)
    assert visible[-1]["reply_to_record_id"] == original
    assert visible[0]["status"] == "open" and visible[-1]["status"] == "open"
    for route in ("keeper", f"investigator/{actor}", f"investigator/{actor}/recap"):
        page = client.get(f"/app/sessions/{SOURCE_ID}/{route}")
        assert "回应的旧证言" in page.text and "后续回答" in page.text
        assert f'href="#npc-conversation-{original}"' in page.text
        assert f'id="npc-conversation-{reply["record_id"]}"' in page.text
    if count > 1:
        outsider = json.dumps(_known(client), ensure_ascii=False)
        assert original not in outsider and ANSWER not in outsider
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(
        SOURCE_ID, role=AiTableRole.PLAYER, actor_id=actor,
    ).to_stable_json()
    assert "接续已知证言" in context and STATEMENT in context


def test_reply_only_share_never_exposes_parent_until_separately_approved(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    reply = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, reply).status_code == 200
    assert _decide(client, reply).status_code == 200
    frozen = _snapshot(client)["npc_conversations"][-1]["shares"][0]["snapshot"]
    assert "reply_to_record_id" not in frozen
    visible = _visible(client, "investigator-1")
    assert len(visible) == 1 and visible[0]["text"] == ANSWER
    assert "reply_to_record_id" not in visible[0]
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert original not in page.text and STATEMENT not in page.text
    assert "回应的旧证言" not in page.text
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(
        SOURCE_ID, role=AiTableRole.PLAYER, actor_id="investigator-1",
    ).to_stable_json()
    assert original not in context and STATEMENT not in context
    assert _share(client, original).status_code == 200
    assert _decide(client, original).status_code == 200
    assert _visible(client, "investigator-1")[-1]["reply_to_record_id"] == original
    assert _follow(client, original, note="仅原听众知道的额外证据。", status="disputed").status_code == 200
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert "回应的旧证言" in page.text and STATEMENT in page.text
    assert "仅原听众知道的额外证据" not in page.text
    assert _visible(client, "investigator-1")[0]["status"] == "open"


def test_rejected_reply_share_cannot_leak_connection(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    reply = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, reply).status_code == 200
    assert _decide(client, reply, decision="reject").status_code == 200
    assert not _visible(client, "investigator-1")
    assert original not in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text


def test_parent_witness_does_not_learn_that_a_private_follow_up_exists(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    assert _question(client, original, private_action="true", action_text="我避开其他人核对箱子的内容。").status_code == 200
    private = inspect_player_turn(_session(client)).source_actions[0].action_id
    assert _reply(client, npc, private, text="箱子里是我私下寄存的信件。").status_code == 200
    reply = _snapshot(client)["npc_conversations"][-1]
    assert reply["reply_to_record_id"] == original and reply["heard_by_actor_ids"] == ["investigator-2"]
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-3")
    assert STATEMENT in page.text and ANSWER in page.text
    assert reply["record_id"] not in page.text and "私下寄存" not in page.text
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2")
    assert "私下寄存" in page.text and "回应的旧证言" in page.text


def test_three_turn_thread_survives_restart_and_follow_up_case(client: TestClient) -> None:
    npc, original, action = _prepare(client, 3)
    assert _reply(client, npc, action).status_code == 200
    middle = _snapshot(client)["npc_conversations"][-1]["record_id"]
    assert _question(client, middle, action_text="那份副本是谁签收的？").status_code == 200
    source_id = inspect_player_turn(_session(client)).source_actions[0].action_id
    assert _reply(client, npc, source_id, text="张嫂签收了副本，但请先核对签字。").status_code == 200
    records = _snapshot(client)["npc_conversations"]
    assert records[1]["reply_to_record_id"] == original
    assert records[2]["reply_to_record_id"] == middle
    child = _activate(client, _follow_up(client, _resolve(client, SOURCE_ID), scenario=_returning_scenario(suffix="threads")))
    assert child["npc_conversations"] == records
    with TestClient(create_app(client.app.state.settings)) as restarted:
        restarted.cookies.update(client.cookies)
        assert _snapshot(restarted, child["session_id"])["npc_conversations"] == records
        assert _visible(restarted, "investigator-2", child["session_id"])[-1]["reply_to_record_id"] == middle
        assert not _visible(restarted, "investigator-1", child["session_id"])
        page = restarted.get(f"/app/sessions/{child['session_id']}/investigator/investigator-2")
        assert "回应的旧证言" in page.text and "张嫂签收" in page.text


def test_different_npc_answer_does_not_claim_the_original_speaker_changed_their_story(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    assert _register(client, SOURCE_ID, expected_state_version=_snapshot(client)["state_version"],
        name="港务职员", operator_id=KEEPER_ID, introduce_now=True, introduction_confirmed=True).status_code == 200
    other = next(item["npc_id"] for item in _snapshot(client)["scenario"]["npcs"] if item["name"] == "港务职员")
    assert other != npc
    assert _reply(client, other, action).status_code == 200
    assert "reply_to_record_id" not in _snapshot(client)["npc_conversations"][-1]
    assert "回应的旧证言" not in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2").text
    assert _snapshot(client)["npc_conversations"][0]["record_id"] == original


@pytest.mark.parametrize("forgery", ["missing", "self", "future", "different_npc"])
def test_invalid_imported_thread_is_rejected(client: TestClient, forgery: str) -> None:
    npc, original, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    snapshot = _snapshot(client)
    records = snapshot["npc_conversations"]
    if forgery == "missing":
        records[-1]["reply_to_record_id"] = "not-a-record"
    elif forgery == "self":
        records[-1]["reply_to_record_id"] = records[-1]["record_id"]
    elif forgery == "future":
        records[0]["reply_to_record_id"] = records[-1]["record_id"]
    else:
        records[-1]["npc_id"] = "npc.another"
    with pytest.raises(ValidationError):
        SessionState.model_validate(snapshot)


def test_legacy_standalone_records_load_and_html_text_is_escaped(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    legacy = SessionState.model_validate(_snapshot(client))
    assert "reply_to_record_id" not in legacy.npc_conversations[0].model_dump(mode="json")
    assert _reply(client, npc, action, text='<img src=x onerror="leak">').status_code == 200
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2")
    assert "&lt;img src=x" in page.text and '<img src=x' not in page.text
    assert f'href="#npc-conversation-{original}"' in page.text


def test_stale_duplicate_and_unconfirmed_reply_do_not_create_thread(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    before = _snapshot(client)
    assert _reply(client, npc, action, dialogue_confirmed="false").status_code == 400
    assert _reply(client, npc, action, expected_state_version="1").status_code == 409
    assert _snapshot(client) == before
    assert _reply(client, npc, action).status_code == 200
    after = _snapshot(client)
    assert _reply(client, npc, action).status_code == 400
    assert _snapshot(client) == after
    assert sum(item.get("reply_to_record_id") == original for item in after["npc_conversations"]) == 1


def test_share_snapshot_cannot_smuggle_parent_link(client: TestClient) -> None:
    npc, original, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    reply = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, reply).status_code == 200
    snapshot = _snapshot(client)
    snapshot["npc_conversations"][-1]["shares"][0]["snapshot"]["reply_to_record_id"] = original
    with pytest.raises(ValidationError, match="转述副本不能夹带"):
        SessionState.model_validate(snapshot)


def test_imported_action_reference_cannot_forward_unscoped_parent_id(client: TestClient) -> None:
    npc, _, action = _prepare(client)
    assert _reply(client, npc, action).status_code == 200
    visible = _visible(client, "investigator-2")[-1]
    assert "reply_to_record_id" in visible
    payload = npc_conversation_reference_payload({"npc_conversation_reference": visible})
    assert "reply_to_record_id" not in payload["npc_conversation_reference"]


@pytest.mark.parametrize("operation", ["record", "reply", "follow", "share", "approve", "reject"])
def test_conversation_submit_returns_to_read_only_page_for_refresh(client: TestClient, operation: str) -> None:
    npc, original, action = _prepare(client)
    if operation in {"share", "approve", "reject"}:
        _move(client, "investigator-1", "scene.fog_harbor_dock")
    if operation in {"approve", "reject"}:
        assert _share(client, original).status_code == 200
    before = _snapshot(client)
    client.follow_redirects = False
    if operation == "record":
        response = _record(client, npc)
    elif operation == "reply":
        response = _reply(client, npc, action)
    elif operation == "follow":
        response = _follow(client, original)
    elif operation == "share":
        response = _share(client, original)
    else:
        response = _decide(client, original, decision=operation)
    assert response.status_code == 303
    location = response.headers["location"]
    target = "investigator/investigator-2" if operation == "share" else "keeper"
    assert location.startswith(f"/app/sessions/{SOURCE_ID}/{target}?demo_result=")
    assert STATEMENT not in location and ANSWER not in location
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 1
    for _ in range(2):
        assert client.get(location).status_code == 200
        assert _snapshot(client) == after
    if operation == "share":
        assert not _visible(client, "investigator-1")
