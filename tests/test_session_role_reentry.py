from __future__ import annotations

import hashlib
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStartRequest
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


SIDS = ("session-private-reentry-a", "session-private-reentry-b")
TITLE = "不向陌生浏览器展示的案件"
ROLES = ("keeper", *(f"investigator-{i}" for i in range(1, 5)))


def _seed(app) -> None:
    for sid in SIDS:
        scenario = make_scenario()
        scenario["title"] = TITLE + sid
        app.state.session_service.start_session(SessionStartRequest.model_validate({
            "session_id": sid, "keeper_name": "未公开的主持人",
            "scenario": scenario,
            "participants": [
                *(make_participant(role, f"私人姓名{i}") for i, role in enumerate(ROLES[1:])),
                make_participant("ai-1", "测试AI", kind="ai"),
            ],
        }))
        app.state.session_role_access.reserve(sid)


@pytest.fixture
def workspace(tmp_path: Path):
    path = tmp_path / "campaign.sqlite"
    settings = Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as client:
        _seed(app)
        yield app, client, path, settings


def _submit(client: TestClient, code: str, *, prepare: bool = True):
    if prepare:
        assert client.get("/app/join").status_code == 200
    return client.post("/app/join", data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def _assert_generic_failure(response, app, client: TestClient) -> None:
    assert response.status_code == 403
    assert "未能验证此角色码" in response.text
    assert TITLE not in response.text
    assert all(sid not in response.text for sid in SIDS)
    assert "私人姓名" not in response.text
    assert not any(cookie.name.startswith("coc_runner_session_role_") for cookie in client.cookies.jar)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "same-origin"


@pytest.mark.parametrize("path", ["/app/sessions", "/app/join"])
def test_fresh_browser_offers_reentry_without_disclosing_sessions(workspace, path: str) -> None:
    app, client, db, _ = workspace
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    page = client.get(path)
    assert page.status_code == 200
    assert page.headers.get("referrer-policy", "same-origin") == "same-origin"
    assert "用角色码重新入团" in page.text
    assert 'method="post" action="/app/join"' in page.text
    assert 'name="code" type="password"' in page.text
    assert "找回我的工作区" in page.text
    assert TITLE not in page.text
    assert all(sid not in page.text for sid in SIDS)
    assert all(app.state.session_role_access.code_for(sid, role) not in page.text for sid in SIDS for role in ROLES)
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


def test_empty_directory_explains_reentry_without_disclosing_any_unbound_cases(tmp_path: Path) -> None:
    path = tmp_path / "campaign.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False))
    with _network_client(app) as client:
        empty = client.get("/app/sessions")
        _seed(app)
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        unbound = client.get("/app/sessions")
        for response in (empty, unbound):
            assert response.status_code == 200
            assert "此浏览器尚未获准打开任何案件" in response.text
            assert "恢复备份或换浏览器后，可用原角色码继续" in response.text
            assert 'id="session-reentry"' in response.text
            assert "会话总数" not in response.text
            assert TITLE not in response.text
            assert all(sid not in response.text for sid in SIDS)
        assert empty.text.index('id="session-reentry"') < empty.text.index("<h2>新建与帮助</h2>")
        assert "<h2>新建与帮助</h2>" not in unbound.text
        code = app.state.session_role_access.code_for(SIDS[0], "investigator-1")
        assert _submit(client, code, prepare=False).status_code == 303
        joined = client.get("/app/sessions")
        assert "会话总数" in joined.text
        assert f"/app/sessions/{SIDS[0]}/investigator/investigator-1" in joined.text
        assert SIDS[1] not in joined.text
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("sid", SIDS)
@pytest.mark.parametrize("role", ROLES)
def test_reentry_grants_only_existing_role_and_does_not_write_db(workspace, sid: str, role: str) -> None:
    app, client, db, _ = workspace
    code = app.state.session_role_access.code_for(sid, role)
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    response = _submit(client, code)
    assert response.status_code == 303
    destination = f"/app/sessions/{sid}/" + ("keeper" if role == "keeper" else f"investigator/{role}")
    assert response.headers["location"] == destination
    assert code not in response.text + response.headers["location"]
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert client.get(destination).status_code == 200
    assert client.get(f"/app/sessions/{SIDS[1 - SIDS.index(sid)]}/keeper").status_code == 403
    if role != "keeper":
        assert client.get(f"/app/sessions/{sid}/keeper").status_code == 403
        assert client.get(f"/app/sessions/{sid}/access").status_code == 403
        assert client.get(f"/app/sessions/{sid}/investigator/investigator-{2 if role == 'investigator-1' else 1}").status_code == 403
    directory = client.get("/app/sessions")
    assert destination in directory.text
    assert SIDS[1 - SIDS.index(sid)] not in directory.text
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("code", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64, "中" * 64, '<script>alert(1)</script>'])
def test_malformed_code_is_rejected_before_loading_any_session(workspace, monkeypatch, code: str) -> None:
    app, client, _, _ = workspace
    def forbidden_lookup(*_args):
        raise AssertionError("Malformed credentials must not enumerate snapshots")
    monkeypatch.setattr(app.state.session_service, "snapshot_session", forbidden_lookup)
    monkeypatch.setattr(app.state.session_role_access._repository, "list_reentry_credentials", forbidden_lookup)
    _assert_generic_failure(_submit(client, code), app, client)


@pytest.mark.parametrize("role", ["missing-role", "ai-1"])
def test_unknown_or_ai_credential_cannot_join(workspace, role: str) -> None:
    app, client, _, _ = workspace
    code = app.state.session_role_access.code_for(SIDS[0], role)
    _assert_generic_failure(_submit(client, code), app, client)


def test_wrong_code_get_parameter_and_oversize_suffix_do_not_grant_or_echo(workspace) -> None:
    app, client, _, _ = workspace
    code = app.state.session_role_access.code_for(SIDS[0], "keeper")
    page = client.get("/app/join", params={"code": code})
    assert page.status_code == 200 and code not in page.text
    assert client.get(f"/app/sessions/{SIDS[0]}/keeper").status_code == 403
    for value in ("0" * 64, code + " " * 200 + "suffix"):
        response = _submit(client, value)
        _assert_generic_failure(response, app, client)
        assert code not in response.text


@pytest.mark.parametrize("origin", [None, "null", "http://127.0.0.1:8766", "http://localhost:8765", "https://example.invalid"])
def test_reentry_keeps_same_origin_proof_required(workspace, origin: str | None) -> None:
    app, client, _, _ = workspace
    assert client.get("/app/join").status_code == 200
    code = app.state.session_role_access.code_for(SIDS[0], "keeper")
    response = client.post("/app/join", data={"code": code}, headers={"origin": origin} if origin else {}, follow_redirects=False)
    assert response.status_code == 403
    assert not any(cookie.name.startswith("coc_runner_session_role_") for cookie in client.cookies.jar)


def test_post_without_initial_local_page_is_rejected(workspace) -> None:
    app, client, _, _ = workspace
    code = app.state.session_role_access.code_for(SIDS[0], "keeper")
    assert _submit(client, code, prepare=False).status_code == 403


def test_directory_form_works_without_visiting_separate_join_page(workspace) -> None:
    app, client, _, _ = workspace
    assert client.get("/app/sessions").status_code == 200
    code = app.state.session_role_access.code_for(SIDS[1], "investigator-3")
    response = client.post("/app/join", data={"code": " \n" + code + "\r\n", "session_id": SIDS[0], "role": "keeper", "next": "https://example.invalid"},
                           headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/app/sessions/{SIDS[1]}/investigator/investigator-3"


def test_empty_store_and_orphan_reservation_do_not_create_or_recover_a_session(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'empty.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as client:
        _assert_generic_failure(_submit(client, "0" * 64), app, client)
        app.state.session_role_access.reserve("orphan")
        code = app.state.session_role_access.code_for("orphan", "keeper")
        _assert_generic_failure(_submit(client, code), app, client)
        assert app.state.session_service.list_session_ids() == []


def test_reentry_preserves_other_joined_session_cookie_and_never_logs_code(workspace, caplog) -> None:
    app, client, _, _ = workspace
    access = app.state.session_role_access
    first_code = access.code_for(SIDS[0], "keeper")
    second_code = access.code_for(SIDS[1], "investigator-2")
    assert _submit(client, first_code).status_code == 303
    key = session_role_cookie_name(SIDS[0], namespace=app.state.local_cookie_namespace)
    original_cookie = client.cookies.get(key)
    assert _submit(client, second_code).status_code == 303
    assert client.cookies.get(key) == original_cookie
    assert client.get(f"/app/sessions/{SIDS[0]}/keeper").status_code == 200
    assert first_code not in caplog.text and second_code not in caplog.text


def test_rotation_invalidates_saved_code_without_resetting_permissions(workspace) -> None:
    app, client, _, _ = workspace
    access = app.state.session_role_access
    old = access.code_for(SIDS[0], "investigator-1")
    current = access.rotate_code(SIDS[0], "investigator-1", old)
    _assert_generic_failure(_submit(client, old), app, client)
    assert _submit(client, current).status_code == 303
    assert access.verify_code(SIDS[0], "investigator-1", current)


@pytest.mark.parametrize("same_session", [False, True])
def test_ambiguous_match_fails_closed(workspace, monkeypatch, same_session: bool) -> None:
    app, client, _, _ = workspace
    access = app.state.session_role_access

    def simulated_code(_secret: bytes, sid: str, role: str) -> str:
        collision = sid == SIDS[0] and role in ("keeper", "investigator-1") if same_session else role == "keeper"
        return ("a" if collision else "b") * 64

    monkeypatch.setattr(access, "_code", simulated_code)
    _assert_generic_failure(_submit(client, "a" * 64), app, client)


def test_code_revoked_between_location_and_cookie_issue_is_not_renewed_or_disclosed(workspace, monkeypatch) -> None:
    app, client, _, _ = workspace
    access = app.state.session_role_access
    code = access.code_for(SIDS[0], "keeper")
    original = access.find_join_session
    def revoke_after_find(value):
        sid = original(value)
        access.rotate_code(SIDS[0], "keeper", code)
        return sid
    monkeypatch.setattr(access, "find_join_session", revoke_after_find)
    _assert_generic_failure(_submit(client, code), app, client)


@pytest.mark.parametrize("role", ["keeper", "investigator-1"])
@pytest.mark.parametrize("save", [
    '{"invalid":true}', '{invalid json', '{"participants":["not an actor",{}]}',
    '{"participants":[{"kind":"human","actor_id":"investigator-1"}]}',
])
def test_unreadable_target_allows_only_keeper_existing_autosave_recovery(workspace, role: str, save: str) -> None:
    app, client, path, _ = workspace
    code = app.state.session_role_access.code_for(SIDS[0], role)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE sessions SET session_json=? WHERE session_id=?", (save, SIDS[0]))
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    response = _submit(client, code)
    if role == "keeper":
        assert response.status_code == 303
        assert response.headers["location"] == f"/app/sessions/{SIDS[0]}/keeper/autosaves"
        assert client.get(response.headers["location"]).status_code == 200
    else:
        _assert_generic_failure(response, app, client)
    other = app.state.session_role_access.code_for(SIDS[1], "investigator-1")
    assert _submit(client, other).status_code == 303
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("role", ["keeper", "investigator-4", "invalid"])
def test_global_reentry_loads_only_a_matching_session_payload(workspace, monkeypatch, role: str) -> None:
    app, client, path, _ = workspace
    service = app.state.session_service
    read = service.repository.get
    calls = []

    def tracked(session_id: str):
        calls.append(session_id)
        return read(session_id)

    monkeypatch.setattr(service.repository, "get", tracked)
    access = app.state.session_role_access
    code = "b" * 64 if role == "invalid" else access.code_for(SIDS[1], role)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    response = _submit(client, code)
    assert response.status_code == (403 if role == "invalid" else 303)
    assert calls == ([] if role == "invalid" else [SIDS[1]])
    assert TITLE not in response.text
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("role", ["keeper", "investigator-4"])
def test_saved_code_survives_restart_and_moved_folder_without_old_cookies(workspace, tmp_path: Path, role: str) -> None:
    app, _, path, _ = workspace
    code = app.state.session_role_access.code_for(SIDS[0], role)
    moved = tmp_path / "moved" / "campaign.sqlite"
    moved.parent.mkdir()
    shutil.copy2(path, moved)
    resumed = create_app(Settings(db_url=f"sqlite:///{moved.as_posix()}", local_llm_enabled=False))
    assert app.state.local_cookie_namespace != resumed.state.local_cookie_namespace
    before = hashlib.sha256(moved.read_bytes()).hexdigest()
    with TestClient(resumed, base_url="http://127.0.0.1:8988", client=("127.0.0.1", 42001)) as fresh:
        assert TITLE not in fresh.get("/app/sessions").text
        response = fresh.post("/app/join", data={"code": code}, headers={"origin": "http://127.0.0.1:8988"}, follow_redirects=False)
        assert response.status_code == 303
        assert fresh.get(response.headers["location"]).status_code == 200
        key = session_role_cookie_name(SIDS[0], namespace=resumed.state.local_cookie_namespace)
        assert fresh.cookies.get(key).startswith(role + ".")
    assert hashlib.sha256(moved.read_bytes()).hexdigest() == before
