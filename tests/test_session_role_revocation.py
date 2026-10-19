from __future__ import annotations

import re
import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from contextlib import ExitStack, closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.config import Settings
from coc_runner.main import create_app
from coc_runner.infrastructure.local_campaign_archive import create_campaign_backup, restore_campaign_backup
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client, _setup_payload


def _codes(client, sid: str) -> dict[str, str]:
    response = client.get(f"/app/sessions/{sid}/access")
    assert response.status_code == 200
    return dict(re.findall(
        r'<code class="role-code" data-actor-id="([^"]+)">([0-9a-f]{64})</code>', response.text,
    ))


def _join(client, sid: str, code: str):
    assert client.get(f"/app/sessions/{sid}/join").status_code == 200
    return client.post(f"/app/sessions/{sid}/join", data={"code": code},
                       headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def _rotate(client, sid: str, role: str, old: str, **changes):
    return client.post(f"/app/sessions/{sid}/access/rotate", data={
        "role": role, "expected_code": old, "revoke_confirmed": "true", **changes,
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def _setup(keeper, key: str = "a") -> str:
    assert keeper.get("/app/setup").status_code == 200
    payload = {**_setup_payload(), "start_request_id": key * 32,
               "investigator_3_name": "叶明", "investigator_4_name": "顾雨"}
    response = keeper.post("/app/setup", data=payload, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    return response.headers["location"].split("/")[3]


def test_keeper_revokes_one_of_four_roles_without_changing_gameplay(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'roles.sqlite').as_posix()}")
    app = create_app(settings)
    with ExitStack() as stack:
        keeper, *players = [stack.enter_context(_network_client(app)) for _ in range(5)]
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        assert len(old) == 5
        cookies = []
        for index, player in enumerate(players, 1):
            assert _join(player, sid, old[f"investigator-{index}"]).status_code == 303
            cookies.append(player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)))
        before = app.state.session_service.snapshot_session(sid)
        rotated = _rotate(keeper, sid, "investigator-2", old["investigator-2"])
        assert rotated.status_code == 303
        assert old["investigator-2"] not in rotated.headers["location"]
        new = _codes(keeper, sid)
        assert new["investigator-2"] != old["investigator-2"]
        assert {r: c for r, c in new.items() if r != "investigator-2"} == {r: c for r, c in old.items() if r != "investigator-2"}
        assert players[1].get(f"/app/sessions/{sid}/investigator/investigator-2").status_code == 403
        assert _join(players[1], sid, old["investigator-2"]).status_code == 403
        assert _join(players[1], sid, new["investigator-2"]).status_code == 303
        for index, player in enumerate(players, 1):
            assert player.get(f"/app/sessions/{sid}/investigator/investigator-{index}").status_code == 200
            assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403
        assert app.state.session_service.snapshot_session(sid) == before
    restarted = create_app(settings)
    with _network_client(restarted) as old_player, _network_client(restarted) as replacement:
        old_player.cookies.set(session_role_cookie_name(sid, namespace=restarted.state.local_cookie_namespace), cookies[1])
        assert old_player.get(f"/app/sessions/{sid}/investigator/investigator-2").status_code == 403
        assert _join(replacement, sid, new["investigator-2"]).status_code == 303
        assert restarted.state.session_service.snapshot_session(sid) == before


def test_stale_rotation_and_unconfirmed_or_unknown_role_do_not_change_codes(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'stale.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        assert _rotate(keeper, sid, "investigator-1", old["investigator-1"], revoke_confirmed="").status_code == 400
        assert _rotate(keeper, sid, "outsider", old["keeper"]).status_code == 400
        assert _codes(keeper, sid) == old
        assert _rotate(keeper, sid, "investigator-1", old["investigator-1"]).status_code == 303
        current = _codes(keeper, sid)
        stale = _rotate(keeper, sid, "investigator-1", old["investigator-1"])
        assert stale.status_code == 409
        assert old["investigator-1"] not in stale.text
        assert _codes(keeper, sid) == current


def test_logout_only_removes_current_browser_role_and_rejoin_still_works(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'logout.sqlite').as_posix()}"))
    with _network_client(app) as keeper, _network_client(app) as player, _network_client(app) as twin:
        sid = _setup(keeper)
        codes = _codes(keeper, sid)
        for client in (player, twin):
            assert _join(client, sid, codes["investigator-1"]).status_code == 303
        before = app.state.session_service.snapshot_session(sid)
        join_page = player.get(f"/app/sessions/{sid}/join")
        assert "退出此团角色" in join_page.text
        assert codes["investigator-1"] not in join_page.text
        cookie = player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace))
        marker = re.search(r'name="login_marker" value="([0-9a-f]{64})"', join_page.text).group(1)
        response = player.post(f"/app/sessions/{sid}/join", data={
            "intent": "logout", "expected_role": "investigator-1", "login_marker": marker,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303
        assert player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) is None
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 403
        assert twin.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == cookie
        assert twin.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        assert _codes(keeper, sid) == codes
        assert _join(player, sid, codes["investigator-1"]).status_code == 303
        assert app.state.session_service.snapshot_session(sid) == before


@pytest.mark.parametrize("role", ["keeper", "investigator-1"])
def test_rotation_requires_actual_keeper(tmp_path: Path, role: str) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'gate.sqlite').as_posix()}"))
    with _network_client(app) as keeper, _network_client(app) as stranger:
        sid = _setup(keeper)
        codes = _codes(keeper, sid)
        if role != "keeper":
            assert _join(stranger, sid, codes[role]).status_code == 303
        assert _rotate(stranger, sid, "investigator-1", codes["investigator-1"]).status_code == 403
        assert _codes(keeper, sid) == codes
        with TestClient(app) as in_process:
            assert in_process.post(f"/app/sessions/{sid}/access/rotate", data={
                "role": "investigator-1", "expected_code": codes["investigator-1"], "revoke_confirmed": "true",
            }).status_code == 403


def test_keeper_self_rotation_keeps_initiator_not_old_keeper_or_other_roles(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'keeper.sqlite').as_posix()}"))
    with _network_client(app) as keeper, _network_client(app) as twin, _network_client(app) as player:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        assert _join(twin, sid, old["keeper"]).status_code == 303
        assert _join(player, sid, old["investigator-1"]).status_code == 303
        assert _rotate(keeper, sid, "keeper", old["keeper"]).status_code == 303
        current = _codes(keeper, sid)
        assert current["keeper"] != old["keeper"]
        assert twin.get(f"/app/sessions/{sid}/keeper").status_code == 403
        assert _join(twin, sid, old["keeper"]).status_code == 403
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        assert _join(twin, sid, current["keeper"]).status_code == 303


def test_old_logout_page_cannot_exit_new_role_or_new_credentials(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'logout-stale.sqlite').as_posix()}"))
    with _network_client(app) as keeper, _network_client(app) as player:
        sid = _setup(keeper)
        codes = _codes(keeper, sid)
        assert _join(player, sid, codes["investigator-1"]).status_code == 303
        marker = hashlib.sha256(player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)).encode()).hexdigest()
        for target in ("investigator-2", "investigator-1"):
            assert _rotate(keeper, sid, "investigator-1", codes["investigator-1"]).status_code == 303
            codes = _codes(keeper, sid)
            assert _join(player, sid, codes[target]).status_code == 303
            current_cookie = player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace))
            response = player.post(f"/app/sessions/{sid}/join", data={
                "intent": "logout", "expected_role": "investigator-1", "login_marker": marker,
            }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert response.status_code == 409
            assert player.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == current_cookie


@pytest.mark.parametrize("malformed", ["", "私人内容", "f" * 10000, "<script>alert(1)</script>"],
                         ids=["missing", "unicode", "oversize", "html"])
def test_malformed_logout_is_safe_and_does_not_echo_input(tmp_path: Path, malformed: str) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'malformed.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        cookie = keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{sid}/join").status_code == 200
        response = keeper.post(f"/app/sessions/{sid}/join", data={
            "intent": "logout", "expected_role": "keeper", "login_marker": malformed,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 409
        assert cookie not in response.text
        if malformed:
            assert malformed not in response.text
        assert keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == cookie


@pytest.mark.parametrize("existing_override", [False, True])
def test_concurrent_stale_rotation_commits_exactly_once(tmp_path: Path, monkeypatch, existing_override: bool) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'race.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        access = app.state.session_role_access
        if existing_override:
            access.rotate_code(sid, "investigator-1", access.code_for(sid, "investigator-1"))
        old = access.code_for(sid, "investigator-1")
        before = app.state.session_service.snapshot_session(sid)
        barrier = Barrier(2)
        original = access._repository.credential_secret_for

        def synchronized_read(session_id: str, role: str):
            result = original(session_id, role)
            barrier.wait(timeout=10)
            return result

        monkeypatch.setattr(access._repository, "credential_secret_for", synchronized_read)

        def rotate() -> str:
            try:
                return access.rotate_code(sid, "investigator-1", old)
            except ValueError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: rotate(), range(2)))
        monkeypatch.setattr(access._repository, "credential_secret_for", original)
        assert results.count("conflict") == 1
        assert access.code_for(sid, "investigator-1") in results
        assert not access.verify_code(sid, "investigator-1", old)
        assert app.state.session_service.snapshot_session(sid) == before


def test_rotation_is_session_scoped_origin_protected_and_not_a_query_action(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'scope.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        other = _setup(keeper, "b")
        old, other_codes = _codes(keeper, sid), _codes(keeper, other)
        foreign = keeper.post(f"/app/sessions/{sid}/access/rotate", data={
            "role": "keeper", "expected_code": old["keeper"], "revoke_confirmed": "true",
        }, headers={"origin": "http://attacker.invalid"}, follow_redirects=False)
        assert foreign.status_code == 403
        assert keeper.get(f"/app/sessions/{sid}/access/rotate?role=keeper").status_code == 405
        assert _rotate(keeper, sid, "investigator-1", other_codes["investigator-1"]).status_code == 409
        assert _codes(keeper, sid) == old
        assert _rotate(keeper, sid, "investigator-1", old["investigator-1"]).status_code == 303
        assert _codes(keeper, other) == other_codes


def test_credential_upgrade_preserves_legacy_codes_and_backup_revocation(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}")
    app = create_app(settings)
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        before = app.state.session_service.snapshot_session(sid)
    app.state.session_role_access._repository._session_factory.kw["bind"].dispose()
    with closing(sqlite3.connect(db)) as connection:
        connection.execute("DROP TABLE session_role_credentials")
        connection.commit()
    legacy_backup = create_campaign_backup(tmp_path)
    upgraded = create_app(settings)
    with _network_client(upgraded) as keeper:
        assert _join(keeper, sid, old["keeper"]).status_code == 303
        assert _codes(keeper, sid) == old
        assert upgraded.state.session_service.snapshot_session(sid) == before
    upgraded.state.session_role_access._repository._session_factory.kw["bind"].dispose()
    # Opening an old save must not make its pre-upgrade backup unusable.
    restore_campaign_backup(tmp_path, legacy_backup.path)
    with _network_client(create_app(settings)) as keeper:
        assert _join(keeper, sid, old["keeper"]).status_code == 303
        assert _rotate(keeper, sid, "investigator-1", old["investigator-1"]).status_code == 303
        new = _codes(keeper, sid)
    keeper.app.state.session_role_access._repository._session_factory.kw["bind"].dispose()
    backup = create_campaign_backup(tmp_path)
    restore_campaign_backup(tmp_path, legacy_backup.path)
    with _network_client(create_app(settings)) as keeper:
        assert _join(keeper, sid, new["keeper"]).status_code == 303
        assert _codes(keeper, sid) == new
        assert not keeper.app.state.session_role_access.verify_code(sid, "investigator-1", old["investigator-1"])
        assert keeper.app.state.session_service.snapshot_session(sid) == before
    keeper.app.state.session_role_access._repository._session_factory.kw["bind"].dispose()
    restore_campaign_backup(tmp_path, backup.path)
    with _network_client(create_app(settings)) as keeper:
        assert _join(keeper, sid, new["keeper"]).status_code == 303
        assert _codes(keeper, sid) == new


def test_logout_does_not_remove_another_session_and_foreign_origin_cannot_logout(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'multi.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        other = _setup(keeper, "b")
        other_cookie = keeper.cookies.get(session_role_cookie_name(other, namespace=app.state.local_cookie_namespace))
        assert keeper.get(f"/app/sessions/{sid}/join").status_code == 200
        cookie = keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace))
        payload = {"intent": "logout", "expected_role": "keeper", "login_marker": hashlib.sha256(cookie.encode()).hexdigest()}
        assert keeper.post(f"/app/sessions/{sid}/join", data=payload, headers={"origin": "http://attacker.invalid"}).status_code == 403
        assert keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == cookie
        assert keeper.post(f"/app/sessions/{sid}/join", data=payload, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert keeper.cookies.get(session_role_cookie_name(other, namespace=app.state.local_cookie_namespace)) == other_cookie
        assert keeper.get(f"/app/sessions/{other}/keeper").status_code == 200


def test_failed_credential_transaction_does_not_revoke_or_leak(tmp_path: Path, monkeypatch, caplog) -> None:
    from sqlalchemy.orm import Session

    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'failure.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        access = app.state.session_role_access
        old = _codes(keeper, sid)
        original = Session.flush

        def failed_flush(self, *args, **kwargs):
            original(self, *args, **kwargs)
            raise RuntimeError("simulated interruption")

        with monkeypatch.context() as patch:
            patch.setattr(Session, "flush", failed_flush)
            with pytest.raises(RuntimeError, match="simulated interruption"):
                access.rotate_code(sid, "investigator-1", old["investigator-1"])
        assert _codes(keeper, sid) == old
        with caplog.at_level("INFO"):
            new = access.rotate_code(sid, "investigator-1", old["investigator-1"])
        assert "Session role credential rotated" in caplog.text
        assert new not in caplog.text
        assert all(code not in caplog.text for code in old.values())


def test_restore_preserves_later_revocation_even_with_same_schema(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}")
    app = create_app(settings)
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        assert _rotate(keeper, sid, "keeper", old["keeper"]).status_code == 303
        first = _codes(keeper, sid)
        backup = create_campaign_backup(tmp_path)
        assert _rotate(keeper, sid, "keeper", first["keeper"]).status_code == 303
        latest = _codes(keeper, sid)
    app.state.session_role_access._repository._session_factory.kw["bind"].dispose()
    restore_campaign_backup(tmp_path, backup.path)
    with _network_client(create_app(settings)) as keeper:
        assert _join(keeper, sid, old["keeper"]).status_code == 403
        assert _join(keeper, sid, first["keeper"]).status_code == 403
        assert _join(keeper, sid, latest["keeper"]).status_code == 303
        assert _codes(keeper, sid) == latest


def test_keeper_rotation_response_cannot_acquire_a_later_replacement(tmp_path: Path, monkeypatch) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'late-revoke.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        access = app.state.session_role_access
        original = access.rotate_code
        issued = []

        def rotate_then_revoke(session_id: str, role: str, expected: str) -> str:
            first = original(session_id, role, expected)
            latest = original(session_id, role, first)
            issued.extend([first, latest])
            return first

        monkeypatch.setattr(access, "rotate_code", rotate_then_revoke)
        response = _rotate(keeper, sid, "keeper", old["keeper"])
        assert response.status_code == 303
        assert keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == "keeper." + issued[0]
        assert issued[1] not in response.headers.get("set-cookie", "")
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 403


@pytest.mark.parametrize("role", ["keeper", "investigator-1"])
def test_join_response_cannot_acquire_credentials_rotated_after_verification(tmp_path: Path, monkeypatch, role: str) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'join-revoked.sqlite').as_posix()}"))
    with _network_client(app) as keeper, _network_client(app) as joining:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        access = app.state.session_role_access
        original = access.match_join_code
        replacements = []

        def verify_then_revoke(session_id: str, code: str, investigator_ids):
            matched = original(session_id, code, investigator_ids)
            assert matched == role
            replacements.append(access.rotate_code(session_id, role, code))
            return matched

        monkeypatch.setattr(access, "match_join_code", verify_then_revoke)
        response = _join(joining, sid, old[role])
        assert response.status_code == 303
        assert joining.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == f"{role}.{old[role]}"
        assert replacements[0] not in response.headers.get("set-cookie", "")
        target = "keeper" if role == "keeper" else f"investigator/{role}"
        assert joining.get(f"/app/sessions/{sid}/{target}").status_code == 403


@pytest.mark.parametrize("existing_session", [False, True])
def test_setup_response_cannot_acquire_later_keeper_credentials(tmp_path: Path, monkeypatch, existing_session: bool) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'setup-revoked.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        access = app.state.session_role_access
        if existing_session:
            sid = _setup(keeper)
            old = _codes(keeper, sid)
            assert _rotate(keeper, sid, "keeper", old["keeper"]).status_code == 303
        original = app.state.session_service.start_session
        issued = []

        def start_then_revoke(start):
            result = original(start)
            current = access.code_for(result.session_id, "keeper")
            replacement = access.rotate_code(result.session_id, "keeper", current)
            issued.extend([current, replacement])
            return result

        monkeypatch.setattr(app.state.session_service, "start_session", start_then_revoke)
        sid = _setup(keeper)
        assert keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == f"keeper.{issued[0]}"
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 403


def test_setup_replay_preserves_current_rotated_keeper_login(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'setup-replay.sqlite').as_posix()}"))
    with _network_client(app) as keeper:
        sid = _setup(keeper)
        old = _codes(keeper, sid)
        assert _rotate(keeper, sid, "keeper", old["keeper"]).status_code == 303
        rotated = keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace))
        assert _setup(keeper) == sid
        assert keeper.cookies.get(session_role_cookie_name(sid, namespace=app.state.local_cookie_namespace)) == rotated
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
