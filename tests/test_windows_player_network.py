import asyncio
import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.responses import PlainTextResponse

from coc_runner import lan_player_runtime, windows_player_network
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess


_GUEST = LanInvestigatorAccess("session-local", "192.168.1.9", 8443)


@pytest.mark.skipif(os.name != "nt", reason="Windows network categories")
@pytest.mark.parametrize(("categories", "classification"), [
    ((1,), "private"), ((0,), "public"), ((2,), "domain"), ((), "unknown"), ((3,), "unknown"), ((0, 1), "unknown"),
])
def test_only_unambiguous_private_windows_network_is_allowed(
    categories: tuple[int, ...], classification: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe = Mock(return_value=categories)
    monkeypatch.setattr(windows_player_network, "_windows_categories", probe)
    assert windows_player_network.windows_network_kind(_GUEST.host) == classification
    if classification == "private":
        windows_player_network.require_windows_private_player_network(_GUEST.host)
    else:
        with pytest.raises(ValueError, match="未开放玩家入口"):
            windows_player_network.require_windows_private_player_network(_GUEST.host)
    assert all(call.args == (_GUEST.host,) for call in probe.call_args_list)


@pytest.mark.parametrize("message", ["公用网络", "无法确认专用网络"])
def test_nonprivate_address_prevents_app_creation_or_listening(
    message: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    tls = Mock()
    private = Mock(side_effect=ValueError(message))
    create_app = Mock(side_effect=AssertionError("No application access or socket on non-private networks"))
    monkeypatch.setattr(lan_player_runtime, "validate_player_tls", tls)
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", private)
    monkeypatch.setattr("coc_runner.main.create_app", create_app)
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    with pytest.raises(ValueError, match=message):
        lan_player_runtime.run_player_runtime(_GUEST, certificate=cert, key=key)
    tls.assert_not_called()
    private.assert_called_once_with(_GUEST.host)
    create_app.assert_not_called()


def test_private_profile_change_refuses_requests_and_stops_gateway(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_now = True
    accepted: list[str] = []

    def guard(host: str) -> None:
        assert host == _GUEST.host
        if not private_now:
            raise ValueError("Windows 公用网络")

    async def app(scope, receive, send) -> None:
        accepted.append(scope["path"])
        await PlainTextResponse("only behind the real role gate")(scope, receive, send)

    class Server:
        def __init__(self, config) -> None:
            self.app = config
            self.started = False
            self.should_exit = False

        async def startup(self, sockets=None) -> None:
            self.started = True

        async def on_tick(self, counter: int) -> bool:
            return self.should_exit

        def run(self) -> None:
            async def exercise() -> None:
                nonlocal private_now
                await self.startup()
                async with AsyncClient(transport=ASGITransport(app=self.app), base_url="http://test") as client:
                    response = await client.get("/app/sessions/session-local/join")
                    assert response.status_code == 200
                    private_now = False
                    closed = await client.post("/not-an-authorized-action")
                    assert closed.status_code == 503 and closed.headers["cache-control"] == "no-store"
                    assert "不再是 Windows 专用网络" in closed.text
                assert await self.on_tick(10)
            asyncio.run(exercise())

    monkeypatch.delenv("COC_RUNNER_PLAYER_READY_FILE", raising=False)
    monkeypatch.setattr(lan_player_runtime, "validate_player_tls", Mock())
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", guard)
    monkeypatch.setattr("coc_runner.main.create_app", lambda *args, **kwargs: app)
    monkeypatch.setattr("uvicorn.Config", lambda wrapped, **kwargs: wrapped)
    monkeypatch.setattr("uvicorn.Server", Server)
    assert lan_player_runtime.run_player_runtime(_GUEST, certificate=tmp_path/"cert", key=tmp_path/"key") == 0
    assert accepted == ["/app/sessions/session-local/join"]
