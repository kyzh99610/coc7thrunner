from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import (
    local_context_cookie_name,
    LocalWebTrustBoundaryMiddleware,
    local_trust_proof_cookie_name,
    local_trust_scope_for_path,
)
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


LOCAL_ORIGIN = "http://127.0.0.1:8765"


def _build_boundary_app(*, secret: bytes, cookie_namespace: str | None = None) -> FastAPI:
    app = FastAPI()
    app.state.mutations = []
    app.add_middleware(LocalWebTrustBoundaryMiddleware, signing_secret=secret, cookie_namespace=cookie_namespace)

    @app.get("/app/setup", response_class=HTMLResponse)
    def setup_page() -> str:
        return "<h1>本地建局</h1>"

    @app.post("/app/setup", response_class=JSONResponse)
    def setup_write() -> dict[str, bool]:
        app.state.mutations.append("setup")
        return {"created": True}

    @app.get("/app/sessions/{session_id}/keeper", response_class=HTMLResponse)
    def session_page(session_id: str) -> str:
        return f"<h1>{session_id}</h1>"

    @app.post("/app/sessions/{session_id}/keeper/write", response_class=JSONResponse)
    def session_write(session_id: str) -> dict[str, str]:
        app.state.mutations.append(session_id)
        return {"session_id": session_id}

    return app


def _network_client(app: FastAPI) -> TestClient:
    return TestClient(
        app,
        base_url=LOCAL_ORIGIN,
        client=("127.0.0.1", 42000),
    )


def _copy_cookies(source: TestClient, target: TestClient) -> None:
    for cookie in source.cookies.jar:
        target.cookies.set(cookie.name, cookie.value)


def test_explicit_setup_paths_take_precedence_over_session_route_matching() -> None:
    assert local_trust_scope_for_path("/app/setup").value == "setup"
    assert local_trust_scope_for_path("/playtest/sessions/create").value == "setup"
    assert local_trust_scope_for_path("/sessions/start").value == "setup"
    assert (
        local_trust_scope_for_path("/sessions/session-a/player-action").value
        == "session:session-a"
    )


def test_real_network_mutation_requires_loopback_same_origin_and_capability() -> None:
    app = _build_boundary_app(secret=b"a" * 32)
    with _network_client(app) as client:
        no_capability = client.post(
            "/app/setup",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert no_capability.status_code == 403
        assert app.state.mutations == []

        page = client.get("/app/setup")
        assert page.status_code == 200
        assert client.cookies.get(local_context_cookie_name(origin=LOCAL_ORIGIN))
        assert client.cookies.get(
            local_trust_proof_cookie_name(local_trust_scope_for_path("/app/setup"), origin=LOCAL_ORIGIN)
        )
        set_cookie = page.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie
        assert "SameSite=strict" in set_cookie

        no_origin = client.post("/app/setup")
        assert no_origin.status_code == 403
        assert app.state.mutations == []

        foreign_origin = client.post(
            "/app/setup",
            headers={"origin": "http://attacker.invalid"},
        )
        assert foreign_origin.status_code == 403
        assert app.state.mutations == []

        valid = client.post(
            "/app/setup",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert valid.status_code == 200
        assert app.state.mutations == ["setup"]


def test_referer_fallback_is_exact_origin_and_host_spoofing_is_rejected() -> None:
    app = _build_boundary_app(secret=b"b" * 32)
    with _network_client(app) as client:
        assert client.get("/app/setup").status_code == 200
        valid_referer = client.post(
            "/app/setup",
            headers={"referer": f"{LOCAL_ORIGIN}/app/setup"},
        )
        assert valid_referer.status_code == 200

        wrong_scheme = client.post(
            "/app/setup",
            headers={"origin": "https://127.0.0.1:8765"},
        )
        assert wrong_scheme.status_code == 403

        opaque_origin = client.post(
            "/app/setup",
            headers={"origin": "null"},
        )
        assert opaque_origin.status_code == 403

        spoofed_host = client.get(
            "/app/setup",
            headers={"host": "attacker.invalid"},
        )
        assert spoofed_host.status_code == 403
        assert "受信任的本机地址" in spoofed_host.text

        disguised_test_host = client.get(
            "/app/setup",
            headers={"host": "testserver"},
        )
        assert disguised_test_host.status_code == 403


def test_capability_is_session_scoped_tamper_evident_and_process_local() -> None:
    first_app = _build_boundary_app(secret=b"c" * 32)
    with _network_client(first_app) as first_client:
        assert first_client.get("/app/sessions/session-a/keeper").status_code == 200
        wrong_session = first_client.post(
            "/app/sessions/session-b/keeper/write",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert wrong_session.status_code == 403
        assert first_app.state.mutations == []

        valid_session = first_client.post(
            "/app/sessions/session-a/keeper/write",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert valid_session.status_code == 200
        assert first_app.state.mutations == ["session-a"]

        setup_with_session_capability = first_client.post(
            "/app/setup",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert setup_with_session_capability.status_code == 403
        assert first_app.state.mutations == ["session-a"]

        restarted_app = _build_boundary_app(secret=b"d" * 32)
        with _network_client(restarted_app) as restarted_client:
            _copy_cookies(first_client, restarted_client)
            stale_after_restart = restarted_client.post(
                "/app/sessions/session-a/keeper/write",
                headers={"origin": LOCAL_ORIGIN},
            )
            assert stale_after_restart.status_code == 403
            assert restarted_app.state.mutations == []

        tampered_app = _build_boundary_app(secret=b"c" * 32)
        with _network_client(tampered_app) as tampered_client:
            _copy_cookies(first_client, tampered_client)
            tampered_client.cookies.set(local_context_cookie_name(origin=LOCAL_ORIGIN), "tampered.invalid")
            tampered = tampered_client.post(
                "/app/sessions/session-a/keeper/write",
                headers={"origin": LOCAL_ORIGIN},
            )
            assert tampered.status_code == 403
            assert tampered_app.state.mutations == []


def test_integrated_web_setup_rejects_csrf_without_mutating_dev_db(tmp_path: Path) -> None:
    db_path = tmp_path / "local-trust-web.db"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}"))
    with _network_client(app) as client:
        payload = {
            "keeper_name": "本地 Keeper",
            "playtest_group": "local-trust-test",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "本地调查员",
        }
        rejected = client.post(
            "/app/setup",
            data=payload,
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert rejected.status_code == 403
        assert app.state.session_service.list_sessions() == []

        setup_page = client.get("/app/setup")
        assert setup_page.status_code == 200
        accepted = client.post(
            "/app/setup",
            data=payload,
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert accepted.status_code == 303
        assert accepted.headers["location"].startswith("/app/sessions/session-")
        assert len(app.state.session_service.list_sessions()) == 1
        for cookie in client.cookies.jar:
            assert cookie.value not in accepted.text
            assert cookie.value not in accepted.headers["location"]


def test_integrated_json_api_requires_setup_capability_and_same_origin(tmp_path: Path) -> None:
    db_path = tmp_path / "local-trust-api.db"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}"))
    body = {
        "session_id": "session-local-trust-api",
        "keeper_name": "API Keeper",
        "language_preference": "zh-CN",
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟")],
    }
    with _network_client(app) as client:
        rejected = client.post(
            "/sessions/start",
            json=body,
            headers={"origin": LOCAL_ORIGIN},
        )
        assert rejected.status_code == 403

        capability_probe = client.get("/app/setup")
        assert capability_probe.status_code == 200

        session_write_without_session_capability = client.post(
            "/sessions/unrelated-session/player-action",
            json={
                "actor_id": "investigator-1",
                "action_text": "不应执行。",
                "expected_state_version": 1,
            },
            headers={"origin": LOCAL_ORIGIN},
        )
        assert session_write_without_session_capability.status_code == 403

        accepted = client.post(
            "/sessions/start",
            json=body,
            headers={"origin": LOCAL_ORIGIN},
        )
        assert accepted.status_code == 201
        assert accepted.json()["session_id"] == "session-local-trust-api"

        state_page = client.get(
            "/sessions/session-local-trust-api/state",
            params={"viewer_role": "keeper"},
        )
        assert state_page.status_code == 200
        action = {
            "actor_id": "investigator-1",
            "action_text": "我检查门锁。",
            "expected_state_version": 1,
        }
        first_write = client.post(
            "/sessions/session-local-trust-api/player-action",
            json=action,
            headers={"origin": LOCAL_ORIGIN},
        )
        assert first_write.status_code == 202
        stale_replay = client.post(
            "/sessions/session-local-trust-api/player-action",
            json=action,
            headers={"origin": LOCAL_ORIGIN},
        )
        assert stale_replay.status_code == 409

        snapshot = app.state.session_service.snapshot_session(
            "session-local-trust-api"
        )
        assert snapshot["state_version"] == 2
        assert len(snapshot["authoritative_actions"]) == 1


def test_default_in_process_testclient_compatibility_is_narrowly_scoped() -> None:
    app = _build_boundary_app(secret=b"e" * 32)
    with TestClient(app) as client:
        response = client.post("/app/setup")
        assert response.status_code == 200
        assert app.state.mutations == ["setup"]
