from __future__ import annotations

from html import escape
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from tests.test_keeper_supervised_npc_dialogue import _prepare
from tests.test_keeper_supervised_npc_conversations import KEEPER_ID, SOURCE_ID, _snapshot


NOTE = '未提交的 NPC 文本：<script>不是脚本</script> & 只留给 Keeper。'


def _submission(client: TestClient, operation: str) -> tuple[str, dict[str, str]]:
    npc_id, record_id, source_id = _prepare(client)
    data = {"operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client)["state_version"])}
    root = f"/app/sessions/{SOURCE_ID}/keeper"
    if operation == "record":
        data.update(npc_id=npc_id, kind="statement", text=NOTE, publish_to_witnesses="true", record_confirmed="true")
        return root + "/npc-conversations", data
    if operation == "reply":
        data.update(npc_id=npc_id, source_player_action_id=source_id, kind="statement", text=NOTE, dialogue_confirmed="true")
        return root + "/npc-dialogue-resolution", data
    data.update(status="corroborated", note=NOTE, follow_up_confirmed="true")
    return root + f"/npc-conversations/{record_id}/follow-up", data


def _copy(html: str) -> str:
    found = re.search(r'<article id="npc-conversation-working-copy"[^>]*>(.*?)</article>', html, re.S)
    assert found is not None
    return found[1]


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
def test_stale_npc_submission_retains_text_only_in_a_keeper_readonly_copy(
    client: TestClient, operation: str,
) -> None:
    url, data = _submission(client, operation)
    data["expected_state_version"] = "1"
    before = _snapshot(client)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 409
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "same-origin"
    copy = _copy(response.text)
    assert escape(NOTE) in copy and NOTE not in response.text
    assert "不会自动重发" in copy and "仅留在本页" in copy and "原提交版本" in copy
    assert "<form" not in copy and "<input" not in copy and "<textarea" not in copy
    assert not re.search(r'<textarea\b[^>]*>' + re.escape(escape(NOTE)), response.text)
    assert re.search(r'<details\b[^>]*id="keeper-tools-npcs"[^>]*\bopen', response.text)
    for form in re.findall(r'<form\b[^>]*action="[^"]*(?:npc-conversations|npc-dialogue-resolution)[^"]*"[^>]*>(.*?)</form>', response.text, re.S):
        assert " checked" not in form
        assert f'name="expected_state_version" value="{before["state_version"]}"' in form
    assert _snapshot(client) == before
    assert 'id="npc-conversation-working-copy"' not in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    for role in before["character_states"]:
        assert "未提交的 NPC 文本" not in client.get(f"/app/sessions/{SOURCE_ID}/investigator/{role}").text
    assert "未提交的 NPC 文本" not in client.get(f"/app/sessions/{SOURCE_ID}/recap").text
    assert _snapshot(client) == before


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
@pytest.mark.parametrize("invalid", ["confirmation", "enum", "version"])
def test_invalid_npc_submission_keeps_text_without_saving_or_resolving_actions(
    client: TestClient, operation: str, invalid: str,
) -> None:
    url, data = _submission(client, operation)
    if invalid == "confirmation":
        flag = {"record": "record_confirmed", "reply": "dialogue_confirmed", "follow_up": "follow_up_confirmed"}[operation]
        data[flag] = "false"
    elif invalid == "enum":
        data["status" if operation == "follow_up" else "kind"] = "not-a-valid-choice"
    else:
        data["expected_state_version"] = "oops"
    before = _snapshot(client)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 400
    assert escape(NOTE) in _copy(response.text)
    assert response.headers["cache-control"] == "no-store"
    assert _snapshot(client) == before


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
@pytest.mark.parametrize("tamper", ["duplicate", "extra", "long", "large", "fields", "utf8", "percent", "json"])
def test_malformed_npc_forms_fail_before_echoing_or_mutating_anything(
    client: TestClient, operation: str, tamper: str,
) -> None:
    url, data = _submission(client, operation)
    pairs = list(data.items())
    text_key = "note" if operation == "follow_up" else "text"
    if tamper == "duplicate":
        pairs.append((text_key, "second-copy"))
    elif tamper == "extra":
        pairs.append(("private_payload", "never-reflect"))
    elif tamper == "long":
        pairs = [(key, "x" * 601 if key == text_key else value) for key, value in pairs]
    elif tamper == "fields":
        pairs += [("language_preference", "zh-CN")] * 11
    body, content_type = urlencode(pairs).encode(), "application/x-www-form-urlencoded"
    if tamper == "large":
        body = text_key.encode() + b"=" + b"x" * 16385
    elif tamper == "utf8":
        body = text_key.encode() + b"=%FF"
    elif tamper == "percent":
        body = text_key.encode() + b"=%ZZ"
    elif tamper == "json":
        body, content_type = b'{}', "application/json"
    before = _snapshot(client)
    response = client.post(url, content=body, headers={"content-type": content_type}, follow_redirects=False)
    assert response.status_code == 400
    assert 'id="npc-conversation-working-copy"' not in response.text
    assert "never-reflect" not in response.text and escape(NOTE) not in response.text
    assert _snapshot(client) == before


def test_reply_copy_survives_when_another_tab_already_resolved_the_question(client: TestClient) -> None:
    url, data = _submission(client, "reply")
    first = {**data, "text": "已经由另一页明确保存的回答。"}
    assert client.post(url, data=first, follow_redirects=False).status_code == 303
    before = _snapshot(client)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 409
    assert escape(NOTE) in _copy(response.text)
    assert 'class="form-stack npc-dialogue-response-form"' not in response.text
    assert _snapshot(client) == before


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
def test_success_does_not_create_an_unsent_copy_or_repost_on_receipt_get(
    client: TestClient, operation: str,
) -> None:
    url, data = _submission(client, operation)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303
    saved = _snapshot(client)
    assert 'id="npc-conversation-working-copy"' not in client.get(response.headers["location"]).text
    assert _snapshot(client) == saved


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
def test_investigators_cannot_obtain_a_keeper_copy_by_posting_to_its_route(
    client: TestClient, operation: str,
) -> None:
    from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

    url, data = _submission(client, operation)
    before = _snapshot(client)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-2"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        response = player.post(url, data=data, headers={"origin": LOCAL_ORIGIN})
        assert response.status_code == 403
        assert escape(NOTE) not in response.text and "未提交的 NPC 文本" not in response.text
        assert 'id="npc-conversation-working-copy"' not in response.text
    assert _snapshot(client) == before


@pytest.mark.parametrize("operation", ["record", "reply", "follow_up"])
def test_valid_six_hundred_character_unicode_text_fits_the_bounded_form(
    client: TestClient, operation: str,
) -> None:
    url, data = _submission(client, operation)
    data["note" if operation == "follow_up" else "text"] = "核" * 599 + "\U0001f4dd"
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303


def test_missing_record_keeps_its_unsent_note_outside_the_current_record_cards(client: TestClient) -> None:
    url, data = _submission(client, "follow_up")
    url = url.rsplit("/", 2)[0] + "/missing-record/follow-up"
    before = _snapshot(client)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code in {400, 404}
    assert escape(NOTE) in _copy(response.text)
    assert response.headers["cache-control"] == "no-store"
    assert _snapshot(client) == before
