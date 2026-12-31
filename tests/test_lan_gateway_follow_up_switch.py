from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Callable

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.launcher_player_gateway import (
    PlayerGatewayHandoff, PlayerGatewaySelection, handoff_player_gateway, plan_player_gateway_handoff,
    record_player_gateway_certificate,
)
from coc_runner.main import create_app
from tests.test_follow_up_browser_reentry import BUTTON, CONTINUE, join_with_code
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form


def _campaign(tmp_path: Path) -> tuple[Path, Settings]:
    database = tmp_path / "local-data" / "campaigns.sqlite"
    database.parent.mkdir()
    return database, Settings(db_url=f"sqlite:///{database.as_posix()}", local_llm_enabled=False)


def _selection(session_id: str) -> PlayerGatewaySelection:
    return PlayerGatewaySelection(
        LanInvestigatorAccess(session_id, "192.168.24.8", 8443), Path("test.pem"), Path("test-key.pem"), "same-cert",
    )


def _guest(settings: Settings, gateway: PlayerGatewaySelection) -> TestClient:
    return TestClient(
        create_app(settings, investigator_guest=gateway.access), base_url=f"https://{gateway.access.authority}",
        client=("192.168.24.15", 42000),
    )


def test_same_endpoint_handoff_closes_source_before_opening_only_the_saved_successor(tmp_path: Path, monkeypatch) -> None:
    database, settings = _campaign(tmp_path)
    monkeypatch.setattr("coc_runner.launcher_player_gateway._validate_handoff_endpoint", lambda _: None)
    with TestClient(create_app(settings)) as keeper, ExitStack() as old_gate, ExitStack() as next_gate:
        source = _completed_source(keeper, 4)
        current = _selection(source)
        with pytest.raises(ValueError, match="还没有下一场"):
            plan_player_gateway_handoff(database, current)
        child = _create_follow_up(keeper, source, _form(keeper, source) | {
            "previous_browser_join_allowed": "true", "roster_investigator-3": "retire",
            "retirement_reason_investigator-3": "按本人决定回乡休息。", "roster_change_confirmed": "true",
            "replacement_1_name": "新加入的调查员",
        })
        repository = keeper.app.state.session_service.repository
        initial = repository.get(child)
        retired = old_gate.enter_context(_guest(settings, current))
        player = old_gate.enter_context(_guest(settings, current))
        origin = f"https://{current.access.authority}"
        join_with_code(keeper, player, source, "investigator-1", origin)
        join_with_code(keeper, retired, source, "investigator-3", origin)
        cookies = tuple(player.cookies.jar)
        retired_cookies = tuple(retired.cookies.jar)
        child_root = f"/app/sessions/{child}"
        old_root = f"/app/sessions/{source}"
        assert player.get(child_root + "/join").status_code == 403
        assert player.get(old_root + "/investigator/investigator-1").status_code == 200
        order: list[str] = []
        opened: list[PlayerGatewaySelection] = []

        def confirm(plan: PlayerGatewayHandoff) -> bool:
            assert plan.next_title == "外港仓库的回信"
            assert plan.next_gateway.access.authority == current.access.authority
            assert plan.next_gateway.certificate == current.certificate and plan.next_gateway.key == current.key
            assert plan.previous_browser_join_allowed
            order.append("confirmed")
            return True

        def close() -> None:
            order.append("closed")
            old_gate.close()

        def open_successor(gateway: PlayerGatewaySelection) -> None:
            assert order == ["confirmed", "closed"]
            order.append("opened")
            opened.append(gateway)

        assert handoff_player_gateway(database, current, confirm=confirm, still_current=lambda: True,
                                      stop=close, start=open_successor)
        assert order == ["confirmed", "closed", "opened"]
        (gateway,) = opened
        assert gateway.access.session_id == child
        continued = next_gate.enter_context(_guest(settings, gateway))
        left = next_gate.enter_context(_guest(settings, gateway))
        for previous in cookies:
            continued.cookies.jar.set_cookie(previous)
        for previous in retired_cookies:
            left.cookies.jar.set_cookie(previous)
        assert BUTTON not in left.get(gateway.access.join_path).text
        assert left.post(gateway.access.join_path, data=CONTINUE, headers={"origin": origin}).status_code == 403
        assert BUTTON in continued.get(gateway.access.join_path).text
        assert continued.get(child_root + "/investigator/investigator-1").status_code == 403
        joined = continued.post(gateway.access.join_path, data=CONTINUE, headers={"origin": origin},
                                follow_redirects=False)
        assert joined.status_code == 303
        assert continued.get(joined.headers["location"]).status_code == 200
        assert "两张凭条时间不同" in continued.get(joined.headers["location"] + "/case-history").text
        assert continued.get(old_root + "/investigator/investigator-1").status_code == 403
        assert continued.get(child_root + "/keeper").status_code == 403
        assert continued.get(child_root + "/investigator/investigator-2").status_code == 403
        assert repository.get(child) == initial


@pytest.mark.parametrize("interruption", ["cancel", "stale-save", "network", "certificate", "listener"])
def test_handoff_cancels_without_stopping_or_starting_either_listener(tmp_path: Path, monkeypatch, interruption: str) -> None:
    database, settings = _campaign(tmp_path)
    network_allowed = True
    fingerprint = "same-cert"
    ready = True

    def validate(selection: PlayerGatewaySelection) -> None:
        if not network_allowed:
            raise ValueError("not a private network")
        if fingerprint != selection.certificate_sha256:
            raise ValueError("证书文件已变化")

    monkeypatch.setattr("coc_runner.launcher_player_gateway._validate_handoff_endpoint", validate)
    with TestClient(create_app(settings)) as keeper:
        source = _completed_source(keeper)
        current = _selection(source)
        child = _create_follow_up(keeper, source, _form(keeper, source))
        actions: list[PlayerGatewaySelection | str] = []

        def confirm(plan: PlayerGatewayHandoff) -> bool:
            nonlocal network_allowed, fingerprint, ready
            assert not plan.previous_browser_join_allowed
            if interruption == "stale-save":
                service = keeper.app.state.session_service
                saved = service.repository.get(child)
                service.update_keeper_session_lifecycle(child, UpdateSessionLifecycleRequest(
                    operator_id=saved.keeper_id, target_status=SessionStatus.ACTIVE,
                    expected_state_version=saved.state_version,
                ))
            elif interruption == "network":
                network_allowed = False
            elif interruption == "certificate":
                fingerprint = "changed-cert"
            elif interruption == "listener":
                ready = False
            return interruption != "cancel"

        switch: Callable[[], bool] = lambda: handoff_player_gateway(
            database, current, confirm=confirm, still_current=lambda: ready,
            stop=lambda: actions.append("stop"), start=actions.append,
        )
        if interruption == "cancel":
            assert not switch()
        else:
            with pytest.raises(ValueError, match="你确认的时候情况变了|not a private network|证书文件已变化"):
                switch()
        assert actions == []


def test_unready_or_unfinished_entry_never_reaches_confirmation(tmp_path: Path, monkeypatch) -> None:
    database, settings = _campaign(tmp_path)
    with TestClient(create_app(settings)) as keeper:
        source = _completed_source(keeper)
        child = _create_follow_up(keeper, source, _form(keeper, source))
        calls: list[object] = []
        monkeypatch.setattr("coc_runner.launcher_player_gateway._validate_handoff_endpoint", calls.append)
        for gateway, running, message in ((_selection(source), False, "玩家入口还没开好"), (_selection(child), True, "这一场还没结束")):
            with pytest.raises(ValueError, match=message):
                handoff_player_gateway(database, gateway, confirm=lambda plan: bool(calls.append(plan)),
                                       still_current=lambda: running, stop=lambda: calls.append("stop"), start=calls.append)
        assert not calls


def test_handoff_will_not_reuse_a_certificate_replaced_at_the_same_path(tmp_path: Path, monkeypatch) -> None:
    database, settings = _campaign(tmp_path)
    cert = tmp_path / "selected.pem"
    cert.write_bytes(b"synthetic first certificate identity")
    allow_network = "coc_runner.launcher_player_gateway.require_windows_private_player_network"
    tls_check = "coc_runner.lan_player_runtime.validate_player_tls"
    monkeypatch.setattr(allow_network, lambda _: None)
    monkeypatch.setattr(tls_check, lambda *_, **__: None)
    with TestClient(create_app(settings)) as keeper:
        source = _completed_source(keeper)
        _create_follow_up(keeper, source, _form(keeper, source))
        access = _selection(source).access
        current = record_player_gateway_certificate(PlayerGatewaySelection(access, cert, tmp_path / "unused-key.pem"))
        cert.write_bytes(b"synthetic replacement certificate identity")
        calls: list[object] = []
        with pytest.raises(ValueError, match="证书和私钥要选两个不同的文件"):
            handoff_player_gateway(database, current, confirm=lambda plan: bool(calls.append(plan)),
                                   still_current=lambda: True, stop=lambda: calls.append("stop"), start=calls.append)
        assert not calls
