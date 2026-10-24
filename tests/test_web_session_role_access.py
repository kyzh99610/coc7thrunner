from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStartRequest
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.restore_helpers import restore_form


LOCAL_ORIGIN = "http://127.0.0.1:8765"


def _network_client(app) -> TestClient:
    return TestClient(app, base_url=LOCAL_ORIGIN, client=("127.0.0.1", 42000))


def _setup_payload() -> dict[str, str]:
    return {
        "start_request_id": "a" * 32,
        "keeper_name": "本地主持人",
        "playtest_group": "private-group",
        "scenario_template": "whispering_guesthouse",
        "investigator_1_name": "林舟",
        "investigator_2_name": "周岚",
    }


def _copy_cookies(source: TestClient, target: TestClient) -> None:
    for cookie in source.cookies.jar:
        target.cookies.set(cookie.name, cookie.value)


def _seed_legacy_session(app, session_id: str) -> None:
    app.state.session_service.start_session(
        SessionStartRequest.model_validate(
            {
                "session_id": session_id,
                "keeper_name": "旧团主持人",
                "scenario": make_scenario(),
                "participants": [make_participant("investigator-1", "林舟")],
            }
        )
    )


def test_legacy_session_can_create_independent_protected_copy(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy-copy.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    legacy_id = "session-legacy-copy"
    with _network_client(app) as keeper, _network_client(app) as stranger:
        _seed_legacy_session(app, legacy_id)
        original = app.state.session_service.snapshot_session(legacy_id)
        page = keeper.get(f"/app/sessions/{legacy_id}/access")
        assert page.status_code == 200
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["referrer-policy"] == "same-origin"
        assert "旧团尚未启用角色隔离" in page.text
        assert "原团仍保留且不受角色码保护" in page.text
        assert "创建受保护副本" in page.text
        assert 'class="checkbox-line"' in page.text

        unconfirmed = keeper.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert unconfirmed.status_code == 400
        assert len(app.state.session_service.list_sessions()) == 1

        copied = keeper.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert copied.status_code == 303
        new_id = copied.headers["location"].split("/")[3]
        assert new_id != legacy_id
        assert app.state.session_role_access.is_protected(new_id)
        assert not app.state.session_role_access.is_protected(legacy_id)
        assert keeper.cookies.get(session_role_cookie_name(new_id, namespace=app.state.local_cookie_namespace))
        assert stranger.get(f"/app/sessions/{new_id}/keeper").status_code == 403
        assert stranger.get(f"/app/sessions/{legacy_id}/keeper").status_code == 200
        new_page = keeper.get(copied.headers["location"])
        assert new_page.status_code == 200
        assert new_page.headers["referrer-policy"] == "same-origin"
        assert "已创建受保护副本" in new_page.text
        assert "旧链接仍可被本机其他浏览器访问" in new_page.text
        player_code_match = re.search(
            r'<code class="role-code" data-actor-id="investigator-1">([0-9a-f]{64})</code>',
            new_page.text,
        )
        assert player_code_match is not None
        assert stranger.get(f"/app/sessions/{new_id}/join").status_code == 200
        joined = stranger.post(
            f"/app/sessions/{new_id}/join",
            data={"code": player_code_match.group(1)},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert joined.status_code == 303
        assert stranger.get(f"/app/sessions/{new_id}/investigator/investigator-1").status_code == 200
        assert stranger.get(f"/app/sessions/{new_id}/keeper").status_code == 403
        new_snapshot = app.state.session_service.snapshot_session(new_id)
        assert new_snapshot["keeper_name"] == original["keeper_name"]
        assert new_snapshot["participants"] == original["participants"]
        assert new_snapshot["scenario"] == original["scenario"]
        assert app.state.session_service.snapshot_session(legacy_id) == original

        repeated = keeper.post(
            f"/app/sessions/{new_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert repeated.status_code == 303
        assert len(app.state.session_service.list_sessions()) == 2


def test_legacy_copy_requires_keeper_if_protected_session_exists(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy-copy-gate.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    legacy_id = "session-legacy-gated-copy"
    with _network_client(app) as keeper, _network_client(app) as stranger, _network_client(app) as player:
        _seed_legacy_session(app, legacy_id)
        assert keeper.get("/app/setup").status_code == 200
        protected = keeper.post(
            "/app/setup",
            data=_setup_payload(),
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert protected.status_code == 303
        protected_id = protected.headers["location"].removeprefix("/app/sessions/")
        protected_access = keeper.get(f"/app/sessions/{protected_id}/access")
        player_code_match = re.search(
            r'<code class="role-code" data-actor-id="investigator-1">([0-9a-f]{64})</code>',
            protected_access.text,
        )
        assert player_code_match is not None
        assert player.get(f"/app/sessions/{protected_id}/join").status_code == 200
        assert player.post(
            f"/app/sessions/{protected_id}/join",
            data={"code": player_code_match.group(1)},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        ).status_code == 303
        blocked_page = stranger.get(f"/app/sessions/{legacy_id}/access")
        assert blocked_page.status_code == 200
        assert "请先在此浏览器用那个团的主持人恢复码加入" in blocked_page.text
        assert "创建受保护副本</button>" not in blocked_page.text
        blocked = stranger.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert blocked.status_code == 403
        assert player.get(f"/app/sessions/{legacy_id}/access").status_code == 200
        assert player.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
        ).status_code == 403
        assert len(app.state.session_service.list_sessions()) == 2

        assert keeper.get(f"/app/sessions/{legacy_id}/access").status_code == 200
        copied = keeper.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert copied.status_code == 303
        assert len(app.state.session_service.list_sessions()) == 3


def test_legacy_copy_does_not_expose_import_errors(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "legacy-copy-error.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    legacy_id = "session-legacy-copy-error"
    with _network_client(app) as keeper:
        _seed_legacy_session(app, legacy_id)
        original = app.state.session_service.snapshot_session(legacy_id)
        assert keeper.get(f"/app/sessions/{legacy_id}/access").status_code == 200

        def fail_import(*_args, **_kwargs):
            raise ValueError("private_notes: should not be shown")

        monkeypatch.setattr(app.state.session_service, "import_session", fail_import)
        failed = keeper.post(
            f"/app/sessions/{legacy_id}/access/protected-copy",
            data={"copy_confirmed": "true"},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert failed.status_code == 400
        assert "无法复制此旧团；原团保持不变" in failed.text
        assert "private_notes" not in failed.text
        assert app.state.session_service.snapshot_session(legacy_id) == original
        assert len(app.state.session_service.list_sessions()) == 1


def test_new_web_session_is_role_scoped_across_browsers_and_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "role-access.sqlite"
    settings = Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as keeper, _network_client(app) as stranger, _network_client(app) as player:
        assert keeper.get("/app/setup").status_code == 200
        assert stranger.get("/app/setup").status_code == 200
        created = keeper.post(
            "/app/setup",
            data=_setup_payload(),
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert created.status_code == 303
        session_id = created.headers["location"].removeprefix("/app/sessions/")
        role_cookie = session_role_cookie_name(session_id, namespace=app.state.local_cookie_namespace)
        assert keeper.cookies.get(role_cookie)
        assert stranger.get(f"/app/sessions/{session_id}/keeper").status_code == 403
        assert stranger.get(f"/app/sessions/{session_id}/investigator/investigator-1").status_code == 403
        assert stranger.get(f"/playtest/sessions/{session_id}/keeper").status_code == 403
        assert stranger.get(
            f"/sessions/{session_id}/state", params={"viewer_role": "keeper"}
        ).status_code == 403
        assert stranger.get("/app/setup").status_code == 403
        assert stranger.get("/app/scenario-scaffold").status_code == 403
        assert stranger.get("/app/knowledge").status_code == 403
        for path in (
            "/app/sessions",
            "/app/groups/private-group",
            "/app/first-playable",
            "/playtest/sessions",
        ):
            directory = stranger.get(path)
            assert directory.status_code == 200
            assert session_id not in directory.text

        keeper_page = keeper.get(f"/app/sessions/{session_id}/keeper")
        assert keeper_page.status_code == 200
        assert "角色加入码" in keeper_page.text
        assert keeper.get("/app/scenario-scaffold").status_code == 200
        assert keeper.get(
            "/app/knowledge",
            params=[("session_id", session_id), ("session_id", session_id)],
        ).status_code == 403
        access_page = keeper.get(f"/app/sessions/{session_id}/access")
        assert access_page.status_code == 200
        assert access_page.headers["cache-control"] == "no-store"
        match = re.search(
            r'<code class="role-code" data-actor-id="investigator-1">([0-9a-f]{64})</code>',
            access_page.text,
        )
        assert match is not None
        investigator_code = match.group(1)
        assert investigator_code not in app.state.session_service.snapshot_session(session_id).__repr__()
        assert investigator_code not in created.headers["location"]

        join_page = player.get(f"/app/sessions/{session_id}/join")
        assert join_page.status_code == 200
        assert join_page.headers["referrer-policy"] == "same-origin"
        wrong_code = player.post(
            f"/app/sessions/{session_id}/join",
            data={"code": "0" * 64},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert wrong_code.status_code == 403
        assert player.cookies.get(role_cookie) is None
        joined = player.post(
            f"/app/sessions/{session_id}/join",
            data={"code": investigator_code},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert joined.status_code == 303
        assert joined.headers["location"].endswith("/investigator/investigator-1")
        assert player.get(f"/app/sessions/{session_id}/investigator/investigator-1").status_code == 200
        assert player.get(
            f"/playtest/sessions/{session_id}/investigator/investigator-1"
        ).status_code == 200
        assert player.get(f"/app/sessions/{session_id}/investigator/investigator-2").status_code == 403
        assert player.get(
            f"/playtest/sessions/{session_id}/investigator/investigator-2"
        ).status_code == 403
        assert player.get(f"/app/sessions/{session_id}/keeper").status_code == 403
        assert player.get(f"/app/sessions/{session_id}/access").status_code == 403
        assert player.get(
            f"/sessions/{session_id}/state", params={"viewer_role": "keeper"}
        ).status_code == 403
        assert player.get(
            "/app/knowledge", params={"session_id": session_id}
        ).status_code == 403
        assert player.get("/app/knowledge").status_code == 403
        assert player.get("/playtest/knowledge").status_code == 403
        player_directory = player.get("/app/sessions")
        assert f"/app/sessions/{session_id}/investigator/investigator-1" in player_directory.text
        assert f"/app/sessions/{session_id}/keeper" not in player_directory.text
        denied_write = player.post(
            f"/app/sessions/{session_id}/keeper/lifecycle",
            data={"target_status": "active", "operator_id": "keeper"},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert denied_write.status_code == 403
        assert app.state.session_service.snapshot_session(session_id)["status"] == "planned"

        takeover = stranger.post(
            "/app/setup",
            data=_setup_payload(),
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert takeover.status_code != 303
        assert stranger.cookies.get(role_cookie) is None
        assert stranger.get(f"/app/sessions/{session_id}/keeper").status_code == 403
        repeated_by_keeper = keeper.post(
            "/app/setup",
            data=_setup_payload(),
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert repeated_by_keeper.status_code == 303

    restarted = create_app(settings)
    with _network_client(restarted) as new_keeper, _network_client(restarted) as new_player:
        _copy_cookies(keeper, new_keeper)
        _copy_cookies(player, new_player)
        assert new_keeper.get(f"/app/sessions/{session_id}/keeper").status_code == 200
        assert new_player.get(f"/app/sessions/{session_id}/investigator/investigator-1").status_code == 200
        assert new_player.get(f"/app/sessions/{session_id}/keeper").status_code == 403


def test_json_session_start_cannot_be_replayed_for_keeper_access(tmp_path: Path) -> None:
    db_path = tmp_path / "json-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    payload = {
        "session_id": "session-api-role-access",
        "keeper_name": "API 主持人",
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟")],
    }
    with _network_client(app) as keeper, _network_client(app) as stranger:
        assert keeper.get("/app/setup").status_code == 200
        assert stranger.get("/app/setup").status_code == 200
        created = keeper.post(
            "/sessions/start", json=payload, headers={"origin": LOCAL_ORIGIN}
        )
        assert created.status_code == 201
        session_id = created.json()["session_id"]
        assert keeper.cookies.get(session_role_cookie_name(session_id, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/sessions/{session_id}/state", params={"viewer_role": "keeper"}).status_code == 200
        assert stranger.get(f"/sessions/{session_id}/state", params={"viewer_role": "keeper"}).status_code == 403
        assert stranger.get("/app/setup").status_code == 403
        replay = stranger.post(
            "/sessions/start", json=payload, headers={"origin": LOCAL_ORIGIN}
        )
        assert replay.status_code == 403
        assert stranger.cookies.get(session_role_cookie_name(session_id, namespace=app.state.local_cookie_namespace)) is None


def test_playtest_setup_protects_four_distinct_investigators(tmp_path: Path) -> None:
    db_path = tmp_path / "four-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as first_player, _network_client(app) as fourth_player:
        assert keeper.get("/playtest/sessions/create").status_code == 200
        created = keeper.post(
            "/playtest/sessions/create",
            data={
                "keeper_name": "四人团主持人",
                "scenario_template": "whispering_guesthouse",
                "investigator_1_name": "甲",
                "investigator_2_name": "乙",
                "investigator_3_name": "丙",
                "investigator_4_name": "丁",
            },
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert created.status_code == 303
        session_id = created.headers["location"].split("/")[3]
        assert first_player.get(f"/playtest/sessions/{session_id}/home").status_code == 403
        access = keeper.get(f"/app/sessions/{session_id}/access")
        assert access.status_code == 200
        codes = dict(
            re.findall(
                r'<code class="role-code" data-actor-id="([^"]+)">([0-9a-f]{64})</code>',
                access.text,
            )
        )
        assert set(codes) == {"keeper", *(f"investigator-{index}" for index in range(1, 5))}
        assert len(set(codes.values())) == 5
        for client, actor_id in (
            (first_player, "investigator-1"),
            (fourth_player, "investigator-4"),
        ):
            assert client.get(f"/app/sessions/{session_id}/join").status_code == 200
            joined = client.post(
                f"/app/sessions/{session_id}/join",
                data={"code": codes[actor_id]},
                headers={"origin": LOCAL_ORIGIN},
                follow_redirects=False,
            )
            assert joined.status_code == 303
            assert client.get(f"/app/sessions/{session_id}/investigator/{actor_id}").status_code == 200
        assert first_player.get(f"/app/sessions/{session_id}/investigator/investigator-4").status_code == 403
        assert fourth_player.get(f"/app/sessions/{session_id}/investigator/investigator-1").status_code == 403


def test_orphaned_role_reservation_does_not_lock_first_setup(tmp_path: Path) -> None:
    db_path = tmp_path / "orphan-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    with _network_client(app) as client:
        assert app.state.session_role_access.reserve("session-never-created") is True
        assert app.state.session_role_access.protected_session_ids() == []
        assert client.get("/app/setup").status_code == 200


def test_import_and_checkpoint_restore_create_protected_sessions(tmp_path: Path) -> None:
    db_path = tmp_path / "restored-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    payload = {
        "session_id": "session-role-restore-source",
        "keeper_name": "恢复测试主持人",
        "keeper_id": "keeper-1",
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "林舟")],
    }
    with _network_client(app) as keeper, _network_client(app) as stranger:
        assert keeper.get("/app/setup").status_code == 200
        created = keeper.post(
            "/sessions/start", json=payload, headers={"origin": LOCAL_ORIGIN}
        )
        assert created.status_code == 201
        source_id = created.json()["session_id"]
        snapshot = keeper.get(f"/sessions/{source_id}/snapshot")
        assert snapshot.status_code == 200

        checkpoint = keeper.post(
            f"/sessions/{source_id}/checkpoints",
            json={"label": "安全恢复测试", "operator_id": "keeper-1"},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert checkpoint.status_code == 201
        checkpoint_id = checkpoint.json()["checkpoint"]["checkpoint_id"]
        restored = keeper.post(
            f"/sessions/{source_id}/checkpoints/{checkpoint_id}/restore",
            json={},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert restored.status_code == 201
        restored_id = restored.json()["new_session_id"]
        assert keeper.cookies.get(session_role_cookie_name(restored_id, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{restored_id}/keeper").status_code == 200
        assert stranger.get(f"/app/sessions/{restored_id}/keeper").status_code == 403

        imported = keeper.post(
            "/sessions/import",
            json=snapshot.json(),
            headers={"origin": LOCAL_ORIGIN},
        )
        assert imported.status_code == 201
        imported_id = imported.json()["new_session_id"]
        assert imported_id != restored_id
        assert keeper.cookies.get(session_role_cookie_name(imported_id, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{imported_id}/keeper").status_code == 200
        assert stranger.get(f"/app/sessions/{imported_id}/keeper").status_code == 403
        assert imported_id not in stranger.get("/app/sessions").text
        assert stranger.post(
            "/sessions/import", json=snapshot.json(), headers={"origin": LOCAL_ORIGIN}
        ).status_code == 403

        assert keeper.get(f"/app/sessions/{source_id}/keeper").status_code == 200
        web_restored = keeper.post(
            f"/app/sessions/{source_id}/keeper/checkpoints/{checkpoint_id}/restore",
            data=restore_form(keeper, source_id, 'checkpoint', checkpoint_id)[1],
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert web_restored.status_code == 303
        web_restored_id = web_restored.headers["location"].split("/")[3]
        assert keeper.cookies.get(session_role_cookie_name(web_restored_id, namespace=app.state.local_cookie_namespace))
        assert stranger.get(f"/app/sessions/{web_restored_id}/keeper").status_code == 403

        assert keeper.get(f"/playtest/sessions/{source_id}").status_code == 200
        playtest_restored = keeper.post(
            f"/playtest/sessions/{source_id}/checkpoints/{checkpoint_id}/restore",
            headers={"origin": LOCAL_ORIGIN},
        )
        assert playtest_restored.status_code == 200
        playtest_match = re.search(
            r"new_session_id: <code>(session-[0-9a-f]{32})</code>",
            playtest_restored.text,
        )
        assert playtest_match is not None
        playtest_restored_id = playtest_match.group(1)
        assert keeper.cookies.get(session_role_cookie_name(playtest_restored_id, namespace=app.state.local_cookie_namespace))
        assert stranger.get(f"/app/sessions/{playtest_restored_id}/keeper").status_code == 403


def test_react_demo_bootstrap_sets_keeper_role_without_provider(tmp_path: Path) -> None:
    db_path = tmp_path / "react-bootstrap-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as stranger:
        assert keeper.get("/app/experimental-ai-demo/react-shell").status_code == 200
        response = keeper.post(
            "/app/experimental-ai-demo/react-shell/bootstrap",
            data={"demo_boot": "true", "fresh": "true"},
            headers={"origin": LOCAL_ORIGIN},
        )
        assert response.status_code == 200
        sessions = app.state.session_service.list_sessions()
        assert len(sessions) == 1
        session_id = sessions[0].session_id
        assert keeper.cookies.get(session_role_cookie_name(session_id, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{session_id}/keeper").status_code == 200
        assert stranger.get(f"/app/sessions/{session_id}/keeper").status_code == 403


def test_follow_up_session_keeps_keeper_access_and_blocks_stranger(tmp_path: Path) -> None:
    from tests.test_keeper_supervised_follow_up_session import (
        _create_source,
        _follow_up_payload,
        _resolve_source,
    )

    db_path = tmp_path / "follow-up-role-access.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}", local_llm_enabled=False))
    with TestClient(app) as seed_client:
        source_id = _create_source(seed_client, include_ai=False)
        source = _resolve_source(seed_client, source_id)

    with _network_client(app) as keeper, _network_client(app) as stranger:
        assert keeper.get(f"/app/sessions/{source_id}/join").status_code == 200
        joined = keeper.post(
            f"/app/sessions/{source_id}/join",
            data={"code": app.state.session_role_access.code_for(source_id, "keeper")},
            headers={"origin": LOCAL_ORIGIN},
            follow_redirects=False,
        )
        assert joined.status_code == 303
        assert keeper.get(f"/sessions/{source_id}/snapshot").status_code == 200
        response = keeper.post(
            f"/sessions/{source_id}/keeper/follow-up",
            json=_follow_up_payload(source),
            headers={"origin": LOCAL_ORIGIN},
        )
        assert response.status_code == 201
        child_id = response.json()["session_id"]
        assert keeper.cookies.get(session_role_cookie_name(child_id, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{child_id}/keeper").status_code == 200
        assert stranger.get(f"/app/sessions/{child_id}/keeper").status_code == 403
        assert child_id not in stranger.get("/app/sessions").text
