from __future__ import annotations

import errno
from pathlib import Path
import socket
import ssl

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.local_server import ParentWatch, RunRecord, serve_supervised
from coc_runner.windows_player_network import require_windows_private_player_network


def _verify_player_certificate(server: ssl.SSLContext, certificate: Path, host: str) -> None:
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Test only the selected certificate's identity, validity, and TLS suitability.
    # A player's browser still needs to trust the certificate independently.
    client.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    client.load_verify_locations(cafile=str(certificate))
    client_in, client_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    server_in, server_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    endpoints = (
        (client.wrap_bio(client_in, client_out, server_hostname=host), client_out, server_in),
        (server.wrap_bio(server_in, server_out, server_side=True), server_out, client_in),
    )
    finished: set[ssl.SSLObject] = set()
    for _ in range(8):
        for endpoint, outgoing, incoming in endpoints:
            if endpoint not in finished:
                try:
                    endpoint.do_handshake()
                except ssl.SSLWantReadError:
                    pass
                else:
                    finished.add(endpoint)
            if outgoing.pending:
                incoming.write(outgoing.read())
        if len(finished) == len(endpoints):
            return
    raise ssl.SSLError("The in-memory TLS handshake did not complete")


def validate_player_tls(certificate: Path, key: Path, *, host: str) -> None:
    if not certificate.is_file() or not key.is_file() or certificate.resolve() == key.resolve():
        raise ValueError("证书和私钥要选两个不同的文件。")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(str(certificate), str(key), password=lambda: "")
    except (ssl.SSLError, OSError) as exc:
        raise ValueError("这对证书和私钥用不了：可能不配对，或者设了密码。") from exc
    try:
        _verify_player_certificate(context, certificate, host)
    except ssl.SSLCertVerificationError as exc:
        raise ValueError(f"这张证书不能用在 {host}，或者已经过期。") from exc
    except (ssl.SSLError, OSError) as exc:
        raise ValueError("这张证书用不了，请换一张。") from exc


def listen_for_players(access: LanInvestigatorAccess) -> socket.socket:
    """Take exactly the chosen address and port, without touching the firewall."""
    endpoint = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        endpoint.bind((access.host, access.port))
    except OSError as exc:
        endpoint.close()
        error = getattr(exc, "winerror", None) or exc.errno
        if error in {errno.EADDRNOTAVAIL, 10049}:
            message = "这个地址不是这台电脑的。请从列表里重新选。"
        elif error in {errno.EADDRINUSE, 10048}:
            message = f"端口 {access.port} 有别的程序在用。换一个端口再试。"
        elif error in {errno.EACCES, 10013}:
            message = f"系统不让用端口 {access.port}。换一个端口再试。"
        else:
            message = "这个地址暂时用不了。看看网络连着没有，再试一次。"
        raise ValueError(message) from exc
    return endpoint


def _network_still_trusted(host: str) -> bool:
    try:
        require_windows_private_player_network(host)
    except ValueError:
        return False
    return True


def serve_players(
    access: LanInvestigatorAccess, *, certificate: Path, key: Path, record: RunRecord, parent: ParentWatch | None,
) -> int:
    """Open one table's player pages, and nothing else, to a trusted home network."""
    def build() -> ASGIApp:
        from coc_runner.config import get_settings
        from coc_runner.main import create_app

        app = create_app(get_settings(), investigator_guest=access)

        async def trusted_player_app(scope: Scope, receive: Receive, send: Send) -> None:
            if scope["type"] == "http" and not _network_still_trusted(access.host):
                response = PlainTextResponse(
                    "主持人的网络变了，玩家入口已经关上。", status_code=503, headers={"Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return
            await app(scope, receive, send)

        return trusted_player_app

    try:
        require_windows_private_player_network(access.host)
        validate_player_tls(certificate, key, host=access.host)
        endpoint = listen_for_players(access)
    except ValueError as exc:
        record.write("failed", message=str(exc))
        return 1
    with endpoint:
        return serve_supervised(
            build, record=record, parent=parent, sockets=[endpoint],
            still_allowed=lambda: _network_still_trusted(access.host), proxy_headers=False, server_header=False,
            ssl_certfile=str(certificate), ssl_keyfile=str(key), ssl_keyfile_password="",
            ssl_version=ssl.PROTOCOL_TLS_SERVER, timeout_keep_alive=5, timeout_graceful_shutdown=2,
            limit_concurrency=32,
        )
