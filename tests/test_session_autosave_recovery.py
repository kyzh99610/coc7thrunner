from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStartRequest
from coc_runner.domain.session_autosave import AutosaveRestoreRequest
from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.restore_helpers import restore_form


ORIGIN = "http://127.0.0.1:8765"
PRIVATE = "只有 Keeper 知道的恢复测试秘密"


def _start(client: TestClient) -> str:
    response = client.post("/sessions/start", json={
        "keeper_id": "keeper-1", "keeper_name": "恢复主持人",
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟"),
                         make_participant("investigator-2", "周岚")],
    })
    assert response.status_code == 201
    return response.json()["session_id"]


def _base(session_id: str) -> str:
    return f"/app/sessions/{session_id}/keeper/autosaves"


def _add_action(client: TestClient, session_id: str) -> None:
    response = client.post(f"/sessions/{session_id}/player-action", json={
        "actor_id": "investigator-1", "action_text": "检查书桌抽屉。",
        "structured_action": {"type": "inspect_desk"},
    })
    assert response.status_code == 202


def _all_rows(client: TestClient) -> tuple[list, list]:
    with client.app.state.session_service.repository.session_factory() as db:
        sessions = db.execute(select(
            SessionRecord.session_id, SessionRecord.current_version, SessionRecord.session_json,
        ).order_by(SessionRecord.session_id)).all()
        snapshots = db.execute(select(
            SessionSnapshotRecord.snapshot_id, SessionSnapshotRecord.session_id,
            SessionSnapshotRecord.version, SessionSnapshotRecord.session_json,
        ).order_by(SessionSnapshotRecord.snapshot_id)).all()
        return sessions, snapshots


def test_autosave_list_preview_are_read_only_and_available_without_named_save(client: TestClient) -> None:
    session_id = _start(client)
    _add_action(client, session_id)
    service = client.app.state.session_service
    page = SessionAutosaveService(service).list_page(session_id)
    assert [item.version for item in page.items] == [2, 1]
    before = _all_rows(client)
    assert service.list_checkpoints(session_id).checkpoints == []
    keeper = client.get(f"/app/sessions/{session_id}/keeper")
    assert f'href="{_base(session_id)}"' in keeper.text
    history = client.get(_base(session_id))
    assert history.status_code == 200
    assert "自动存档历史" in history.text
    assert "查看这个时点" in history.text
    assert "/restore\"" not in history.text
    preview = client.get(_base(session_id), params={"selected": page.items[-1].snapshot_id})
    assert preview.status_code == 200
    assert "恢复前预览：版本 1" in preview.text
    assert "林舟" in preview.text and "周岚" in preview.text
    assert "HP " in preview.text and "SAN " in preview.text
    assert 'name="restore_as_new_session_confirmed" value="true" required' in preview.text
    assert ' checked' not in preview.text
    assert _all_rows(client) == before


@pytest.mark.parametrize("data", [
    {}, {"expected_snapshot_version": "1"},
    {"expected_snapshot_version": "1", "restore_as_new_session_confirmed": "false"},
    {"expected_snapshot_version": "oops", "restore_as_new_session_confirmed": "true"},
    {"expected_snapshot_version": "0", "restore_as_new_session_confirmed": "true"},
    {"expected_snapshot_version": "2", "restore_as_new_session_confirmed": "true"},
])
def test_bad_restore_confirmation_or_version_never_creates_session(client: TestClient, data: dict) -> None:
    session_id = _start(client)
    saved = SessionAutosaveService(client.app.state.session_service).list_page(session_id).items[0]
    before = _all_rows(client)
    protected_before = client.app.state.session_role_access.protected_session_ids()
    response = client.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data=data)
    assert response.status_code == 400
    assert "未执行恢复" in response.text or "没有恢复任何游戏状态" in response.text
    assert _all_rows(client) == before
    assert client.app.state.session_role_access.protected_session_ids() == protected_before


def test_restore_preserves_snapshot_without_replaying_effects_and_leaves_source_unchanged(client: TestClient) -> None:
    session_id = _start(client)
    service = client.app.state.session_service
    _add_action(client, session_id)
    historical = service.snapshot_session(session_id)
    saved = SessionAutosaveService(service).list_page(session_id).items[0]
    _add_action(client, session_id)
    before = _all_rows(client)
    response = client.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
        **restore_form(client, session_id, 'autosave', saved.snapshot_id)[1],
        "expected_snapshot_version": saved.version, "restore_as_new_session_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303
    new_id = urlsplit(response.headers["location"]).path.split("/")[3]
    restored = service.snapshot_session(new_id)
    assert restored["state_version"] == 1
    assert restored["timeline"][:-1] == historical["timeline"]
    assert restored["timeline"][-1]["event_type"] == "import"
    assert restored["timeline"][-1]["structured_payload"]["original_version"] == saved.version
    for field in ("participants", "scenario", "character_states", "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert restored[field] == historical[field]
    after = _all_rows(client)
    assert [row for row in after[0] if row.session_id != new_id] == before[0]
    assert [row for row in after[1] if row.session_id != new_id] == before[1]
    assert len([row for row in after[1] if row.session_id == new_id]) == 1
    assert "已从自动存档创建独立恢复副本" in client.get(response.headers["location"]).text


def test_pagination_is_stable_when_new_saves_arrive_and_versions_tie(client: TestClient) -> None:
    session_id = _start(client)
    service = client.app.state.session_service
    for _ in range(24):
        state = service.repository.get(session_id)
        previous = state.state_version
        state.state_version += 1
        service.repository.save(state, reason="test_save", expected_version=previous)
    with service.repository.session_factory.begin() as db:
        first = db.execute(select(SessionSnapshotRecord).where(
            SessionSnapshotRecord.session_id == session_id,
            SessionSnapshotRecord.version == 1,
        )).scalar_one()
        db.add(SessionSnapshotRecord(snapshot_id="snapshot-tied-version", session_id=session_id,
                                     version=1, reason=first.reason, session_json=first.session_json))
    autosaves = SessionAutosaveService(service)
    first_page = autosaves.list_page(session_id)
    assert len(first_page.items) == 20 and first_page.next_before
    _add_action(client, session_id)
    older = autosaves.list_page(session_id, before=first_page.next_before)
    ids = [item.snapshot_id for item in first_page.items + older.items]
    assert len(ids) == len(set(ids)) == 26
    assert older.next_before is None
    assert [item.version for item in older.items] == [5, 4, 3, 2, 1, 1]
    assert "更早的自动存档" in client.get(_base(session_id)).text


def test_cross_session_snapshot_and_cursor_fail_closed(client: TestClient) -> None:
    first = _start(client)
    second = _start(client)
    saved = SessionAutosaveService(client.app.state.session_service).list_page(first).items[0]
    before = _all_rows(client)
    assert client.get(_base(second), params={"before": saved.snapshot_id}).status_code == 400
    assert client.get(_base(second), params={"selected": saved.snapshot_id}).status_code == 404
    assert client.post(f"{_base(second)}/{saved.snapshot_id}/restore", data={
        "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
    }).status_code == 404
    assert _all_rows(client) == before


@pytest.mark.parametrize("damage", ["invalid_json", "identity", "version", "schema", "array"])
def test_corrupt_autosave_is_listable_but_never_restored_or_exposed(client: TestClient, damage: str) -> None:
    session_id = _start(client)
    service = client.app.state.session_service
    saved = SessionAutosaveService(service).list_page(session_id).items[0]
    with service.repository.session_factory.begin() as db:
        record = db.get(SessionSnapshotRecord, saved.snapshot_id)
        payload = json.loads(record.session_json)
        if damage == "identity":
            payload["session_id"] = "other-session"
        elif damage == "version":
            payload["state_version"] = 99
        elif damage == "schema":
            payload["participants"] = PRIVATE
        record.session_json = (PRIVATE if damage == "invalid_json" else "[]" if damage == "array"
                               else json.dumps(payload, ensure_ascii=False))
    before = _all_rows(client)
    assert client.get(_base(session_id)).status_code == 200
    preview = client.get(_base(session_id), params={"selected": saved.snapshot_id})
    assert preview.status_code == 400
    assert PRIVATE not in preview.text
    assert "无法通过完整性检查" in preview.text
    response = client.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
        "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
    })
    assert response.status_code == 400
    assert PRIVATE not in response.text
    assert _all_rows(client) == before


def test_valid_history_can_recover_even_if_current_payload_is_unreadable(client: TestClient) -> None:
    session_id = _start(client)
    service = client.app.state.session_service
    saved = SessionAutosaveService(service).list_page(session_id).items[0]
    with service.repository.session_factory.begin() as db:
        db.get(SessionRecord, session_id).session_json = "damaged current state"
    assert client.get(_base(session_id)).status_code == 200
    assert client.get(_base(session_id), params={"selected": saved.snapshot_id}).status_code == 200
    restored = client.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
        **restore_form(client, session_id, 'autosave', saved.snapshot_id)[1],
        "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
    }, follow_redirects=False)
    assert restored.status_code == 303
    with service.repository.session_factory() as db:
        assert db.get(SessionRecord, session_id).session_json == "damaged current state"


def _network(app) -> TestClient:
    return TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 42000))


def _join(client: TestClient, session_id: str, role: str) -> None:
    client.get(f"/app/sessions/{session_id}/join")
    code = client.app.state.session_role_access.code_for(session_id, role)
    response = client.post(f"/app/sessions/{session_id}/join", data={"code": code},
                           headers={"origin": ORIGIN}, follow_redirects=False)
    assert response.status_code == 303


def test_keeper_only_restore_has_fresh_role_boundary_and_survives_restart(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'autosaves.sqlite').as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    session_id = "session-autosave-protected-test"
    with _network(app) as keeper, _network(app) as player, _network(app) as stranger:
        app.state.session_role_access.reserve(session_id)
        app.state.session_service.start_session(SessionStartRequest(
            session_id=session_id, keeper_id="keeper-1", keeper_name="存档主持人",
            scenario=make_scenario(), participants=[make_participant("investigator-1", "林舟"),
                                                    make_participant("investigator-2", "周岚")],
        ))
        _join(keeper, session_id, "keeper")
        _join(player, session_id, "investigator-1")
        saved = SessionAutosaveService(app.state.session_service).list_page(session_id).items[0]
        for untrusted in (player, stranger):
            assert untrusted.get(_base(session_id)).status_code == 403
            assert untrusted.get(_base(session_id), params={"selected": saved.snapshot_id}).status_code == 403
            assert untrusted.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
                "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
            }, headers={"origin": ORIGIN}).status_code == 403
        keeper.get(_base(session_id), params={"selected": saved.snapshot_id})
        assert keeper.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
            "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
        }, headers={"origin": "http://untrusted.example"}).status_code == 403
        restored = keeper.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
            **restore_form(keeper, session_id, 'autosave', saved.snapshot_id)[1],
            "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
        }, headers={"origin": ORIGIN}, follow_redirects=False)
        assert restored.status_code == 303
        restored_id = urlsplit(restored.headers["location"]).path.split("/")[3]
        assert app.state.session_role_access.is_protected(restored_id)
        assert keeper.get(restored.headers["location"]).status_code == 200
        for untrusted in (player, stranger):
            assert untrusted.get(f"/sessions/{restored_id}/snapshot").status_code == 403
            assert untrusted.get(f"/app/sessions/{restored_id}/keeper").status_code == 403
            assert restored_id not in untrusted.get("/app/sessions").text
        old_code = app.state.session_role_access.code_for(session_id, "investigator-1")
        assert not app.state.session_role_access.verify_code(restored_id, "investigator-1", old_code)
        _join(player, restored_id, "investigator-1")
        own = player.get(f"/app/sessions/{restored_id}/investigator/investigator-1")
        assert own.status_code == 200
        assert "周岚 的私人笔记" not in own.text
        assert "自动存档历史" not in own.text
        source_snapshot = app.state.session_service.snapshot_session(session_id)
        restored_snapshot = app.state.session_service.snapshot_session(restored_id)
    with _network(create_app(settings)) as reopened:
        _join(reopened, restored_id, "keeper")
        assert reopened.get(f"/app/sessions/{restored_id}/keeper").status_code == 200
        assert reopened.app.state.session_service.snapshot_session(restored_id) == restored_snapshot
        assert reopened.app.state.session_service.snapshot_session(session_id) == source_snapshot


def test_read_only_browsing_does_not_change_database_bytes(tmp_path: Path) -> None:
    db_path = tmp_path / "readonly-history.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    with TestClient(app) as client:
        session_id = _start(client)
        saved = SessionAutosaveService(app.state.session_service).list_page(session_id).items[0]
        before = hashlib.sha256(db_path.read_bytes()).hexdigest()
        for _ in range(2):
            assert client.get(_base(session_id)).status_code == 200
            assert client.get(_base(session_id), params={"selected": saved.snapshot_id}).status_code == 200
        assert hashlib.sha256(db_path.read_bytes()).hexdigest() == before


def test_keeper_recovery_code_can_reenter_damaged_session_after_restart(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'damaged-protected.sqlite').as_posix()}", local_llm_enabled=False)
    session_id = "session-damaged-protected-recovery"
    app = create_app(settings)
    with _network(app):
        app.state.session_role_access.reserve(session_id)
        app.state.session_service.start_session(SessionStartRequest(
            session_id=session_id, keeper_name="恢复主持人", scenario=make_scenario(),
            participants=[make_participant("investigator-1", "林舟")],
        ))
        codes = {role: app.state.session_role_access.code_for(session_id, role)
                 for role in ("keeper", "investigator-1")}
        saved = SessionAutosaveService(app.state.session_service).list_page(session_id).items[0]
        with app.state.session_service.repository.session_factory.begin() as db:
            db.get(SessionRecord, session_id).session_json = PRIVATE
    restarted = create_app(settings)
    with _network(restarted) as keeper, _network(restarted) as player:
        for code in (codes["investigator-1"], "f" * 64):
            assert player.get(f"/app/sessions/{session_id}/join").status_code == 200
            denied = player.post(f"/app/sessions/{session_id}/join", data={"code": code},
                                 headers={"origin": ORIGIN})
            assert denied.status_code == 403
            assert PRIVATE not in denied.text
            assert player.get(_base(session_id)).status_code == 403
        keeper.get(f"/app/sessions/{session_id}/join")
        joined = keeper.post(f"/app/sessions/{session_id}/join", data={"code": codes["keeper"]},
                             headers={"origin": ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        assert joined.headers["location"] == _base(session_id)
        page = keeper.get(joined.headers["location"])
        assert page.status_code == 200
        assert "当前会话记录暂时无法读取" in page.text
        assert PRIVATE not in page.text
        directory = keeper.get("/app/sessions")
        assert directory.status_code == 200
        assert "需要检查的存档（1）" in directory.text
        assert f'href="{_base(session_id)}"' in directory.text
        assert PRIVATE not in directory.text
        stranger_directory = player.get("/app/sessions")
        assert stranger_directory.status_code == 200
        assert session_id not in stranger_directory.text
        assert "需要检查的存档" not in stranger_directory.text
        assert keeper.get(_base(session_id), params={"selected": saved.snapshot_id}).status_code == 200
        restored = keeper.post(f"{_base(session_id)}/{saved.snapshot_id}/restore", data={
            **restore_form(keeper, session_id, 'autosave', saved.snapshot_id)[1],
            "expected_snapshot_version": 1, "restore_as_new_session_confirmed": "true",
        }, headers={"origin": ORIGIN}, follow_redirects=False)
        assert restored.status_code == 303
        assert keeper.get(restored.headers["location"]).status_code == 200
        restored_id = urlsplit(restored.headers["location"]).path.split("/")[3]
        directory = keeper.get("/app/sessions")
        assert directory.status_code == 200
        assert f"/sessions/{restored_id}/keeper" in directory.text
        assert "需要检查的存档（1）" in directory.text
        with restarted.state.session_service.repository.session_factory() as db:
            assert db.get(SessionRecord, session_id).session_json == PRIVATE


def test_directory_rejects_row_identity_mismatch_without_exposing_substituted_state(client: TestClient) -> None:
    session_id = _start(client)
    service = client.app.state.session_service
    with service.repository.session_factory.begin() as db:
        record = db.get(SessionRecord, session_id)
        payload = json.loads(record.session_json)
        payload["session_id"] = "session-substituted-identity"
        payload["scenario"]["title"] = PRIVATE
        record.session_json = json.dumps(payload, ensure_ascii=False)
    before = _all_rows(client)
    response = client.get("/app/sessions")
    assert response.status_code == 200
    assert "需要检查的存档（1）" in response.text
    assert PRIVATE not in response.text and "session-substituted-identity" not in response.text
    assert _all_rows(client) == before


def test_restore_service_cannot_overwrite_source(client: TestClient) -> None:
    session_id = _start(client)
    autosaves = SessionAutosaveService(client.app.state.session_service)
    saved = autosaves.list_page(session_id).items[0]
    before = _all_rows(client)
    with pytest.raises(ValueError, match="不能覆盖"):
        autosaves.restore(session_id, saved.snapshot_id, AutosaveRestoreRequest(
            expected_snapshot_version=1, restore_as_new_session_confirmed=True,
        ), new_session_id=session_id)
    assert _all_rows(client) == before


def test_existing_destination_is_never_overwritten(client: TestClient) -> None:
    from coc_runner.domain.errors import ConflictError

    source = _start(client)
    destination = _start(client)
    autosaves = SessionAutosaveService(client.app.state.session_service)
    saved = autosaves.list_page(source).items[0]
    before = _all_rows(client)
    with pytest.raises(ConflictError):
        autosaves.restore(source, saved.snapshot_id, AutosaveRestoreRequest(
            expected_snapshot_version=1, restore_as_new_session_confirmed=True,
        ), new_session_id=destination)
    assert _all_rows(client) == before


def test_restore_preserves_approved_rejected_and_pending_reviews_without_reapproval(client: TestClient) -> None:
    response = client.post("/sessions/start", json={
        "keeper_name": "主持人", "keeper_id": "keeper-1", "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟"),
                         make_participant("ai-1", "测试调查员", kind="ai")],
    })
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    for decision in ("approve", "reject", None):
        draft = client.post(f"/sessions/{session_id}/player-action", json={
            "actor_id": "ai-1", "action_text": f"检查纸条：{decision}",
            "structured_action": {"type": "suggest_action", "target": "desk"},
        })
        assert draft.status_code == 202
        if decision:
            reviewed = client.post(
                f"/sessions/{session_id}/draft-actions/{draft.json()['draft_action']['draft_id']}/review",
                json={"reviewer_id": "keeper-1", "decision": decision},
            )
            assert reviewed.status_code == 200
    service = client.app.state.session_service
    historical = service.snapshot_session(session_id)
    autosaves = SessionAutosaveService(service)
    saved = autosaves.list_page(session_id).items[0]
    restored = autosaves.restore(session_id, saved.snapshot_id, AutosaveRestoreRequest(
        expected_snapshot_version=saved.version, restore_as_new_session_confirmed=True,
    ), new_session_id="session-review-history-restored")
    snapshot = service.snapshot_session(restored.new_session_id)
    assert {draft["review_status"] for draft in snapshot["draft_actions"]} == {"approved", "rejected", "pending"}
    for key in ("draft_actions", "reviewed_actions", "authoritative_actions", "character_states"):
        assert snapshot[key] == historical[key]
    assert snapshot["timeline"][:-1] == historical["timeline"]
    assert service.snapshot_session(session_id) == historical


def test_preview_escapes_names_and_does_not_render_private_payload(client: TestClient) -> None:
    scenario = make_scenario()
    scenario["title"] = "<script>alert('title')</script>"
    response = client.post("/sessions/start", json={
        "keeper_name": "主持人", "scenario": scenario,
        "participants": [make_participant("investigator-1", "<img src=x onerror=oops>")],
    })
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    saved = SessionAutosaveService(client.app.state.session_service).list_page(session_id).items[0]
    preview = client.get(_base(session_id), params={"selected": saved.snapshot_id})
    assert preview.status_code == 200
    assert "&lt;script&gt;alert(&#x27;title&#x27;)&lt;/script&gt;" in preview.text
    assert "<script>alert('title')</script>" not in preview.text
    assert "<img src=x onerror=oops>" not in preview.text
    assert "snapshot_payload" not in preview.text
    assert "私人笔记" not in preview.text
