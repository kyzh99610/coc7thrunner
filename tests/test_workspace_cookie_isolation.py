from __future__ import annotations

from contextlib import ExitStack
from http.cookiejar import CookieJar
from pathlib import Path
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import (
    local_context_cookie_name,
    local_trust_proof_cookie_name,
    session_role_cookie_name,
    workspace_cookie_namespace,
)
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStartRequest, UpdateSessionLifecycleRequest
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_local_web_trust_boundary import _build_boundary_app


ORIGINS = ("http://127.0.0.1:8981", "http://127.0.0.1:8982")
SID = "session-workspace-cookie"
KEEPER_PATH = f"/app/sessions/{SID}/keeper"
INVESTIGATOR_PATH = f"/app/sessions/{SID}/investigator/investigator-1"
JOIN_PATH = f"/app/sessions/{SID}/join"


def _app(path: Path) -> FastAPI:
    return create_app(Settings(
        db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False,
    ))


def _peer(stack: ExitStack, app: FastAPI, origin: str, jar: CookieJar) -> TestClient:
    peer = stack.enter_context(TestClient(
        app, base_url=origin, client=("127.0.0.1", 44000), follow_redirects=False,
    ))
    # Cookies are host-, not port-scoped in an actual browser.
    peer.cookies.jar = jar
    return peer


def _seed(app: FastAPI) -> None:
    if app.state.session_service.repository.get(SID) is not None:
        return
    app.state.session_service.start_session(SessionStartRequest.model_validate({
        "session_id": SID,
        "keeper_name": "隔离工作区主持人",
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟")],
    }))
    app.state.session_role_access.reserve(SID)
    app.state.session_service.update_keeper_session_lifecycle(
        SID, UpdateSessionLifecycleRequest(
            operator_id="keeper-1", expected_state_version=1, target_status="active",
        ),
    )


def _join(peer: TestClient, app: FastAPI, role: str) -> None:
    assert peer.get(JOIN_PATH).status_code == 200
    response = peer.post(
        JOIN_PATH,
        data={"code": app.state.session_role_access.code_for(SID, role)},
        headers={"origin": str(peer.base_url).rstrip("/")},
    )
    assert response.status_code == 303


def _logout(peer: TestClient, role: str) -> None:
    page = peer.get(JOIN_PATH)
    marker = re.search(r'name="login_marker" value="([0-9a-f]{64})"', page.text)
    assert marker is not None
    response = peer.post(
        JOIN_PATH,
        data={"intent": "logout", "expected_role": role, "login_marker": marker.group(1)},
        headers={"origin": str(peer.base_url).rstrip("/")},
    )
    assert response.status_code == 303


def _role_key(app: FastAPI) -> str:
    return session_role_cookie_name(SID, namespace=app.state.local_cookie_namespace)


def _set_cookie(peer: TestClient, name: str, value: str) -> None:
    peer.cookies.set(name, value, domain="127.0.0.1", path="/")


def test_second_local_origin_does_not_invalidate_first_workspaces_unsubmitted_form() -> None:
    apps = [_build_boundary_app(secret=secret * 32) for secret in (b"a", b"b")]
    with ExitStack() as stack:
        jar = CookieJar()
        a, b = [_peer(stack, app, origin, jar) for app, origin in zip(apps, ORIGINS, strict=True)]
        assert a.get("/app/setup").status_code == 200
        assert b.get("/app/setup").status_code == 200
        assert a.post("/app/setup", headers={"origin": ORIGINS[0]}).status_code == 200
        assert b.post("/app/setup", headers={"origin": ORIGINS[1]}).status_code == 200
        assert apps[0].state.mutations == ["setup"]
        assert apps[1].state.mutations == ["setup"]


@pytest.mark.parametrize("change", ["origin", "workspace"])
def test_renaming_capability_cookies_cannot_transfer_a_valid_proof(change: str) -> None:
    origins = ORIGINS if change == "origin" else (ORIGINS[0], ORIGINS[0])
    namespaces = ("one", "one") if change == "origin" else ("one", "two")
    apps = [_build_boundary_app(secret=b"a" * 32, cookie_namespace=ns) for ns in namespaces]
    with ExitStack() as stack:
        a = _peer(stack, apps[0], origins[0], CookieJar())
        b = _peer(stack, apps[1], origins[1], CookieJar())
        assert a.get("/app/setup").status_code == 200
        for name_builder in (
            local_context_cookie_name,
            lambda **kwargs: local_trust_proof_cookie_name("setup", **kwargs),
        ):
            source_name = name_builder(origin=origins[0], namespace=namespaces[0])
            target_name = name_builder(origin=origins[1], namespace=namespaces[1])
            _set_cookie(b, target_name, a.cookies.get(source_name))
        assert b.post("/app/setup", headers={"origin": origins[1]}).status_code == 403
        assert apps[1].state.mutations == []
        assert b.get("/app/setup").status_code == 200
        assert b.post("/app/setup", headers={"origin": origins[1]}).status_code == 200
        assert a.post("/app/setup", headers={"origin": origins[0]}).status_code == 200


def test_same_session_id_in_two_databases_keeps_roles_and_mutations_separate(tmp_path: Path) -> None:
    apps = [_app(tmp_path / f"work-{i}.sqlite") for i in range(2)]
    with ExitStack() as stack:
        jar = CookieJar()
        a, b = [_peer(stack, app, origin, jar) for app, origin in zip(apps, ORIGINS, strict=True)]
        for app in apps:
            _seed(app)
        _join(a, apps[0], "keeper")
        _join(b, apps[1], "investigator-1")
        assert a.get(KEEPER_PATH).status_code == 200
        assert b.get(INVESTIGATOR_PATH).status_code == 200
        assert b.get(KEEPER_PATH).status_code == 403
        before = apps[1].state.session_service.snapshot_session(SID)
        response = a.post(
            KEEPER_PATH + "/lifecycle",
            data={"operator_id": "keeper-1", "expected_state_version": 2, "target_status": "paused"},
            headers={"origin": ORIGINS[0]},
        )
        assert response.status_code == 303
        assert apps[0].state.session_service.snapshot_session(SID)["status"] == "paused"
        assert apps[1].state.session_service.snapshot_session(SID) == before
        assert _role_key(apps[0]) != _role_key(apps[1])


def test_logout_preserves_other_workspaces_scoped_and_legacy_roles(tmp_path: Path) -> None:
    apps = [_app(tmp_path / f"logout-{i}.sqlite") for i in range(2)]
    with ExitStack() as stack:
        jar = CookieJar()
        a, b = [_peer(stack, app, origin, jar) for app, origin in zip(apps, ORIGINS, strict=True)]
        for app in apps:
            _seed(app)
        _join(a, apps[0], "keeper")
        _join(b, apps[1], "investigator-1")
        legacy = "investigator-1." + apps[1].state.session_role_access.code_for(SID, "investigator-1")
        _set_cookie(b, session_role_cookie_name(SID), legacy)
        _logout(a, "keeper")
        assert a.get(KEEPER_PATH).status_code == 403
        assert b.get(INVESTIGATOR_PATH).status_code == 200
        assert b.cookies.get(session_role_cookie_name(SID)) == legacy


def test_same_database_keeps_role_on_another_port_and_after_restart(tmp_path: Path) -> None:
    path = tmp_path / "persistent.sqlite"
    jar = CookieJar()
    first = _app(path)
    with ExitStack() as stack:
        a = _peer(stack, first, ORIGINS[0], jar)
        _seed(first)
        _join(a, first, "investigator-1")
    second = _app(path)
    with ExitStack() as stack:
        b = _peer(stack, second, ORIGINS[1], jar)
        assert b.get(INVESTIGATOR_PATH).status_code == 200
        assert _role_key(first) == _role_key(second)
        response = b.post(
            INVESTIGATOR_PATH + "/action",
            data={"action_text": "重启后继续核对公开登记。", "expected_state_version": 2},
            headers={"origin": ORIGINS[1]},
        )
        assert response.status_code == 303
        assert second.state.session_service.snapshot_session(SID)["state_version"] == 3


@pytest.mark.parametrize("role", ["keeper", "investigator-1"])
def test_valid_legacy_role_migrates_on_read_without_mutating_gameplay(tmp_path: Path, role: str) -> None:
    app = _app(tmp_path / "legacy.sqlite")
    with ExitStack() as stack:
        peer = _peer(stack, app, ORIGINS[0], CookieJar())
        _seed(app)
        code = app.state.session_role_access.code_for(SID, role)
        old_key = session_role_cookie_name(SID)
        _set_cookie(peer, old_key, f"{role}.{code}")
        before = app.state.session_service.snapshot_session(SID)
        path = KEEPER_PATH if role == "keeper" else INVESTIGATOR_PATH
        assert peer.get(path).status_code == 200
        assert peer.cookies.get(_role_key(app)) == f"{role}.{code}"
        assert app.state.session_service.snapshot_session(SID) == before
        _logout(peer, role)
        assert peer.cookies.get(_role_key(app)) is None
        assert peer.cookies.get(old_key) is None
        assert peer.get(path).status_code == 403


@pytest.mark.parametrize("bad", ["", "tampered.invalid", "keeper." + "0" * 64])
def test_invalid_scoped_cookie_never_falls_back_to_valid_legacy_role(tmp_path: Path, bad: str) -> None:
    app = _app(tmp_path / "bad-role.sqlite")
    with ExitStack() as stack:
        peer = _peer(stack, app, ORIGINS[0], CookieJar())
        _seed(app)
        code = app.state.session_role_access.code_for(SID, "keeper")
        _set_cookie(peer, session_role_cookie_name(SID), f"keeper.{code}")
        _set_cookie(peer, _role_key(app), bad)
        assert peer.get(KEEPER_PATH).status_code == 403


@pytest.mark.parametrize("during_request", [False, True])
def test_revoked_legacy_credential_is_never_migrated_or_replaced_with_current_code(
    tmp_path: Path, during_request: bool,
) -> None:
    app = _app(tmp_path / "revoked.sqlite")

    @app.get(f"{KEEPER_PATH}/qa-rotation")
    def rotate_during_render() -> dict[str, bool]:
        access = app.state.session_role_access
        access.rotate_code(SID, "keeper", access.code_for(SID, "keeper"))
        return {"rotated": True}

    with ExitStack() as stack:
        peer = _peer(stack, app, ORIGINS[0], CookieJar())
        _seed(app)
        access = app.state.session_role_access
        old_code = access.code_for(SID, "keeper")
        _set_cookie(peer, session_role_cookie_name(SID), f"keeper.{old_code}")
        if during_request:
            assert peer.get(KEEPER_PATH + "/qa-rotation").status_code == 200
        else:
            access.rotate_code(SID, "keeper", old_code)
        assert peer.get(KEEPER_PATH).status_code == 403
        assert peer.cookies.get(_role_key(app)) is None
        assert old_code != access.code_for(SID, "keeper")


@pytest.mark.parametrize("host", ["127.0.0.1:invalid", "127.0.0.1:99999", "user@127.0.0.1:8981"])
def test_invalid_authority_does_not_mint_any_capability(host: str) -> None:
    with TestClient(
        _build_boundary_app(secret=b"a" * 32), base_url=ORIGINS[0],
        client=("127.0.0.1", 44000),
    ) as peer:
        response = peer.get("/app/setup", headers={"host": host})
        assert response.status_code == 403
        assert "set-cookie" not in response.headers


@pytest.mark.parametrize("origin", ["http://127.0.0.1", "http://[::1]:8981"])
def test_default_port_and_ipv6_capabilities_use_the_canonical_local_origin(origin: str) -> None:
    app = _build_boundary_app(secret=b"a" * 32)
    # This Starlette test transport cannot split an IPv6 netloc; ASGI uses Host.
    headers = {"host": origin.removeprefix("http://")}
    with TestClient(
        app, base_url="http://127.0.0.1", headers=headers, client=("127.0.0.1", 44000),
    ) as peer:
        assert peer.get("/app/setup").status_code == 200
        canonical = origin if origin.endswith(":8981") else origin + ":80"
        assert peer.cookies.get(local_context_cookie_name(origin=canonical))
        assert peer.post("/app/setup", headers={"origin": origin}).status_code == 200


def test_workspace_identity_is_canonical_and_does_not_expose_database_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    first = workspace_cookie_namespace("sqlite:///workspace.sqlite")
    assert first == workspace_cookie_namespace(f"sqlite:///{(tmp_path / 'workspace.sqlite').as_posix()}")
    assert first != workspace_cookie_namespace("sqlite:///other.sqlite")
    assert re.fullmatch("[0-9a-f]{24}", first)
    assert "workspace.sqlite" not in first
    assert workspace_cookie_namespace("sqlite:///:memory:") != workspace_cookie_namespace("sqlite:///:memory:")
