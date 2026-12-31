"""The launcher window itself, drawn by the real Tk but kept invisible."""

from collections.abc import Callable
import gc
from pathlib import Path
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from coc_runner import launcher_players_dialog as dialog
from coc_runner import launcher_window as window
from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.launcher_player_addresses import LocalPlayerAddress
from coc_runner.launcher_player_gateway import PlayerGatewaySelection
from coc_runner.launcher_player_tls import LocalPlayerCertificate, PlayerCertificateRenewalRequired
from coc_runner.launcher_saves import SavesSummary
from coc_runner.windows_player_network import NetworkIsPublic


ACCESS = LanInvestigatorAccess("session-one", "192.168.1.20", 8443)


class FakeService:
    """Behaves like a background process that needs one look to be ready."""

    def __init__(self, _root: Path) -> None:
        self.state, self.problem, self.port = "stopped", "", 8000
        self.fails_with = ""
        self.opened: list[str] = []
        self.selection: PlayerGatewaySelection | None = None
        self.log_path = _root / "no.log"

    def start(self, selection: PlayerGatewaySelection | None = None) -> bool:
        self.selection, self.state = selection, "starting"
        return True

    def poll(self) -> str:
        if self.state == "starting":
            self.state, self.problem = ("failed", self.fails_with) if self.fails_with else ("running", "")
        return self.state

    def stop(self) -> None:
        self.state, self.selection = "stopped", None

    def address(self, path: str = "/app/sessions") -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def open(self, path: str) -> bool:
        self.opened.append(path)
        return True

    @property
    def invite_url(self) -> str:
        return self.selection.access.invite_url if self.selection and self.state == "running" else ""


@pytest.fixture(autouse=True)
def let_go_of_tk():
    """Tk must be let go in the thread that made it, or a later test's thread takes the whole run down."""
    yield
    gc.collect()


@pytest.fixture
def unseen(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("Tk", "Toplevel"):
        real = getattr(tk, name)

        class Unseen(real):
            def __init__(self, *args: object, **kwargs: object) -> None:
                super().__init__(*args, **kwargs)
                self.attributes("-alpha", 0.0)

        monkeypatch.setattr(tk, name, Unseen)


@pytest.fixture
def app(unseen: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(window, "KeeperService", FakeService)
    monkeypatch.setattr(window, "PlayerEntrance", FakeService)
    monkeypatch.setattr(window, "keep_daily_backup", lambda _root: None)
    monkeypatch.setattr(window, "messagebox", MagicMock())
    monkeypatch.setattr(window, "summarize_saves", lambda _root: SavesSummary(1, "旧灯塔", None))
    launcher = window.LauncherWindow(tmp_path)
    yield launcher
    if launcher.keeper.state != "gone":
        launcher.root.destroy()
    launcher.__dict__.clear()


def wait(app: window.LauncherWindow, until: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not until():
        assert time.monotonic() < deadline
        app.root.update()
        time.sleep(0.01)


def texts(app: window.LauncherWindow) -> set[str]:
    """What someone would see: only widgets that are really placed in the window."""
    found: set[str] = set()

    def look(widget: tk.Misc) -> None:
        for child in widget.winfo_children():
            if child.winfo_manager():
                if child.winfo_class() in {"TButton", "TLabel"}:
                    found.add(str(child.cget("text")))
                look(child)

    app.root.update()
    look(app.root)
    return found


def test_a_first_visit_offers_a_new_table_and_a_later_one_continues(app, monkeypatch) -> None:
    assert {"继续跑团", "开新团", "试玩一局", "现在备份", "开放…"} <= texts(app)
    assert "上次玩的是《旧灯塔》，一共 1 个团。" in app.saves_text.get()
    monkeypatch.setattr(window, "summarize_saves", lambda _root: SavesSummary(0, "", None))
    app._look_at_saves()
    shown = texts(app)
    assert {"开新团", "试玩一局"} <= shown and "继续跑团" not in shown and "停下" not in shown
    app._main.invoke()
    wait(app, lambda: app.keeper.opened == ["/app/setup"])


def test_the_browser_opens_when_the_table_is_ready_and_again_on_request(app) -> None:
    app._main.invoke()
    wait(app, lambda: bool(app.keeper.opened))
    assert app.keeper.opened == ["/app/sessions"] and "停下" in texts(app)
    app._sample.invoke()
    assert app.keeper.opened[-1] == "/app/setup?sample=1"
    app.keeper.open = lambda path: False
    app._main.invoke()
    app._show()
    assert "网址已经复制好了" in app.status_text.get()
    assert app.root.clipboard_get() == "http://127.0.0.1:8000/app/sessions"
    app._address.invoke()
    app._show()
    assert "别发给玩家" in app.status_text.get()
    app._stop.invoke()
    wait(app, lambda: app.keeper.state == "stopped" and not app._busy)
    assert "停下" not in texts(app)


def test_a_failed_start_says_why_and_can_be_tried_again(app) -> None:
    app.keeper.fails_with = "存档读不出来了。"
    app._main.invoke()
    wait(app, lambda: app.keeper.state == "failed")
    assert app.status_text.get() == "存档读不出来了。" and str(app._status.cget("style")) == "Bad.TLabel"
    assert not app.keeper.opened and str(app._main.cget("state")) == "normal"
    app.keeper.fails_with = ""
    app._main.invoke()
    wait(app, lambda: app.keeper.opened == ["/app/sessions"])


def test_players_get_a_link_only_while_the_table_is_open(app, monkeypatch, tmp_path: Path) -> None:
    asked = MagicMock(return_value=PlayerGatewaySelection(ACCESS, tmp_path / "cert", tmp_path / "key"))
    monkeypatch.setattr(window, "ask_who_may_join", asked)
    app._let_in.invoke()
    asked.assert_not_called()
    window.messagebox.showinfo.assert_called_once()
    app._main.invoke()
    wait(app, lambda: app.keeper.state == "running")
    app._let_in.invoke()
    wait(app, lambda: app.players.state == "running")
    shown = texts(app)
    assert {"复制链接", "存一份证书…", "换到下一场…", "关闭入口"} <= shown and "开放…" not in shown
    app._copy.invoke()
    assert app.root.clipboard_get() == ACCESS.invite_url == app.invite.get()
    # The keeper's service ending takes the players' entrance with it.
    app.keeper.state, app.keeper.problem = "failed", "服务自己停了。"
    wait(app, lambda: app.players.state == "stopped" and not app._busy)
    assert "开放…" in texts(app) and app.invite.get() == ""


def test_a_refused_entrance_explains_itself_and_opens_nothing(app, monkeypatch) -> None:
    monkeypatch.setattr(window, "ask_who_may_join", MagicMock(side_effect=ValueError("还没有能加入的团。")))
    app.keeper.state = "running"
    app._let_in.invoke()
    assert window.messagebox.showwarning.call_args.args[1] == "还没有能加入的团。"
    assert app.players.state == "stopped"


def test_restoring_asks_first_and_stops_the_table(app, monkeypatch, tmp_path: Path) -> None:
    chosen = MagicMock(return_value=None)
    monkeypatch.setattr(window, "choose_backup", chosen)
    app.keeper.state = "running"
    window.messagebox.askokcancel.return_value = False
    app.restore()
    assert app.keeper.state == "running"
    window.messagebox.askokcancel.return_value = True
    app.restore()
    wait(app, lambda: chosen.called)
    assert app.keeper.state == "stopped"
    window.messagebox.askyesno.assert_not_called()


def test_closing_stops_everything_but_asks_while_a_game_is_open(app) -> None:
    app.keeper.state = app.players.state = "running"
    window.messagebox.askokcancel.return_value = False
    app.close()
    assert app.keeper.state == "running"
    window.messagebox.askokcancel.return_value = True
    app.close()
    assert app.keeper.state == app.players.state == "stopped"
    app.keeper.state = "gone"


def press(box: tk.Misc, text: str) -> None:
    for child in box.winfo_children():
        if child.winfo_class() == "TButton" and child.cget("text") == text:
            child.invoke()
            return
        if child.winfo_exists():
            press(child, text)


@pytest.fixture
def ask(unseen: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Runs the dialog and presses its buttons; every check behind them can be made to refuse."""
    checks = SimpleNamespace(
        messagebox=MagicMock(), network=MagicMock(), certificate=MagicMock(), listen=MagicMock(),
        tls=MagicMock(return_value=LocalPlayerCertificate(tmp_path / "cert.pem", tmp_path / "key.pem", b"der")),
    )
    monkeypatch.setattr(dialog, "messagebox", checks.messagebox)
    monkeypatch.setattr(dialog, "require_windows_private_player_network", checks.network)
    monkeypatch.setattr(dialog, "validate_player_tls", checks.certificate)
    monkeypatch.setattr(dialog, "listen_for_players", checks.listen)
    monkeypatch.setattr(dialog, "prepare_local_player_certificate", checks.tls)
    monkeypatch.setattr(dialog, "playable_protected_sessions", lambda _db: (("session-one", "旧灯塔"), ("session-two", "雾港")))
    monkeypatch.setattr(dialog, "local_player_addresses", lambda: (
        LocalPlayerAddress("10.0.0.9", "虚拟网卡"), LocalPlayerAddress("192.168.1.20", "无线网络")))
    monkeypatch.setattr(dialog, "windows_network_kind", lambda host: "private" if host == "192.168.1.20" else "unknown")
    root = window.new_window()

    def run(*buttons: str) -> PlayerGatewaySelection | None:
        def drive() -> None:
            box = next(child for child in root.winfo_children() if child.winfo_class() == "Toplevel")
            for text in buttons:
                press(box, text)

        root.after(50, drive)
        return dialog.ask_who_may_join(root, tmp_path / "local-data" / "campaigns.sqlite", window.LIGHT)

    run.checks = checks
    yield run
    root.destroy()


def test_the_first_choice_is_the_home_network_with_a_certificate_made_for_it(ask, tmp_path: Path) -> None:
    selected = ask("开放给玩家")
    assert selected == PlayerGatewaySelection(ACCESS, tmp_path / "cert.pem", tmp_path / "key.pem")
    ask.checks.tls.assert_called_once_with(tmp_path / "local-data", "192.168.1.20")
    ask.checks.listen.return_value.close.assert_called_once()
    ask.checks.messagebox.showwarning.assert_not_called()


@pytest.mark.parametrize("refused_by", ["network", "certificate", "listen"])
def test_a_refusal_keeps_the_dialog_open_for_another_try(ask, refused_by: str) -> None:
    getattr(ask.checks, refused_by).side_effect = ValueError("端口 8443 有别的程序在用。")
    assert ask("开放给玩家", "算了") is None
    ask.checks.messagebox.showwarning.assert_called_once()
    assert ask.checks.messagebox.showwarning.call_args.args[1] == "端口 8443 有别的程序在用。"


def test_a_public_network_offers_the_windows_setting_and_makes_no_certificate(ask, monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(dialog.os, "startfile", opened.append, raising=False)
    ask.checks.network.side_effect = NetworkIsPublic("公用")
    ask.checks.messagebox.askyesno.return_value = True
    assert ask("开放给玩家", "算了") is None
    assert opened == ["ms-settings:network-status"]
    ask.checks.tls.assert_not_called()


@pytest.mark.parametrize("agreed", [False, True])
def test_an_expired_certificate_is_replaced_only_after_asking(ask, agreed: bool) -> None:
    fresh = ask.checks.tls.return_value
    ask.checks.tls.side_effect = [PlayerCertificateRenewalRequired("过期了"), fresh]
    ask.checks.messagebox.askyesno.return_value = agreed
    selected = ask("开放给玩家", "算了")
    assert (selected is not None) == agreed
    assert ask.checks.tls.call_count == 1 + agreed
    if agreed:
        assert ask.checks.tls.call_args.kwargs == {"renew": True}


def test_no_table_to_join_is_said_before_any_dialog(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(dialog, "playable_protected_sessions", lambda _db: ())
    with pytest.raises(ValueError, match="还没有能加入的团"):
        dialog.ask_who_may_join(MagicMock(), tmp_path / "none.sqlite", window.LIGHT)


@pytest.mark.parametrize("text", ["", "80", "65536", "８４４３", "8443x", "-8443", "084430"])
def test_only_a_plain_high_port_is_accepted(text: str) -> None:
    with pytest.raises(ValueError, match="1024 到 65535"):
        dialog.chosen_port(text)
    assert dialog.chosen_port(" 9000 ") == 9000
