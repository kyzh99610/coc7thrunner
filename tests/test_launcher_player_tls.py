from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import ssl
from unittest.mock import MagicMock

import pytest

from coc_runner.lan_player_runtime import validate_player_tls
from coc_runner import launcher_player_tls as tls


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
    with pytest.raises(ValueError, match="这张证书不能用在"):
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
        with pytest.raises(ValueError, match="以前的私钥别的账户也能读"):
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
        with pytest.raises(ValueError, match="证书存不进程序的文件夹"):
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
