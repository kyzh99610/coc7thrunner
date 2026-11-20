from __future__ import annotations

from pathlib import Path
import os
import socket
import ssl

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.packaged_runtime import ensure_runtime_output_streams


def validate_player_tls(certificate: Path, key: Path) -> None:
    if not certificate.is_file() or not key.is_file() or certificate.resolve() == key.resolve():
        raise ValueError("请选择局域网 HTTPS 证书及独立的私钥文件。")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(str(certificate), str(key), password=lambda: "")
    except (ssl.SSLError, OSError) as exc:
        raise ValueError("证书与私钥无法配对、读取或已加密；没有打开玩家入口。") from exc


def run_player_runtime(settings: LanInvestigatorAccess, *, certificate: Path, key: Path) -> int:
    ensure_runtime_output_streams()
    import uvicorn

    from coc_runner.config import get_settings
    from coc_runner.main import create_app

    validate_player_tls(certificate, key)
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
