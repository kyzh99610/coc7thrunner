from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from coc_runner.api.web_session_record import render_record_html, render_record_text
from coc_runner.domain.models import ClueProgressState, EventType, SessionEvent, VisibilityScope
from coc_runner.domain.npc_conversation import (
    NpcConversationFollowUp, NpcConversationRecord, NpcConversationShare,
    follow_up_npc_conversation, project_npc_conversations,
)
from coc_runner.domain.session_record import SessionRecord, build_session_record
from coc_runner.infrastructure.models import SessionSnapshotRecord
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start
from tests.test_keeper_local_turn_draft import FINAL_TEXT, MODEL_TEXT, prepare, setup
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PUBLIC = "公开最终叙事：台账日期需要再次核对。"
GROUP = "机房分队专属：只有林舟和周岚看到的编号。"
PRIVATE = "林舟私下确认：不要把这段说法转述给同伴。"
SECRET = "KEEPER_SECRET_EXPORT：不能出现在阅读副本。"
PENDING = "PENDING_DRAFT_EXPORT：尚未审阅的草稿。"


@pytest.fixture
def record_session(client: TestClient):
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "许宁", "陆青")
    _start(client, sid, keeper)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    for text, scope, audience, authoritative, kind in [
        (PUBLIC, "public", [], True, EventType.MANUAL_ACTION),
        (GROUP, "shared_subset", actors[:2], True, EventType.MANUAL_ACTION),
        (PRIVATE, "investigator_private", actors[:1], True, EventType.MANUAL_ACTION),
        (SECRET, "kp_only", [], True, EventType.MANUAL_ACTION),
        (SECRET + " internal", "system_internal", [], True, EventType.MANUAL_ACTION),
        (PENDING, "public", [], False, EventType.REVIEWED_ACTION),
        ("我打算核对台账，但还没有取得结果。", "public", [], True, EventType.PLAYER_ACTION),
        ("Keeper 已编辑的最终文本。", "public", [], True, EventType.REVIEWED_ACTION),
    ]:
        session.timeline.append(SessionEvent(
            event_type=kind, actor_id=keeper, text=text, visibility_scope=scope,
            visible_to=audience, is_authoritative=authoritative,
            structured_payload={"keeper_notes": SECRET, "original_draft": PENDING},
        ))
    for clue, scope, recipients in zip(session.scenario.clues[:3],
            [VisibilityScope.PUBLIC, VisibilityScope.SHARED_SUBSET, VisibilityScope.INVESTIGATOR_PRIVATE],
            [[], actors[:2], actors[:1]], strict=True):
        clue.status = ClueProgressState.DISCOVERED
        clue.visibility_scope = scope; clue.visible_to = recipients
    session.scenario.clues[3].status = ClueProgressState.PARTIALLY_UNDERSTOOD
    session.scenario.clues[3].visibility_scope = VisibilityScope.PUBLIC
    session.scenario.clues[3].text = SECRET + " 仍未核验的完整线索。"
    session.npc_conversations.append(NpcConversationRecord(
        record_id="npc-record-export", npc_id=session.scenario.npcs[0].npc_id, npc_name="旧案柜员",
        kind="promise", text="我明天带来副本。", source_session_id="previous-case", source_scene_id="old-scene",
        source_event_id="old-event", heard_by_actor_ids=actors[:1], created_at=datetime.now(timezone.utc),
    ))
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_reviewed_record_fixtures")
    return sid, keeper, actors


def test_public_and_personal_projection_is_explicit_read_only_and_structured(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    service = client.app.state.session_service
    before = service.repository.get(sid)
    for actor_id in [None, *actors]:
        record = service.export_readable_session_record(sid, actor_id=actor_id)
        assert SessionRecord.model_validate_json(record.model_dump_json()) == record
        text = record.model_dump_json()
        assert PUBLIC in text and SECRET not in text and PENDING not in text
        assert (GROUP in text) == (actor_id in actors[:2])
        assert (PRIVATE in text) == (actor_id == actors[0])
        assert ("我明天带来副本。" in text) == (actor_id == actors[0])
        assert {entry.category for entry in record.entries} >= {"玩家声明", "正式结果"}
        assert "structured_payload" not in text and "keeper_notes" not in text and "source_scene_id" not in text
        assert len(record.clues) == (1 if actor_id not in actors[:2] else 3 if actor_id == actors[0] else 2)
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("format", ["json", "html", "txt"])
def test_downloads_and_role_scopes_never_mutate_session_or_snapshots(client: TestClient, record_session, format: str) -> None:
    sid, _, actors = record_session
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    with service.repository.session_factory() as db:
        snapshots = db.scalar(select(func.count()).select_from(SessionSnapshotRecord))
    for path, private in [(f"/app/sessions/{sid}/recap/export", False),
                          (f"/app/sessions/{sid}/investigator/{actors[0]}/recap/export", True)]:
        response = client.get(path, params={"format":format})
        assert response.status_code == 200
        assert PUBLIC in response.text and SECRET not in response.text and PENDING not in response.text
        assert (PRIVATE in response.text) is private
        assert (GROUP in response.text) is private
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "sandbox; default-src 'none'" in response.headers["content-security-policy"]
        assert response.headers["content-disposition"].endswith(f'.{format}"')
        assert "林舟" not in response.headers["content-disposition"]
    scoped = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap/export", params={"format":format,"scope":"public"})
    public = client.get(f"/app/sessions/{sid}/recap/export", params={"format":format})
    assert scoped.content == public.content
    assert service.snapshot_session(sid) == before
    with service.repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == snapshots


def test_rendered_reading_copy_has_no_active_html_or_external_assets(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    state = client.app.state.session_service.repository.get(sid)
    malicious = '<script>alert(1)</script><img src="https://external.invalid/x"><style>body{display:none}</style>'
    state.scenario.title = malicious
    state.timeline[-1].text = malicious
    state.npc_conversations[0].text = malicious
    record = build_session_record(state, actor_id=actors[0])
    html = render_record_html(record)
    assert '&lt;script&gt;' in html and '&lt;img' in html
    for marker in ('<script', '<img', '<iframe', 'href=', '<form', '<link'):
        assert marker not in html
    assert malicious in render_record_text(record)
    assert 'white-space:pre-wrap' in html and '@media print' in html and 'lang="zh-CN"' in html


def test_recap_pages_expose_public_and_personal_downloads_with_warning(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    keeper = client.get(f"/app/sessions/{sid}/recap")
    mine = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap")
    assert '保存跑团记录' in keeper.text and f'/app/sessions/{sid}/recap/export?format=html' in keeper.text
    assert '我的可见记录' not in keeper.text
    assert '我的可见记录' in mine.text and '不要未经核对转发给全桌' in mine.text
    assert 'scope=public&amp;format=html' in mine.text and '离线阅读 / 打印' in mine.text


def test_edited_review_exports_final_text_only(client: TestClient) -> None:
    from coc_runner.domain.models import ReviewDraftRequest
    sid, keeper, actors, provider, fields = setup(client)
    draft = prepare(client, sid, fields).draft_action
    service = client.app.state.session_service
    assert MODEL_TEXT not in client.get(f'/app/sessions/{sid}/recap/export?format=json').text
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='edit', final_text=FINAL_TEXT,
        expected_state_version=service.repository.get(sid).state_version,
    ))
    text = client.get(f'/app/sessions/{sid}/recap/export?format=json').text
    assert FINAL_TEXT in text and MODEL_TEXT not in text
    assert len(provider.calls) == 1


def test_rejected_draft_is_never_exported(client: TestClient) -> None:
    from coc_runner.domain.models import ReviewDraftRequest
    sid, keeper, actors, provider, fields = setup(client, private=True)
    draft = prepare(client, sid, fields).draft_action
    service = client.app.state.session_service
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='reject', expected_state_version=service.repository.get(sid).state_version,
    ))
    for path in (f'/app/sessions/{sid}/recap/export', f'/app/sessions/{sid}/investigator/{actors[0]}/recap/export'):
        assert MODEL_TEXT not in client.get(path+'?format=json').text
    assert len(provider.calls)==1


@pytest.mark.parametrize("format", ["pdf", "../db", "keeper", ""])
def test_invalid_format_and_unknown_actor_fail_closed(client: TestClient, record_session, format: str) -> None:
    sid, _, _ = record_session
    assert client.get(f'/app/sessions/{sid}/recap/export',params={'format':format}).status_code == 422
    assert client.get(f'/app/sessions/{sid}/investigator/unknown/recap/export').status_code == 404
    assert client.get('/app/sessions/not-found/recap/export').status_code == 404
    assert client.get(f'/app/sessions/{sid}/investigator/investigator-1/recap/export?scope=keeper').status_code == 422


def test_real_network_role_credentials_are_required_for_each_download(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    app = client.app
    access = app.state.session_role_access
    def joined(role: str) -> TestClient:
        peer = _network_client(app)
        peer.get(f'/app/sessions/{sid}/join')
        assert peer.post(f'/app/sessions/{sid}/join',data={'code':access.code_for(sid,role)},headers={'origin':LOCAL_ORIGIN}).status_code==200
        return peer
    with joined(actors[0]) as first, joined(actors[1]) as second, _network_client(app) as stranger:
        for format in ('html','txt','json'):
            first_path=f'/app/sessions/{sid}/investigator/{actors[0]}/recap/export?format={format}'
            own=first.get(first_path)
            assert own.status_code==200 and PRIVATE in own.text
            assert first.get(f'/app/sessions/{sid}/investigator/{actors[1]}/recap/export?format={format}').status_code==403
            assert second.get(first_path).status_code==403 and stranger.get(first_path).status_code==403
            other=second.get(f'/app/sessions/{sid}/investigator/{actors[1]}/recap/export?format={format}')
            assert other.status_code==200 and PRIVATE not in other.text and GROUP in other.text
            assert first.get(f'/app/sessions/{sid}/recap/export?format={format}').status_code==403
            public=first.get(first_path+'&scope=public')
            assert public.status_code==200 and PRIVATE not in public.text and GROUP not in public.text
        with joined('keeper') as keeper:
            public=keeper.get(f'/app/sessions/{sid}/recap/export?format=json')
            assert public.status_code==200 and PRIVATE not in public.text and SECRET not in public.text


def test_export_survives_restart_and_preserves_exact_text(client: TestClient, record_session) -> None:
    sid, _, actors = record_session
    before=client.get(f'/app/sessions/{sid}/investigator/{actors[0]}/recap/export?format=json').content
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert restarted.get(f'/app/sessions/{sid}/investigator/{actors[0]}/recap/export?format=json').content==before


def test_relayed_npc_memory_cannot_leak_newer_private_follow_up(client: TestClient, record_session) -> None:
    sid, keeper, actors = record_session
    session=client.app.state.session_service.repository.get(sid)
    original=session.npc_conversations[0]
    old=project_npc_conversations([original],keeper=False,viewer_id=actors[0])[0]
    share=NpcConversationShare(
        share_id='record-share',session_id=sid,source_actor_id=actors[0],source_actor_name='林舟',
        target_actor_ids=actors[1:2],snapshot=old,knowledge_time=original.created_at,
        created_at=original.created_at+timedelta(seconds=1),decision='approved',
        decided_at=original.created_at+timedelta(seconds=2),operator_id=keeper,
    )
    updated=follow_up_npc_conversation(original.model_copy(update={'shares':[share]}),NpcConversationFollowUp(
        session_id=sid,operator_id=keeper,status='fulfilled',note='后来私下交付了副本；同伴尚未得知。',
        created_at=original.created_at+timedelta(seconds=3),
    ))
    session.npc_conversations=[updated]
    first=build_session_record(session,actor_id=actors[0])
    second=build_session_record(session,actor_id=actors[1])
    assert '后来私下交付了副本' in first.model_dump_json()
    assert '后来私下交付了副本' not in second.model_dump_json()
    assert second.npc_conversations[0].status=='待追问 / 核验'
    assert second.npc_conversations[0].relayed_by=='林舟'
    assert not build_session_record(session).npc_conversations


@pytest.mark.parametrize('type,expected', [
    ('free_text_action','玩家声明'), ('deterministic_rule_check_receipt','规则结果'),
    ('deterministic_pushed_rule_check_receipt','规则结果'), ('deterministic_san_check_receipt','规则结果'),
    ('deterministic_luck_spend_receipt','规则结果'), ('deterministic_chase_check_receipt','规则结果'),
    ('deterministic_chase_speed_check_receipt','规则结果'), ('deterministic_chase_movement_receipt','规则结果'),
    ('deterministic_skill_development_receipt','规则结果'), ('deterministic_luck_recovery_receipt','规则结果'),
    ('player_declaration_withdrawal','玩家操作'),
    ({'unknown':'legacy-payload'},'玩家操作'), (['unknown'],'玩家操作'),
])
def test_dice_receipts_are_not_mislabeled_as_player_intentions(client: TestClient, record_session, type: object, expected: str) -> None:
    sid, _, actors=record_session
    session=client.app.state.session_service.repository.get(sid)
    session.timeline.append(SessionEvent(event_type='player_action',actor_id=actors[0],text='已保存的回执正文。',structured_payload={'type':type}))
    record=build_session_record(session,actor_id=actors[0])
    assert record.entries[-1].category==expected
    assert 'structured_payload' not in record.model_dump_json()
