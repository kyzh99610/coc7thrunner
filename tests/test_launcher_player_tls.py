from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import os
from pathlib import Path
import ssl
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from coc_runner.lan_player_runtime import validate_player_tls
from coc_runner import launcher_player_gateway as gateway, launcher_player_tls as tls


HOST = "192.168.24.8"


@pytest.mark.skipif(os.name != "nt", reason="Uses Windows' in-memory certificate generator")
def test_windows_issues_a_reusable_single_ip_certificate_and_exports_only_public_material(tmp_path: Path) -> None:
    identity = tls.prepare_local_player_certificate(tmp_path, HOST)
    reused = tls.prepare_local_player_certificate(tmp_path, HOST)
    assert reused == identity
    assert set(identity.key.parent.iterdir()) == {identity.certificate, identity.key}
    leaf = ssl._ssl._test_decode_cert(str(identity.certificate))
    assert leaf["subjectAltName"] == (("IP Address", HOST),)
    assert leaf["subject"] == leaf["issuer"]
    assert ssl.cert_time_to_seconds(leaf["notAfter"]) - ssl.cert_time_to_seconds(leaf["notBefore"]) < 31 * 86400
    with pytest.raises(ValueError, match="证书对 192.168.24.9 无效"):
        validate_player_tls(identity.certificate, identity.key, host="192.168.24.9")
    target = tmp_path / "给玩家的公开证书.cer"
    identity.export_public(target)
    assert target.read_bytes() == identity.public_der
    assert b"PRIVATE KEY" not in identity.public_der
    assert identity.fingerprint == sha256(target.read_bytes()).hexdigest().upper()
    with pytest.raises(FileExistsError):
        identity.export_public(identity.key)
    assert b"BEGIN PRIVATE KEY" in identity.key.read_bytes()

    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(identity.certificate, identity.key)
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
    viewer = client.wrap_bio(client_in, client_out, server_hostname=HOST)
    host = server.wrap_bio(server_in, server_out, server_side=True)
    with pytest.raises(ssl.SSLWantReadError):
        viewer.do_handshake()
    server_in.write(client_out.read())
    with pytest.raises(ssl.SSLWantReadError):
        host.do_handshake()
    client_in.write(server_out.read())
    with pytest.raises(ssl.SSLCertVerificationError):
        viewer.do_handshake()


@pytest.mark.skipif(os.name != "nt", reason="Uses Windows file access checks")
def test_user_cannot_reuse_a_valid_identity_copied_without_its_private_acl(tmp_path: Path) -> None:
    original_dir = tmp_path / "original"
    original_dir.mkdir()
    identity = tls.prepare_local_player_certificate(original_dir, HOST)
    copied = tmp_path / "copy" / "player-tls" / HOST
    copied.mkdir(parents=True)
    (copied / "cert.pem").write_bytes(identity.certificate.read_bytes())
    (copied / "key.pem").write_bytes(identity.key.read_bytes())
    validate_player_tls(copied / "cert.pem", copied / "key.pem", host=HOST)
    copied_contents = {p.name: p.read_bytes() for p in copied.iterdir()}
    for confirm in (True, False):
        with pytest.raises(ValueError, match="当前 Windows 用户独占"):
            tls.prepare_local_player_certificate(tmp_path / "copy", HOST, renew=confirm)
    assert copied_contents == {p.name: p.read_bytes() for p in copied.iterdir()}
    assert identity == tls.prepare_local_player_certificate(original_dir, HOST)


def test_refused_storage_does_not_create_certificate_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    refusal = MagicMock(side_effect=ValueError("not a local drive"))
    monkeypatch.setattr(tls, "_require_local_drive", refusal)
    with pytest.raises(ValueError, match="not a local drive"):
        tls.prepare_local_player_certificate(tmp_path, HOST)
    refusal.assert_called_once_with(tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("host", ("127.0.0.1", "8.8.8.8", "192.168.24.8; echo x", "::1"))
def test_certificate_preparation_rejects_wrong_addresses_before_creating_files(tmp_path: Path, host: str) -> None:
    with pytest.raises(ValueError):
        tls.prepare_local_player_certificate(tmp_path, host)
    assert not list(tmp_path.iterdir())


def test_existing_linked_key_cannot_be_used_or_renewed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = tmp_path / "player-tls" / HOST
    saved.mkdir(parents=True)
    source = tmp_path / "unrelated.pem"
    source.write_bytes(b"untouched")
    os.link(source, saved / "key.pem")
    generate = MagicMock()
    monkeypatch.setattr(tls, "_generate", generate)
    for confirm in (True, False):
        with pytest.raises(ValueError, match="无法安全使用"):
            tls.prepare_local_player_certificate(tmp_path, HOST, renew=confirm)
    assert source.read_bytes() == (saved / "key.pem").read_bytes() == b"untouched"
    generate.assert_not_called()


def test_incomplete_issued_identity_is_not_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(stage: Path, host: str) -> None:
        assert host == HOST
        (stage / "key.pem").write_bytes(b"synthetic incomplete key")
        raise ValueError("injected issuer failure")

    monkeypatch.setattr(tls, "_generate", fail)
    with pytest.raises(ValueError, match="injected issuer failure"):
        tls.prepare_local_player_certificate(tmp_path, HOST)
    assert not list((tmp_path / "player-tls").iterdir())


def test_expired_pair_is_preserved_until_explicit_successful_renewal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = tmp_path / "player-tls" / HOST
    saved.mkdir(parents=True)
    (saved / "cert.pem").write_bytes(b"expired")
    (saved / "key.pem").write_bytes(b"prior key")

    def load(folder: Path, host: str) -> tls.LocalPlayerCertificate:
        assert host == HOST
        if folder == saved:
            raise ValueError("expired")
        return tls.LocalPlayerCertificate(folder / "cert.pem", folder / "key.pem", b"new-public-der")

    def generate(folder: Path, host: str) -> None:
        assert host == HOST
        (folder / "cert.pem").write_bytes(b"new cert")
        (folder / "key.pem").write_bytes(b"new key")

    monkeypatch.setattr(tls, "_load", load)
    monkeypatch.setattr(tls, "_generate", generate)
    monkeypatch.setattr(tls, "_require_private_key_access", lambda _: None)
    with pytest.raises(tls.PlayerCertificateRenewalRequired):
        tls.prepare_local_player_certificate(tmp_path, HOST)
    assert (saved / "key.pem").read_bytes() == b"prior key"
    current = tls.prepare_local_player_certificate(tmp_path, HOST, renew=True)
    retired, = saved.parent.glob("old-*")
    assert (retired / "key.pem").read_bytes() == b"prior key"
    assert current.key.read_bytes() == b"new key"


def test_launcher_can_export_public_identity_without_selecting_or_opening_a_player_gateway(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Field:
        def __init__(self, value: str) -> None:
            self.value = value
            self.watchers: list[Callable[..., None]] = []

        def get(self) -> str:
            return self.value

        def set(self, value: str) -> None:
            self.value = value
            for watcher in self.watchers:
                watcher("field", "", "write")

        def trace_add(self, mode: str, watcher: Callable[..., None]) -> None:
            assert mode == "write"
            self.watchers.append(watcher)

    host, port, cert, key = (Field(value) for value in (HOST, "8443", "", ""))
    ttk, messagebox, dialog, file_dialog, root = (MagicMock() for _ in range(5))
    fake_tk = SimpleNamespace(Toplevel=MagicMock(return_value=dialog), ttk=ttk, filedialog=file_dialog,
                              messagebox=messagebox, StringVar=MagicMock(side_effect=[host, port, cert, key]),
                              BooleanVar=MagicMock(return_value=SimpleNamespace(get=lambda: False)))
    monkeypatch.setitem(sys.modules, "tkinter", fake_tk)
    monkeypatch.setattr(gateway, "playable_protected_sessions", lambda _: (("session-local-test", "测试团"),))
    profile, bind = MagicMock(), MagicMock()
    monkeypatch.setattr(gateway, "require_windows_private_player_network", profile)
    monkeypatch.setattr(gateway, "validate_player_bind", bind)
    identity = tls.LocalPlayerCertificate(tmp_path / "cert.pem", tmp_path / "key.pem", b"fixture-public-der")
    issue = MagicMock(return_value=identity)
    monkeypatch.setattr(gateway, "prepare_local_player_certificate", issue)
    path = tmp_path / "public.cer"
    file_dialog.asksaveasfilename.return_value = str(path)
    buttons: dict[str, MagicMock] = {}

    def button(_frame: object, *, text: str, command: Callable[[], None]) -> MagicMock:
        buttons[text] = result = MagicMock()
        return result

    ttk.Button.side_effect = button

    def use_dialog(_window: object) -> None:
        commands = {call.kwargs["text"]: call.kwargs["command"] for call in ttk.Button.call_args_list}
        issue.assert_not_called()
        ttk.Combobox.return_value.current.assert_called_once_with(0)
        buttons["导出公开证书"].configure.assert_called_with(state="disabled")
        commands["准备本机证书"]()
        assert cert.get() == str(identity.certificate) and key.get() == str(identity.key)
        assert "尚未开放玩家入口" in messagebox.showinfo.call_args.args[0]
        buttons["导出公开证书"].configure.assert_called_with(state="normal")
        buttons["复制证书指纹"].configure.assert_called_with(state="normal")
        commands["导出公开证书"]()
        commands["复制证书指纹"]()
        dialog.clipboard_append.assert_called_once_with(identity.fingerprint)
        assert path.read_bytes() == identity.public_der
        host.set("192.168.24.9")
        buttons["导出公开证书"].configure.assert_called_with(state="disabled")
        buttons["复制证书指纹"].configure.assert_called_with(state="disabled")
        commands["导出公开证书"]()
        file_dialog.asksaveasfilename.assert_called_once()
        bind.assert_not_called()

    root.wait_window.side_effect = use_dialog
    assert gateway.select_player_gateway(root, tmp_path / "campaigns.sqlite") is None
    profile.assert_called_once_with(HOST)
    issue.assert_called_once_with(tmp_path, HOST)
    dialog.destroy.assert_not_called()
