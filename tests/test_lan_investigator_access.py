from contextlib import ExitStack
import errno
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.config import Settings
from coc_runner.launcher_player_addresses import LocalPlayerAddress
from coc_runner.launcher_player_gateway import (
    PlayerGatewaySelection, playable_protected_sessions, select_player_gateway, validate_player_bind,
)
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
    with pytest.raises(ValueError, match="独立的私钥"):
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
    with pytest.raises(ValueError, match=r"证书对 192\.168\.24\.9 无效"):
        validate_player_tls(certificate, key, host="192.168.24.9")


def test_wrong_player_certificate_blocks_startup_before_app_exists(
    lan_certificate_pair: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    from coc_runner.lan_player_runtime import run_player_runtime

    def unexpected_app(*args: object, **kwargs: object) -> object:
        pytest.fail("An invalid certificate must not start the player app")

    monkeypatch.setattr("coc_runner.lan_player_runtime.require_windows_private_player_network", lambda host: None)
    monkeypatch.setattr("coc_runner.main.create_app", unexpected_app)
    cfg = LanInvestigatorAccess(SESSION_ID, "192.168.24.9", 8443)
    certificate, key = lan_certificate_pair
    with pytest.raises(ValueError, match="没有打开玩家入口"):
        run_player_runtime(cfg, certificate=certificate, key=key)


@pytest.mark.parametrize(("error", "hint"), [
    (None, ""),
    (errno.EADDRNOTAVAIL, "此地址不在主持机上"),
    (errno.EADDRINUSE, "端口 8443 已被占用"),
    (errno.EACCES, "端口 8443 不可用或受系统限制"),
    (errno.EINVAL, "无法使用这个地址和端口"),
])
def test_player_endpoint_preflight_diagnoses_bind_without_listening(
    error: int | None, hint: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = MagicMock(spec=socket.socket)
    connection.__enter__.return_value = connection
    make_socket = MagicMock(return_value=connection)
    monkeypatch.setattr("coc_runner.launcher_player_gateway.socket.socket", make_socket)
    cfg = LanInvestigatorAccess(SESSION_ID, HOST, 8443)
    if error is None:
        validate_player_bind(cfg)
    else:
        connection.bind.side_effect = OSError(error, "synthetic bind failure")
        with pytest.raises(ValueError, match=hint):
            validate_player_bind(cfg)
    make_socket.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
    connection.bind.assert_called_once_with((HOST, 8443))
    connection.listen.assert_not_called()
    connection.__exit__.assert_called_once()


@pytest.mark.parametrize(("issue", "hint"), [
    ("certificate", "请核对证书的 IP 地址和有效期"),
    ("public", "Windows 公用网络"),
    ("port", "端口 8443 已被占用"),
    ("none", ""),
])
def test_launcher_player_form_keeps_invalid_configuration_open_for_correction(
    issue: str, hint: str, lan_certificate_pair: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    certificate, key = lan_certificate_pair
    host = "192.168.24.9" if issue == "certificate" else HOST
    fields = [host, "8443", str(certificate), str(key)]
    ttk = MagicMock()
    ttk.Combobox.return_value.current.return_value = 0
    messagebox = MagicMock()
    dialog = MagicMock()
    fake_tk = SimpleNamespace(
        Toplevel=MagicMock(return_value=dialog), ttk=ttk, filedialog=MagicMock(), messagebox=messagebox,
        StringVar=MagicMock(side_effect=[SimpleNamespace(get=lambda value=value: value, trace_add=MagicMock()) for value in fields]),
        BooleanVar=MagicMock(return_value=SimpleNamespace(get=lambda: True)),
    )
    monkeypatch.setitem(sys.modules, "tkinter", fake_tk)
    monkeypatch.setattr("coc_runner.launcher_player_gateway.playable_protected_sessions", lambda _: ((SESSION_ID, "测试团"),))
    profile = MagicMock(side_effect=ValueError(hint) if issue == "public" else None)
    monkeypatch.setattr("coc_runner.launcher_player_gateway.require_windows_private_player_network", profile)
    probe = MagicMock(side_effect=ValueError(hint) if issue == "port" else None)
    monkeypatch.setattr("coc_runner.launcher_player_gateway.validate_player_bind", probe)
    root = MagicMock()
    root.wait_window.side_effect = lambda _: ttk.Button.call_args.kwargs["command"]()

    selected = select_player_gateway(root, certificate.parent / "unused.sqlite")

    if issue == "none":
        assert selected == PlayerGatewaySelection(LanInvestigatorAccess(SESSION_ID, HOST, 8443), certificate, key)
        dialog.destroy.assert_called_once()
        messagebox.showwarning.assert_not_called()
    else:
        assert selected is None
        dialog.destroy.assert_not_called()
        messagebox.showwarning.assert_called_once()
        assert messagebox.showwarning.call_args.args[0] == "没有开放玩家入口"
        assert hint in messagebox.showwarning.call_args.args[1]
    profile.assert_called_once_with(host)
    if issue in {"certificate", "public"}:
        probe.assert_not_called()
    else:
        probe.assert_called_once_with(LanInvestigatorAccess(SESSION_ID, HOST, 8443))


def test_default_application_does_not_enable_guest_authority(table) -> None:
    keeper, _, _ = table
    assert keeper.get(ORIGIN + JOIN).status_code == 403
    assert keeper.get(f"{LOCAL_ORIGIN}/app/sessions").status_code == 200


def test_launcher_lists_only_on_demand_and_selection_only_fills_the_host(monkeypatch: pytest.MonkeyPatch) -> None:
    host = MagicMock()
    session_combo, address_combo = MagicMock(), MagicMock()
    ttk = MagicMock()
    ttk.Combobox.side_effect = [session_combo, address_combo]
    address_combo.current.return_value = 1
    dialog = MagicMock()
    fake_tk = SimpleNamespace(
        Toplevel=MagicMock(return_value=dialog), ttk=ttk, filedialog=MagicMock(), messagebox=MagicMock(),
        StringVar=MagicMock(side_effect=[host, MagicMock(), MagicMock(), MagicMock()]), BooleanVar=MagicMock(),
    )
    monkeypatch.setitem(sys.modules, "tkinter", fake_tk)
    monkeypatch.setattr("coc_runner.launcher_player_gateway.playable_protected_sessions", lambda _: ((SESSION_ID, "测试团"),))
    inventory = MagicMock(return_value=(
        LocalPlayerAddress("192.168.1.12", "无线网络"), LocalPlayerAddress("10.0.0.9", "以太网"),
    ))
    monkeypatch.setattr("coc_runner.launcher_player_gateway.local_player_addresses", inventory)
    bind = MagicMock()
    monkeypatch.setattr("coc_runner.launcher_player_gateway.validate_player_bind", bind)

    def ui(_window: object) -> None:
        inventory.assert_not_called()
        read = next(call.kwargs["command"] for call in ttk.Button.call_args_list if call.kwargs["text"] == "列出本机地址")
        read()
        host.set.assert_not_called()
        address_combo.configure.assert_called_once_with(values=("无线网络 · 192.168.1.12", "以太网 · 10.0.0.9"), state="readonly")
        assert address_combo.bind.call_args.args[0] == "<<ComboboxSelected>>"
        address_combo.bind.call_args.args[1](None)
        host.set.assert_called_once_with("10.0.0.9")
        bind.assert_not_called()

    root = MagicMock()
    root.wait_window.side_effect = ui
    assert select_player_gateway(root, Path("unused.sqlite")) is None
    dialog.destroy.assert_not_called()


def test_windowed_player_runtime_supplies_streams_before_logging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    from coc_runner import lan_player_runtime, packaged_runtime

    streams = SimpleNamespace(stdout=None, stderr=None)
    monkeypatch.setattr(packaged_runtime, "sys", streams)
    monkeypatch.setattr("coc_runner.main.create_app", lambda *args, **kwargs: object())
    monkeypatch.setattr(lan_player_runtime, "validate_player_tls", lambda *args, **kwargs: None)
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", lambda host: None)
    monkeypatch.delenv("COC_RUNNER_PLAYER_READY_FILE", raising=False)

    def config(*_: object, **__: object) -> object:
        assert streams.stdout is not None and streams.stderr is not None
        assert isinstance(streams.stdout.isatty(), bool)
        assert isinstance(streams.stderr.isatty(), bool)
        return object()

    class Server:
        def __init__(self, _: object) -> None:
            self.started = False

        def run(self) -> None:
            self.started = True

    monkeypatch.setattr(uvicorn, "Config", config)
    monkeypatch.setattr(uvicorn, "Server", Server)
    try:
        options = LanInvestigatorAccess(SESSION_ID, HOST, 8443)
        assert lan_player_runtime.run_player_runtime(
            options, certificate=tmp_path / "cert.pem", key=tmp_path / "key.pem",
        ) == 0
    finally:
        for stream in (streams.stdout, streams.stderr):
            if stream is not None:
                stream.close()


def test_guest_never_enters_keeper_or_another_session_even_with_a_valid_role_cookie(table) -> None:
    keeper, guest, path = table
    assert playable_protected_sessions(path) == ((SESSION_ID, "迷雾中的旅店"),)
    initial = guest.get(JOIN)
    assert initial.status_code == 200 and "此地址只供调查员加入本团" in initial.text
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
                 "/app/local-ai", "/app/setup", "/app/scenarios/new", "/app/knowledge", "/playtest/sessions",
                 f"/sessions/{SESSION_ID}/state", SESSION + "/investigator/investigator-2",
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
        assert "请求来源不受信任" in rejected.text
        assert not rejected.headers.get("set-cookie")
    correct_code = code(keeper, "investigator-1")
    wrong_code = ("1" if correct_code.startswith("0") else "0") + correct_code[1:]
    refused_code = guest.post(JOIN, data={"code": wrong_code}, headers={"origin": ORIGIN}, follow_redirects=False)
    assert refused_code.status_code == 403 and "加入码无效" in refused_code.text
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
            for suffix in ("", "/live", "/case-history", "/recap", "/character-card.json", "/investigation-map.json", "/recap/export?format=json"):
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
                               headers={"origin": ORIGIN, "x-coc-action-receipt": "1"}, follow_redirects=False)
            assert good.status_code == 201, good.text[:800]
            assert good.json()["viewer_id"] == f"investigator-{i}"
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
