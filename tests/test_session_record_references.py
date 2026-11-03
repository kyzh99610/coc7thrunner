from __future__ import annotations

from datetime import timedelta
from html import escape
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select

from coc_runner.api.web_session_record import render_record_html, render_record_text
from coc_runner.domain.archived_clue_reference import archived_clue_sources
from coc_runner.domain.models import ClueProgressState, EventType, PlayerActionRequest, SessionEvent, SessionState
from coc_runner.domain.npc_conversation import NpcConversationFollowUp, follow_up_npc_conversation
from coc_runner.domain.session_record import SessionRecord, build_session_record
from coc_runner.infrastructure.models import SessionSnapshotRecord
from coc_runner.main import create_app
from tests.test_archived_clue_action_references import _continue, _reference, _submit
from tests.test_investigator_clue_references import NEWER, ORIGINAL, _setup, _submit as submit_clue
from tests.test_session_record_export import record_session, SECRET, PENDING
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


class ReadingMarkup(HTMLParser):
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        assert tag not in {"script", "img", "iframe", "form", "object", "embed", "link"}
        assert not {key for key, _ in attrs} & {"src", "href", "srcdoc"}


def _download(client: TestClient, sid: str, actor: str | None, format: str = "json") -> Response:
    path = f"/app/sessions/{sid}"
    if actor:
        path += f"/investigator/{actor}"
    return client.get(path + "/recap/export", params={"format": format})


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_old_case_citations_survive_all_reading_formats_without_source_lookup(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, players: int,
) -> None:
    source, keeper, actors, _ = _setup(client, players)
    sid = _continue(client, source, keeper)
    reference = _reference(client, sid, actors[0])
    assert _submit(client, sid, actors[0], reference.reference_key).status_code == 303
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with service.repository.session_factory() as db:
        snapshots = db.scalar(select(func.count()).select_from(SessionSnapshotRecord))
    original_get = service.repository.get

    def guarded_get(requested: str) -> SessionState | None:
        assert requested != source, "reading copies must not reload an old case"
        return original_get(requested)

    monkeypatch.setattr(service.repository, "get", guarded_get)
    for actor in actors:
        record = SessionRecord.model_validate_json(_download(client, sid, actor).content)
        entry = record.entries[-1]
        assert entry.archived_clue_reference == reference
        for format in ("html", "txt", "json"):
            response = _download(client, sid, actor, format)
            assert response.status_code == 200
            assert ORIGINAL in response.text and reference.source_scenario_title in response.text
            assert "KEEPER_ONLY_ARCHIVE_TRUTH" not in response.text
            if format != "json":
                assert "归档副本，不等同本案事实" in response.text
                assert "部分理解，仍待核对" in response.text
    assert ORIGINAL not in _download(client, sid, None).text
    assert service.repository.get(sid) == before
    with service.repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == snapshots


def test_correction_and_restart_do_not_replace_the_submitted_clue_version(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client)
    assert submit_clue(client, sid, actors[0], clue_id).status_code == 303
    service = client.app.state.session_service
    session = service.repository.get(sid)
    clue = next(item for item in session.scenario.clues if item.clue_id == clue_id)
    clue.text = NEWER
    clue.status = ClueProgressState.DISCOVERED
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_later_correction")
    response = _download(client, sid, actors[0])
    record = SessionRecord.model_validate_json(response.content)
    reference = record.entries[-1].clue_reference
    assert reference.text == ORIGINAL and reference.status == "partially_understood"
    assert any(clue.text == NEWER for clue in record.clues)
    for format in ("html", "txt"):
        text = _download(client, sid, actors[0], format).text
        assert ORIGINAL in text and NEWER in text and "提交时副本" in text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _download(restarted, sid, actors[0]).content == response.content


def _cite_conversation(client: TestClient, sid: str, actor: str) -> None:
    service = client.app.state.session_service
    session = service.repository.get(sid)
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, action_text="我追问柜员当时答应的副本。",
        expected_state_version=session.state_version, npc_conversation_record_id="npc-record-export",
    ))


def test_npc_citation_is_frozen_and_distinct_from_current_conversation(client: TestClient, record_session) -> None:
    sid, keeper, actors = record_session
    _cite_conversation(client, sid, actors[0])
    service = client.app.state.session_service
    session = service.repository.get(sid)
    original = session.npc_conversations[0]
    session.npc_conversations[0] = follow_up_npc_conversation(original, NpcConversationFollowUp(
        session_id=sid, operator_id=keeper, status="fulfilled", note="后来已经交付；不能回填旧声明。",
        created_at=original.created_at + timedelta(seconds=10),
    ))
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_later_npc_follow_up")
    record = SessionRecord.model_validate_json(_download(client, sid, actors[0]).content)
    reference = record.entries[-1].npc_conversation_reference
    assert reference.text == "我明天带来副本。" and reference.status == "待追问 / 核验"
    assert reference.follow_up_notes == [] and record.npc_conversations[0].status == "约定已履行"
    for format in ("html", "txt"):
        text = _download(client, sid, actors[0], format).text
        assert "引用 NPC 原话（提交时副本，不等同事实）" in text
        assert "后来已经交付" in text and "待追问 / 核验" in text
    for actor in [None, *actors[1:]]:
        assert "我明天带来副本。" not in _download(client, sid, actor).text


def test_private_reference_downloads_require_the_matching_role(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    _cite_conversation(client, sid, actors[0])
    app = client.app
    with _network_client(app) as first, _network_client(app) as second:
        for peer, actor in ((first, actors[0]), (second, actors[1])):
            peer.get(f"/app/sessions/{sid}/join")
            assert peer.post(f"/app/sessions/{sid}/join", data={
                "code": app.state.session_role_access.code_for(sid, actor),
            }, headers={"origin": LOCAL_ORIGIN}).status_code == 200
        for format in ("html", "txt", "json"):
            assert "我明天带来副本。" in _download(first, sid, actors[0], format).text
            assert _download(second, sid, actors[0], format).status_code == 403
            assert "我明天带来副本。" not in _download(second, sid, actors[1], format).text
            public = first.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap/export", params={
                "format": format, "scope": "public",
            })
            assert "我明天带来副本。" not in public.text


def test_malformed_and_hidden_reference_metadata_is_not_forwarded(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    session = client.app.state.session_service.repository.get(sid)
    for scope, authoritative in (("public", True), ("kp_only", True), ("public", False)):
        session.timeline.append(SessionEvent(
            event_type=EventType.PLAYER_ACTION, actor_id=actors[0], text="我核对材料。",
            visibility_scope=scope, is_authoritative=authoritative,
            structured_payload={key: {"text": SECRET, "private_notes": PENDING} for key in (
                "clue_reference", "archived_clue_reference", "npc_conversation_reference",
            )},
        ))
    record = build_session_record(session, actor_id=actors[0])
    assert record.entries[-1].reference_unavailable is True
    assert len([item for item in record.entries if item.reference_unavailable]) == 1
    serialized = record.model_dump_json()
    assert SECRET not in serialized and PENDING not in serialized and "private_notes" not in serialized
    assert "引用元数据不完整" in render_record_text(record)
    assert "引用元数据不完整" in render_record_html(record)


def test_legacy_records_without_references_keep_their_json_shape(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    record = build_session_record(client.app.state.session_service.repository.get(sid), actor_id=actors[0])
    payload = record.model_dump(mode="json")
    assert all(set(entry) == {"created_at", "category", "author", "text"} for entry in payload["entries"])
    assert SessionRecord.model_validate(payload) == record


@pytest.mark.parametrize("legacy_summary", [False, True])
def test_archived_excerpt_summary_and_untrusted_extras_remain_safe(
    client: TestClient, legacy_summary: bool,
) -> None:
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    session = client.app.state.session_service.repository.get(sid)
    memory = session.character_states[actors[0]].case_memory_history[-1]
    material = memory.known_clues[0]
    malicious = '<script>window.hacked=true</script><img src="https://example.invalid/x">'
    material.title = malicious
    if legacy_summary:
        material.full_text = None
        material.status = None
        material.summary = malicious + "这里只保存旧摘要。"
    else:
        material.full_text = malicious + "当时仍未核对的原文。" * 1000
    reference = archived_clue_sources([memory])[0]
    session.timeline.append(SessionEvent(
        event_type="player_action", actor_id=actors[0], text="我核对旧材料，不将引用直接当作事实。",
        visibility_scope="investigator_private", visible_to=[actors[0]],
        structured_payload={"archived_clue_reference": {**reference.model_dump(mode="json"),
            "private_notes": SECRET, "raw_provider_envelope": PENDING}},
    ))
    record = build_session_record(session, actor_id=actors[0])
    assert record.entries[-1].archived_clue_reference == reference
    serialized = record.model_dump_json()
    assert SECRET not in serialized and PENDING not in serialized and "private_notes" not in serialized
    assert "raw_provider_envelope" not in serialized
    html = render_record_html(record)
    assert escape(malicious) in html and malicious not in html
    ReadingMarkup().feed(html)
    assert malicious in render_record_text(record)
    if legacy_summary:
        assert reference.summary_only is True and reference.status is None
        assert "旧档案仅保存摘要" in html and "旧档案未记录理解状态" in html
    else:
        assert reference.text_is_excerpt is True and len(reference.text) == 8192
        assert "前段节选" in html and reference.document_sha256 in html
    for actor in [None, *actors[1:]]:
        assert malicious not in build_session_record(session, actor_id=actor).model_dump_json()


def test_npc_quote_is_allowlisted_and_preserves_secondhand_origin(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    _cite_conversation(client, sid, actors[0])
    session = client.app.state.session_service.repository.get(sid)
    quote = session.timeline[-1].structured_payload["npc_conversation_reference"]
    quote.update({"relayed_by": "林越", "follow_up_notes": ["更早跟进", "转述时的最后跟进"],
                  "reply_to_record_id": SECRET, "heard_by_actor_ids": [SECRET], "private_notes": PENDING})
    record = build_session_record(session, actor_id=actors[0])
    reference = record.entries[-1].npc_conversation_reference
    assert reference.relayed_by == "林越" and reference.follow_up_notes == ["转述时的最后跟进"]
    assert SECRET not in record.model_dump_json() and PENDING not in record.model_dump_json()
    for text in (render_record_html(record), render_record_text(record)):
        assert "由 林越 转述，不是亲耳证言。" in text
        assert "转述时的最后跟进" in text and "更早跟进" not in text
