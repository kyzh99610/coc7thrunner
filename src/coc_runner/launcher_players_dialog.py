"""Asks which table to open to players on the same home network, and on which address."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.lan_player_runtime import listen_for_players, validate_player_tls
from coc_runner.launcher_player_addresses import LocalPlayerAddress, local_player_addresses
from coc_runner.launcher_player_gateway import PlayerGatewaySelection, playable_protected_sessions
from coc_runner.launcher_player_tls import (
    LocalPlayerCertificate, PlayerCertificateRenewalRequired, prepare_local_player_certificate,
)
from coc_runner.windows_player_network import NetworkIsPublic, require_windows_private_player_network, windows_network_kind


DEFAULT_PORT = 8443


def usable_addresses() -> tuple[LocalPlayerAddress, ...]:
    """Home networks first, so the first choice is nearly always the right one."""
    return tuple(sorted(local_player_addresses(), key=lambda option: windows_network_kind(option.host) != "private"))


def chosen_port(text: str) -> int:
    text = text.strip()
    if not text.isascii() or not text.isdecimal() or len(text) > 5 or not 1024 <= int(text) <= 65535:
        raise ValueError("端口请填 1024 到 65535 之间的数字。")
    return int(text)


def check_selection(access: LanInvestigatorAccess, certificate: Path, key: Path) -> PlayerGatewaySelection:
    require_windows_private_player_network(access.host)
    validate_player_tls(certificate, key, host=access.host)
    listen_for_players(access).close()
    return PlayerGatewaySelection(access, certificate, key)


def ask_who_may_join(root: tk.Tk, database: Path, colors: dict[str, str]) -> PlayerGatewaySelection | None:
    try:
        tables = playable_protected_sessions(database)
    except sqlite3.DatabaseError:
        raise ValueError("存档读不出来，没有开放。") from None
    if not tables:
        raise ValueError("还没有能加入的团。先开一个新团，写上玩家的名字。")
    addresses = usable_addresses()
    box = tk.Toplevel(root, background=colors["bg"])
    box.title("让玩家加入")
    box.transient(root)
    box.resizable(False, False)
    width = round(420 * box.winfo_fpixels("1i") / 96)
    frame = ttk.Frame(box, padding=20)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)
    ttk.Label(frame, text="玩家要和你连着同一个网络。主持台只有这台电脑能打开。", style="Muted.TLabel", wraplength=width).grid(
        sticky="w", pady=(0, 12))
    ttk.Label(frame, text="哪个团").grid(sticky="w")
    table = ttk.Combobox(frame, state="readonly", values=[title for _, title in tables], width=48)
    table.current(0)
    table.grid(sticky="ew", pady=(3, 12))
    ttk.Label(frame, text="这台电脑在网络里的地址").grid(sticky="w")
    labels = [option.label for option in addresses]
    address = ttk.Combobox(frame, values=labels)
    if labels:
        address.current(0)
    address.grid(sticky="ew", pady=(3, 4))
    ttk.Label(frame, style="Muted.TLabel", wraplength=width, text=(
        "不确定就用第一个。" if labels else "没有找到网络地址。连上 Wi-Fi 或网线再打开这个窗口。")).grid(sticky="w")

    more = ttk.Frame(frame)
    more.columnconfigure(0, weight=1)
    port, certificate, key = tk.StringVar(value=str(DEFAULT_PORT)), tk.StringVar(), tk.StringVar()
    ttk.Label(more, text="端口").grid(sticky="w", pady=(4, 0))
    ttk.Entry(more, textvariable=port, width=10).grid(sticky="w", pady=(3, 8))
    ttk.Label(more, style="Muted.TLabel", wraplength=width, text="证书会自动做好。已经有自己的证书才需要选：").grid(sticky="w")
    for title, field in (("选证书…", certificate), ("选私钥…", key)):
        row = ttk.Frame(more)
        row.grid(sticky="ew", pady=(4, 0))
        row.columnconfigure(1, weight=1)

        def choose(field: tk.StringVar = field, title: str = title) -> None:
            picked = filedialog.askopenfilename(
                parent=box, title=title.rstrip("…"), filetypes=(("PEM", "*.pem"), ("所有文件", "*.*")))
            if picked:
                field.set(picked)

        ttk.Button(row, text=title, command=choose).grid(row=0, column=0)
        ttk.Entry(row, textvariable=field, state="readonly").grid(row=0, column=1, sticky="ew", padx=(8, 0))
    toggle = ttk.Button(frame, text="更多选项", style="Link.TButton")
    toggle.grid(sticky="w", pady=(8, 0))
    more_row = frame.grid_size()[1]

    def show_more() -> None:
        if more.winfo_manager():
            more.grid_remove()
        else:
            more.grid(row=more_row, sticky="ew")

    toggle.configure(command=show_more)
    result: list[PlayerGatewaySelection] = []

    def identity(host: str) -> tuple[Path, Path]:
        if certificate.get() or key.get():
            if not (certificate.get() and key.get()):
                raise ValueError("证书和私钥要一起选。")
            return Path(certificate.get()), Path(key.get())
        made: LocalPlayerCertificate
        try:
            made = prepare_local_player_certificate(database.parent, host)
        except PlayerCertificateRenewalRequired as exc:
            if not messagebox.askyesno("换一张证书？", str(exc), default="no", parent=box):
                raise ValueError("没有换证书，也没有开放。") from None
            made = prepare_local_player_certificate(database.parent, host, renew=True)
        return made.certificate, made.key

    def accept() -> None:
        box.configure(cursor="watch")
        box.update_idletasks()
        try:
            host = address.get().rsplit(" · ", 1)[-1].strip()
            if not host:
                raise ValueError("先选这台电脑的地址。")
            access = LanInvestigatorAccess(tables[table.current()][0], host, chosen_port(port.get()))
            require_windows_private_player_network(access.host)
            result.append(check_selection(access, *identity(access.host)))
        except NetworkIsPublic as exc:
            box.configure(cursor="")
            if messagebox.askyesno("还不能开放", f"{exc}\n\n现在打开设置吗？", parent=box):
                os.startfile("ms-settings:network-status")
            return
        except ValueError as exc:
            box.configure(cursor="")
            messagebox.showwarning("还不能开放", str(exc), parent=box)
            return
        box.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=more_row + 1, sticky="ew", pady=(16, 0))
    ttk.Button(buttons, text="开放给玩家", command=accept).pack(side="left")
    ttk.Button(buttons, text="算了", command=box.destroy).pack(side="left", padx=8)
    box.bind("<Return>", lambda _event: accept())
    box.bind("<Escape>", lambda _event: box.destroy())
    table.focus_set()
    box.grab_set()
    root.wait_window(box)
    return result[0] if result else None
