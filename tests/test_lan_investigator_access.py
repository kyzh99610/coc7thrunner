from contextlib import ExitStack
import errno
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
from threading import Thread
import time
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner import lan_player_runtime
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.application.auto_table import AutoTableService
from coc_runner.config import Settings
from coc_runner.launcher_player_gateway import playable_protected_sessions
from coc_runner.local_server import RunRecord, listen_locally
from coc_runner.main import create_app
from tests.test_investigator_navigation_and_recap import SECRET, SESSION_ID, _seed
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

HOST = "192.168.24.8"
ORIGIN = f"https://{HOST}:8443"
SESSION = f"/app/sessions/{SESSION_ID}"
JOIN = SESSION + "/join"


@pytest.fixture
def table(tmp_path: Path):
    data = tmp_path / "local-data"
    data.mkdir()
    path = data / "campaigns.sqlite"
    settings = Settings(db_url=f"sqlite:///{path.as_posix()}")
    with _network_client(create_app(settings)) as keeper:
        _seed(keeper)
        assert keeper.get(SESSION + "/keeper").status_code == 200
        service = keeper.app.state.session_service
        seeded = service.snapshot_session(SESSION_ID)
        begun = keeper.post(SESSION + "/keeper/lifecycle", data={
            "operator_id": seeded["keeper_id"], "expected_state_version": seeded["state_version"], "target_status": "active",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert begun.status_code == 303
        guest_settings = LanInvestigatorAccess(SESSION_ID, HOST, 8443)
        with TestClient(create_app(settings, investigator_guest=guest_settings), base_url=ORIGIN,
                        client=("192.168.24.15", 42000)) as guest:
            yield keeper, guest, path


def code(client: TestClient, role: str) -> str:
    return client.app.state.session_role_access.code_for(SESSION_ID, role)


def sign_in(keeper: TestClient, guest: TestClient, role: str) -> Response:
    assert guest.get(JOIN).status_code == 200
    return guest.post(JOIN, data={"code": code(keeper, role)}, headers={"origin": ORIGIN}, follow_redirects=False)


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0", "8.8.8.8", "::", "169.254.20.6", "100.64.0.1", "192.0.2.1"])
def test_address_is_exact_private_ipv4_only(address: str) -> None:
    with pytest.raises(ValueError):
        LanInvestigatorAccess("session-foo", address, 8443)


def test_network_port_session_and_tls_fail_closed(tmp_path: Path) -> None:
    from coc_runner.lan_player_runtime import validate_player_tls

    for args in [("other/sign-in", HOST, 8443), ("other", HOST, 443), ("other", HOST, 65536)]:
        with pytest.raises(ValueError):
            LanInvestigatorAccess(*args)
    with pytest.raises(ValueError, match="两个不同的文件"):
        validate_player_tls(tmp_path / "cert.pem", tmp_path / "key.pem", host=HOST)
    cfg = LanInvestigatorAccess(SESSION_ID, HOST, 8443)
    for database in ("sqlite:///:memory:", f"sqlite:///{tmp_path.as_posix()}/local-data/campaigns.sqlite",
                     "sqlite:///data/coc_runner.db"):
        with pytest.raises(ValueError, match="本地团存档"):
            create_app(Settings(db_url=database), investigator_guest=cfg)


@pytest.fixture
def lan_certificate_pair(tmp_path: Path) -> tuple[Path, Path]:
    executable = shutil.which("openssl")
    git = shutil.which("git")
    if executable is None and git is not None:
        executable = next((str(binary) for toolchain in ("ucrt64", "mingw64")
                           if (binary := Path(git).resolve().parent.parent / toolchain / "bin" / "openssl.exe").is_file()), None)
    if executable is None:
        pytest.skip("OpenSSL is needed to generate a disposable certificate for this test")
    certificate, key = tmp_path / "证书.pem", tmp_path / "私钥.pem"
    subprocess.run([
        executable, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-subj", "/CN=synthetic-local-player-cert", "-addext", f"subjectAltName=IP:{HOST}",
        "-keyout", "local-key.pem", "-out", "local-cert.pem",
    ], cwd=tmp_path, check=True, capture_output=True, timeout=15)
    (tmp_path / "local-cert.pem").rename(certificate)
    (tmp_path / "local-key.pem").rename(key)
    return certificate, key


def test_certificate_must_cover_the_selected_player_ip(lan_certificate_pair: tuple[Path, Path]) -> None:
    from coc_runner.lan_player_runtime import validate_player_tls

    certificate, key = lan_certificate_pair
    validate_player_tls(certificate, key, host=HOST)
    with pytest.raises(ValueError, match=r"不能用在 192\.168\.24\.9"):
        validate_player_tls(certificate, key, host="192.168.24.9")


def test_wrong_player_certificate_blocks_startup_before_app_exists(
    lan_certificate_pair: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_app(*args: object, **kwargs: object) -> object:
        pytest.fail("An invalid certificate must not start the player app")

    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", lambda host: None)
    monkeypatch.setattr("coc_runner.main.create_app", unexpected_app)
    certificate, key = lan_certificate_pair
    record = RunRecord(tmp_path / "players.json")
    assert lan_player_runtime.serve_players(
        LanInvestigatorAccess(SESSION_ID, "192.168.24.9", 8443),
        certificate=certificate, key=key, record=record, parent=None,
    ) == 1
    assert record.read() == {"state": "failed", "message": "这张证书不能用在 192.168.24.9，或者已经过期。"}


@pytest.mark.parametrize(("error", "hint"), [
    (None, ""),
    (errno.EADDRNOTAVAIL, "不是这台电脑的"),
    (errno.EADDRINUSE, "端口 8443 有别的程序在用"),
    (errno.EACCES, "系统不让用端口 8443"),
    (errno.EINVAL, "这个地址暂时用不了"),
])
def test_taking_the_player_address_explains_what_went_wrong(
    error: int | None, hint: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = MagicMock(spec=socket.socket)
    monkeypatch.setattr(lan_player_runtime.socket, "socket", MagicMock(return_value=connection))
    access = LanInvestigatorAccess(SESSION_ID, HOST, 8443)
    if error is None:
        assert lan_player_runtime.listen_for_players(access) is connection
        connection.close.assert_not_called()
    else:
        connection.bind.side_effect = OSError(error, "synthetic bind failure")
        with pytest.raises(ValueError, match=hint):
            lan_player_runtime.listen_for_players(access)
        connection.close.assert_called_once()
    connection.bind.assert_called_once_with((HOST, 8443))
    connection.listen.assert_not_called()


def test_a_real_player_entrance_serves_one_table_and_closes_when_the_network_changes(
    table, lan_certificate_pair: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real TLS, real role gate, real process loop. Only the listening address stays on this computer."""
    keeper, _, database = table
    trusted = True

    def network(host: str) -> None:
        assert host == HOST
        if not trusted:
            raise ValueError("公用网络")

    monkeypatch.setenv("COC_RUNNER_DB_URL", f"sqlite:///{database.as_posix()}")
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", network)
    monkeypatch.setattr(lan_player_runtime, "listen_for_players", lambda access: listen_locally(0))
    certificate, key = lan_certificate_pair
    record, codes = RunRecord(tmp_path / "players.json"), []
    service = Thread(target=lambda: codes.append(lan_player_runtime.serve_players(
        LanInvestigatorAccess(SESSION_ID, HOST, 8443), certificate=certificate, key=key, record=record, parent=None)))
    service.start()
    try:
        deadline = time.monotonic() + 20
        while record.read().get("state") != "ready":
            assert service.is_alive() and time.monotonic() < deadline, record.read()
            time.sleep(0.05)
        address = ("127.0.0.1", record.read()["port"])
        trust = ssl.create_default_context(cafile=str(certificate))
        with socket.create_connection(address, timeout=5) as raw, trust.wrap_socket(raw, server_hostname=HOST) as secure:
            assert secure.version() in {"TLSv1.2", "TLSv1.3"}
            # This computer is not a player on the network, so the real gate turns it away.
            secure.sendall(f"GET {JOIN} HTTP/1.1\r\nHost: {HOST}:8443\r\nConnection: close\r\n\r\n".encode())
            assert secure.recv(200).startswith(b"HTTP/1.1 403")
        trusted = False
        service.join(timeout=10)
        assert not service.is_alive() and codes == [0]
        with pytest.raises(OSError):
            socket.create_connection(address, timeout=1)
    finally:
        record.ask_to_stop()
        service.join(timeout=10)


def test_default_application_does_not_enable_guest_authority(table) -> None:
    keeper, _, _ = table
    assert keeper.get(ORIGIN + JOIN).status_code == 403
    assert keeper.get(f"{LOCAL_ORIGIN}/app/sessions").status_code == 200


def test_guest_never_enters_keeper_or_another_session_even_with_a_valid_role_cookie(table) -> None:
    keeper, guest, path = table
    assert playable_protected_sessions(path) == ((SESSION_ID, "迷雾中的旅店"),)
    initial = guest.get(JOIN)
    assert initial.status_code == 200
    assert '/keeper"' not in initial.text and "Secure" in initial.headers["set-cookie"]
    assert sign_in(keeper, guest, "keeper").status_code == 403
    assert all("keeper." not in cookie.value for cookie in guest.cookies.jar)
    name = session_role_cookie_name(SESSION_ID, namespace=guest.app.state.local_cookie_namespace)
    guest.cookies.set(name, "keeper." + code(keeper, "keeper"), domain=HOST, path="/")
    assert guest.get(SESSION + "/investigator/investigator-1").status_code == 403
    assert "返回我的工作区" not in guest.get(JOIN).text
    guest.cookies.delete(name, domain=HOST, path="/")
    result = sign_in(keeper, guest, "investigator-1")
    assert result.status_code == 303
    assert result.headers["location"] == SESSION + "/investigator/investigator-1"
    assert all(flag in result.headers["set-cookie"].lower() for flag in ("secure", "httponly", "samesite=strict"))
    for path in (SESSION + "/keeper", SESSION + "/access", SESSION + "/recap", "/docs", "/openapi.json",
                 "/app/local-ai", "/app/setup", "/app/scenarios/new", "/app/knowledge", f"/sessions/{SESSION_ID}/state", SESSION + "/investigator/investigator-2",
                 "/app/sessions/other/join", "/app/sessions/other/investigator/investigator-1",
                 SESSION + "/investigator/investigator-1/not-a-player-route",
                 SESSION + "/investigator/investigator-1/recap?session_id=other",
                 SESSION + "/investigat%6fr/investigator-1"):
        blocked = guest.get(path, follow_redirects=False)
        assert blocked.status_code == 403 and SECRET not in blocked.text, path
    assert guest.get("/app/sessions", follow_redirects=False).headers["location"] == JOIN


def test_guest_preserves_same_origin_on_native_form_pages_only(table) -> None:
    keeper, guest, _ = table
    join_page = guest.get(JOIN)
    assert join_page.status_code == 200
    assert join_page.headers["referrer-policy"] == "same-origin"
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    for origin in ("null", LOCAL_ORIGIN):
        rejected = guest.post(JOIN, data={"code": code(keeper, "investigator-1")},
                              headers={"origin": origin}, follow_redirects=False)
        assert rejected.status_code == 403
        assert rejected.headers["referrer-policy"] == "no-referrer"
        assert "这个请求不是从本程序的页面发来的" in rejected.text
        assert not rejected.headers.get("set-cookie")
    correct_code = code(keeper, "investigator-1")
    wrong_code = ("1" if correct_code.startswith("0") else "0") + correct_code[1:]
    refused_code = guest.post(JOIN, data={"code": wrong_code}, headers={"origin": ORIGIN}, follow_redirects=False)
    assert refused_code.status_code == 403
    assert not refused_code.headers.get("set-cookie")
    assert refused_code.headers["referrer-policy"] == "same-origin"
    accepted = guest.post(JOIN, data={"code": correct_code}, headers={"origin": ORIGIN}, follow_redirects=False)
    assert accepted.status_code == 303 and accepted.headers["referrer-policy"] == "no-referrer"
    own = SESSION + "/investigator/investigator-1"
    workspace = guest.get(own)
    assert workspace.status_code == 200 and workspace.headers["referrer-policy"] == "same-origin"
    for download in ("/recap/export?format=json", "/character-card.json"):
        result = guest.get(own + download)
        assert result.status_code == 200 and result.headers["referrer-policy"] == "no-referrer"
    assert service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("host,client,headers", [
    ("http://192.168.24.8:8443", "192.168.24.15", {}),
    ("https://192.168.24.7:8443", "192.168.24.15", {}),
    ("https://192.168.24.8:8444", "192.168.24.15", {}),
    (ORIGIN, "8.8.8.8", {}),
    (ORIGIN, "127.0.0.1", {}),
    (ORIGIN, "192.168.24.15", {"x-forwarded-for": "127.0.0.1"}),
])
def test_transport_rejects_insecure_or_forwarded_requests(table, host: str, client: str, headers: dict) -> None:
    _, guest, _ = table
    with TestClient(guest.app, base_url=host, client=(client, 42000)) as candidate:
        result = candidate.get(JOIN, headers=headers)
        assert result.status_code == 403 and not result.headers.get("set-cookie")


def test_four_independent_player_connections_keep_own_secrets_and_write_only_their_action(table) -> None:
    keeper, guest, _ = table
    with ExitStack() as stack:
        players = [stack.enter_context(TestClient(guest.app, base_url=ORIGIN, client=(f"192.168.24.{i+20}", 42000 + i)))
                   for i in range(1, 5)]
        for i, client in enumerate(players, 1):
            assert sign_in(keeper, client, f"investigator-{i}").status_code == 303
        service = keeper.app.state.session_service
        before = service.snapshot_session(SESSION_ID)
        for i, client in enumerate(players, 1):
            root = SESSION + f"/investigator/investigator-{i}"
            for suffix in ("", "/case-history", "/recap", "/character-card.json", "/investigation-map.json", "/recap/export?format=json"):
                reply = client.get(root + suffix)
                assert reply.status_code == 200, (suffix, reply.status_code)
                assert reply.headers["cache-control"] == "no-store" and SECRET not in reply.text
                assert all(f"调查员{j}专属证据" not in reply.text for j in range(1, 5) if j != i)
            payload = {"action_text": f"第 {i} 位调查员独立查勘。", "private_action": "true",
                       "expected_state_version": service.snapshot_session(SESSION_ID)["state_version"]}
            assert client.post(root + "/action", data=payload, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 403
            denied = client.post(root + "/action", content=b"action_text=a&action_text=b",
                headers={"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"}, follow_redirects=False)
            assert denied.status_code == 403
            assert client.post(root + "/action", data={"action_text": "x" * 35000}, headers={"origin": ORIGIN},
                               follow_redirects=False).status_code == 403
            good = client.post(root + "/action", data=payload,
                               headers={"origin": ORIGIN}, follow_redirects=False)
            assert good.status_code == 303 and good.headers["location"].startswith(root), good.text[:800]
            assert client.post(root + "/action", data=payload, headers={"origin": ORIGIN},
                               follow_redirects=False).status_code == 409
        after = service.snapshot_session(SESSION_ID)
        assert after["state_version"] == before["state_version"] + 4
        assert after["character_states"] == before["character_states"]
        assert after["reviewed_actions"] == before["reviewed_actions"]
        for i, client in enumerate(players, 1):
            body = client.get(SESSION + f"/investigator/investigator-{i}/recap").text
            for j in range(1, 5):
                assert (f"第 {j} 位调查员独立查勘。" in body) is (i == j)


def test_a_player_at_an_ai_keepers_table_can_answer_it_but_not_run_it(table) -> None:
    keeper, guest, _ = table
    service = keeper.app.state.session_service
    now = service.snapshot_session(SESSION_ID)
    AutoTableService(service).seat(SESSION_ID, operator_id=now["keeper_id"], keeper=True, seats=["investigator-2"],
                                   expected_version=now["state_version"])
    assert sign_in(keeper, guest, "investigator-1").status_code == 303
    mine = SESSION + "/investigator/investigator-1"
    page = guest.get(mine)
    assert page.status_code == 200 and "这一桌由 AI 主持。" in page.text and SECRET not in page.text and "/auto-table/" not in page.text
    version = service.snapshot_session(SESSION_ID)["state_version"]
    empty = {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"}  # What a browser sends for a form with only a button.
    refused = guest.post(mine + "/leave-it", headers=empty, follow_redirects=False)
    assert refused.status_code == 409 and "没有等你决定的掷骰了" in refused.text
    asked = guest.post(mine + "/talk", data={"text": "这里几楼？"}, headers={"origin": ORIGIN}, follow_redirects=False)
    assert asked.status_code == 303 and "（这里几楼？）" in guest.get(mine).text
    assert guest.post(mine + "/rethink", headers=empty, follow_redirects=False).status_code == 409, "nothing has been asked for yet"
    version = service.snapshot_session(SESSION_ID)["state_version"]
    for path in (SESSION + "/keeper/talk", mine.replace("-1", "-2") + "/talk", mine.replace("-1", "-2") + "/rethink", SESSION + "/keeper/auto-table", SESSION + "/keeper/auto-table/run", mine + "/auto-table/go", mine.replace("-1", "-2") + "/leave-it"):
        assert guest.post(path, data={"run": "go", "ai_keeper": ""}, headers={"origin": ORIGIN}, follow_redirects=False).status_code == 403, path
    assert guest.get(mine + "/auto-table/changes").status_code == 403
    assert service.snapshot_session(SESSION_ID)["state_version"] == version


def test_host_rotation_revokes_player_at_guest_without_changing_the_game(table) -> None:
    keeper, guest, _ = table
    assert sign_in(keeper, guest, "investigator-1").status_code == 303
    own = SESSION + "/investigator/investigator-1"
    assert guest.get(own).status_code == 200
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    rotated = keeper.app.state.session_role_access.rotate_code(
        SESSION_ID, "investigator-1", code(keeper, "investigator-1"),
    )
    assert guest.get(own).status_code == 403
    reply = guest.post(JOIN, data={"code": rotated}, headers={"origin": ORIGIN}, follow_redirects=False)
    assert reply.status_code == 303 and guest.get(own).status_code == 200
    assert service.snapshot_session(SESSION_ID) == before


def test_guest_refuses_an_alias_to_the_historical_db(tmp_path: Path) -> None:
    original = tmp_path / "data" / "coc_runner.db"
    original.parent.mkdir()
    original.write_bytes(b"never open for writing")
    alias = tmp_path / "local-data" / "campaigns.sqlite"
    alias.parent.mkdir()
    alias.hardlink_to(original)
    with pytest.raises(ValueError, match="数据库的别名"):
        create_app(Settings(db_url=f"sqlite:///{alias.as_posix()}"),
                   investigator_guest=LanInvestigatorAccess(SESSION_ID, HOST, 8443))
    assert original.read_bytes() == b"never open for writing"
