from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_schedule import state
from tests.test_keeper_npc_investigation import SECRET, _fix_roll, _post
from tests.test_keeper_supervised_npc_conversation_actions import _question
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _share
from tests.test_npc_investigation_rendezvous import meet, split_team
from tests.test_npc_investigation_timing import mail_case, send
from tests.helpers import opened_session


WORDS = "我只查到了收件人，底单上没有日期。"
QUESTION = "我请老陈回想，签名旁边有没有盖戳？"
ANSWER = "有，戳印只剩半圈，像是北岸的。"


def player(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def test_companion_statement_to_private_follow_up_and_reviewed_relay(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch)
    before = split_team(client)
    sid = before.session_id
    form = client.get(f"/app/sessions/{sid}/keeper").text
    assert f"{before.scenario.scenes[0].title}（同一个地方）" in form
    assert f"{before.scenario.scenes[1].title}（同一个地方）" not in form
    assert meet(client, before, record_statement="true", narration=WORDS).status_code == 303
    delivered = state(client, sid)
    original, = delivered.npc_conversations
    rid = original.record_id
    assert original.report_delivery == "rendezvous" and original.heard_by_actor_ids == ["investigator-1"]
    assert original.source_scene_id == before.scenario.scenes[1].scene_id
    assert original.source_event_id == delivered.npc_investigations[0].report_event_id
    assert original.status.value == "open" and original.text == WORDS
    assert delivered.scenario.clues == before.scenario.clues
    assert f'href="#npc-conversation-{rid}"' in client.get(f"/app/sessions/{sid}/keeper").text
    assert _question(client, rid, actor_id="investigator-2", session_id=sid, action_text=QUESTION).status_code == 400
    assert state(client, sid) == delivered
    assert _question(client, rid, actor_id="investigator-1", session_id=sid, action_text=QUESTION).status_code == 200
    asked = state(client, sid)
    action, = inspect_player_turn(asked).source_actions
    assert action.structured_action["npc_conversation_reference"]["text"] == WORDS
    assert client.post(f"/app/sessions/{sid}/keeper/npc-dialogue-resolution", data={
        "operator_id": asked.keeper_id, "expected_state_version": asked.state_version,
        "source_player_action_id": action.action_id, "npc_id": original.npc_id, "kind": "statement",
        "text": ANSWER, "dialogue_confirmed": "true",
    }, follow_redirects=False).status_code == 303
    answered = state(client, sid)
    assert not inspect_player_turn(answered).source_actions
    assert answered.npc_conversations[1].reply_to_record_id == rid
    assert answered.npc_conversations[0] == original
    own = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert "同伴赶来碰面" in own and WORDS in own and ANSWER in own
    for n in (2, 3, 4):
        actor = f"investigator-{n}"
        for surface in (player(client, sid, actor), client.get(f"/app/sessions/{sid}/investigator/{actor}").text,
                        client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
            assert all(s not in surface for s in (WORDS, rid, QUESTION, ANSWER, SECRET))
    assert _share(client, rid, actor="investigator-1", targets=("investigator-2",), session_id=sid).status_code == 200
    assert WORDS not in player(client, sid, "investigator-2")
    assert _decide(client, rid, session_id=sid, operator_id=before.keeper_id).status_code == 200
    second = player(client, sid, "investigator-2")
    assert WORDS in second and "relayed_by" in second and "rendezvous" in second
    assert all(s not in second for s in (SECRET, QUESTION, ANSWER))
    assert WORDS not in player(client, sid, "investigator-3")


def test_phone_statement_is_optional_and_survives_copy_and_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch)
    sid = mail_case(client)
    ready = send(client, sid, waited=40)
    fields = {"delivery": "remote", "recipient__investigator-1": "true", "record_statement": "true"}
    too_long = _post(client, ready, "report", narration="字" * 601, **fields)
    assert too_long.status_code == 400 and "600" in too_long.text
    assert state(client, sid) == ready
    assert _post(client, ready, "report", narration=WORDS + "<b>底单</b>", **fields).status_code == 303
    saved = state(client, sid)
    receipt, = saved.npc_conversations
    assert receipt.report_delivery == "remote" and receipt.status.value == "open"
    original = saved.model_dump(mode="json")
    for field, value in (("heard_by_actor_ids", ["investigator-2"]), ("report_delivery", "in_person"),
                         ("source_session_id", "other"), ("source_event_id", "wrong"),
                         ("npc_id", "wrong"), ("text", "改写"), ("kind", "promise")):
        with pytest.raises(ValidationError):
            SessionState.model_validate({**original, "npc_conversations": [{**original["npc_conversations"][0], field: value}]})
    with pytest.raises(ValidationError):
        SessionState.model_validate({**original, "npc_conversations": []})
    save = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, form = restore_form(client, sid, "autosave", save.snapshot_id)
    restored = client.post(path, data=form | {"expected_snapshot_version": str(save.version)}, follow_redirects=False)
    assert restored.status_code == 303
    copy = opened_session(restored)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, copy).npc_conversations == [receipt]
        page = resumed.get(f"/app/sessions/{copy}/investigator/investigator-1").text
        assert "远程回报" in page and "&lt;b&gt;底单&lt;/b&gt;" in page
        assert "<b>底单</b>" not in page and 'name="npc_conversation_record_id"' in page
        assert WORDS not in player(resumed, copy, "investigator-2")
        assert state(resumed, sid) == saved


def test_statement_is_not_implicit_and_never_requires_clue_success(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch)
    for opted_in in (False, True):
        sid = mail_case(client)
        ready = send(client, sid, waited=40)
        assert not ready.npc_investigations[0].succeeded
        extra = {"record_statement": "true"} if opted_in else {}
        assert _post(client, ready, "report", delivery="in_person", narration=WORDS,
                     **{"recipient__investigator-1": "true", **extra}).status_code == 303
        after = state(client, sid)
        assert len(after.npc_conversations) == int(opted_in)
        assert after.scenario.clues == ready.scenario.clues
        assert ("npc_conversation_record_id" in after.timeline[-1].structured_payload) == opted_in


def test_failed_and_racing_writes_cannot_separate_location_clue_and_words(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch, total_at_most=30)
    current = split_team(client)
    fields = {"narration": WORDS, "share_linked_clue": "true", "record_statement": "true"}

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("injected failure")

    with monkeypatch.context() as fault:
        fault.setattr(client.app.state.session_service.repository, "save", fail)
        with pytest.raises(RuntimeError, match="injected failure"):
            meet(client, current, **fields)
    assert state(client, current.session_id) == current
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: meet(client, current, **fields).status_code, range(2))) == [303, 409]
    saved = state(client, current.session_id)
    assert saved.state_version == current.state_version + 1 and len(saved.npc_conversations) == 1
    assert saved.scenario.clues[0].owner_actor_ids == saved.npc_conversations[0].heard_by_actor_ids
    assert len(saved.timeline) == len(current.timeline) + 2
