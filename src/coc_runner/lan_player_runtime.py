from __future__ import annotations

from pathlib import Path
import os
import socket
import ssl

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.packaged_runtime import ensure_runtime_output_streams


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
        raise ValueError("请选择局域网 HTTPS 证书及独立的私钥文件。")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(str(certificate), str(key), password=lambda: "")
    except (ssl.SSLError, OSError) as exc:
        raise ValueError("证书与私钥无法配对、读取或已加密；没有打开玩家入口。") from exc
    try:
        _verify_player_certificate(context, certificate, host)
    except ssl.SSLCertVerificationError as exc:
        raise ValueError(f"证书对 {host} 无效。请核对证书的 IP 地址和有效期；没有打开玩家入口。") from exc
    except (ssl.SSLError, OSError) as exc:
        raise ValueError("无法用所选证书建立 HTTPS；请更换证书和私钥。没有打开玩家入口。") from exc


def run_player_runtime(settings: LanInvestigatorAccess, *, certificate: Path, key: Path) -> int:
    ensure_runtime_output_streams()
    import uvicorn

    from coc_runner.config import get_settings
    from coc_runner.main import create_app

    validate_player_tls(certificate, key, host=settings.host)
    ready = os.environ.get("COC_RUNNER_PLAYER_READY_FILE")
    target = Path(ready) if ready else None
    if target is not None and target.parent != Path.cwd() / ".tmp":
        raise ValueError("玩家入口准备文件超出本地临时目录。")

    class PlayerServer(uvicorn.Server):
        async def startup(self, sockets: list[socket.socket] | None = None) -> None:
            await super().startup(sockets=sockets)
            if self.started and target is not None:
                with target.open("x", encoding="ascii") as stream:
                    stream.write(str(os.getpid()))

    server = PlayerServer(uvicorn.Config(
        create_app(get_settings(), investigator_guest=settings), host=settings.host, port=settings.port,
        loop="asyncio", http="h11", ws="none", proxy_headers=False, access_log=False, log_level="warning",
        ssl_certfile=str(certificate), ssl_keyfile=str(key), ssl_keyfile_password="",
        ssl_version=ssl.PROTOCOL_TLS_SERVER,
        timeout_keep_alive=5, timeout_graceful_shutdown=5, limit_concurrency=32, server_header=False,
    ))
    server.run()
    return 0 if server.started else 1
