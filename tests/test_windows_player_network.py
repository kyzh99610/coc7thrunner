import asyncio
import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.responses import PlainTextResponse

from coc_runner import lan_player_runtime, windows_player_network
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.local_server import RunRecord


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
        with pytest.raises(ValueError, match="不能|不开放|公用"):
            windows_player_network.require_windows_private_player_network(_GUEST.host)
    assert all(call.args == (_GUEST.host,) for call in probe.call_args_list)


def test_an_untrusted_network_starts_no_application_and_no_listener(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    refuse = Mock(side_effect=ValueError("公用网络"))
    unexpected = Mock(side_effect=AssertionError("nothing may start on an untrusted network"))
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", refuse)
    for name in ("validate_player_tls", "listen_for_players", "serve_supervised"):
        monkeypatch.setattr(lan_player_runtime, name, unexpected)
    record = RunRecord(tmp_path / "players.json")
    assert lan_player_runtime.serve_players(
        _GUEST, certificate=tmp_path / "cert", key=tmp_path / "key", record=record, parent=None) == 1
    assert record.read() == {"state": "failed", "message": "公用网络"}
    unexpected.assert_not_called()


def test_a_changed_network_refuses_every_further_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    trusted = True
    accepted: list[str] = []
    options: dict[str, object] = {}

    def network(host: str) -> None:
        assert host == _GUEST.host
        if not trusted:
            raise ValueError("公用网络")

    async def app(scope, receive, send) -> None:
        accepted.append(scope["path"])
        await PlainTextResponse("behind the real role gate")(scope, receive, send)

    def serve(build, **given: object) -> int:
        nonlocal trusted
        options.update(given)

        async def exercise() -> None:
            nonlocal trusted
            async with AsyncClient(transport=ASGITransport(app=build()), base_url="http://test") as client:
                assert (await client.get("/app/sessions/session-local/join")).status_code == 200
                trusted = False
                closed = await client.post("/not-an-authorized-action")
                assert closed.status_code == 503 and closed.headers["cache-control"] == "no-store"
                assert "网络变了" in closed.text

        assert given["still_allowed"]()
        asyncio.run(exercise())
        assert not given["still_allowed"]()
        return 0

    monkeypatch.setattr(lan_player_runtime, "validate_player_tls", Mock())
    monkeypatch.setattr(lan_player_runtime, "listen_for_players", lambda access: Mock(__enter__=Mock(), __exit__=Mock(return_value=None)))
    monkeypatch.setattr(lan_player_runtime, "require_windows_private_player_network", network)
    monkeypatch.setattr(lan_player_runtime, "serve_supervised", serve)
    monkeypatch.setattr("coc_runner.main.create_app", lambda *args, **kwargs: app)
    assert lan_player_runtime.serve_players(
        _GUEST, certificate=tmp_path / "cert", key=tmp_path / "key", record=RunRecord(tmp_path / "p.json"), parent=None) == 0
    assert accepted == ["/app/sessions/session-local/join"]
    assert options["proxy_headers"] is False and options["server_header"] is False
