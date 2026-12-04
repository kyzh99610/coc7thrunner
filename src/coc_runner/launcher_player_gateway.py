from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
import errno
from hashlib import file_digest
from pathlib import Path
import socket
import sqlite3
from typing import TYPE_CHECKING, Callable

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess, private_ipv4, valid_session_id
from coc_runner.application.session_continuity import (
    continuity_campaign_id, continuity_sequence_number, deterministic_follow_up_session_id,
)
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.infrastructure.stored_session_payload import read_stored_session
from coc_runner.launcher_player_addresses import LocalPlayerAddress, local_player_addresses
from coc_runner.launcher_player_tls import LocalPlayerCertificate, PlayerCertificateRenewalRequired, prepare_local_player_certificate
from coc_runner.windows_player_network import require_windows_private_player_network

if TYPE_CHECKING:
    from tkinter import Tk


@dataclass(frozen=True, slots=True)
class PlayerGatewaySelection:
    access: LanInvestigatorAccess
    certificate: Path
    key: Path
    certificate_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class PlayerGatewayHandoff:
    next_gateway: PlayerGatewaySelection
    source_title: str
    next_title: str
    source_version: int
    next_version: int
    previous_browser_join_allowed: bool


def _read_protected_case(conn: sqlite3.Connection, session_id: str) -> SessionState | None:
    saved = conn.execute(
        "SELECT s.session_json,s.current_version,s.status,s.language_preference FROM sessions s "
        "JOIN session_role_access r ON r.session_id=s.session_id WHERE s.session_id=?",
        (session_id,),
    ).fetchone()
    if saved is None:
        return None
    payload, version, status, language = saved
    return read_stored_session(payload, session_id=session_id, state_version=version, header=(status, language))


def plan_player_gateway_handoff(database: Path, current: PlayerGatewaySelection) -> PlayerGatewayHandoff:
    """Only plan the same endpoint for the current case's direct, saved successor."""
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
            conn.execute("BEGIN")
            source = _read_protected_case(conn, current.access.session_id)
            if source is None or source.status != SessionStatus.COMPLETED or source.scenario_resolution is None:
                raise ValueError("请先由 Keeper 完成当前案并确认结局；没有切换玩家入口。")
            next_case = _read_protected_case(conn, deterministic_follow_up_session_id(source))
    except (OSError, sqlite3.DatabaseError, StoredSessionUnreadable):
        raise ValueError("无法核对当前案与下一场的存档；没有切换玩家入口。") from None
    link = next_case.continuity if next_case else None
    if (next_case is None or next_case.status == SessionStatus.COMPLETED or link is None
            or next_case.keeper_id != source.keeper_id
            or link.previous_session_id != source.session_id
            or link.previous_session_version != source.state_version
            or link.previous_resolution_id != source.scenario_resolution.resolution_id
            or link.campaign_id != continuity_campaign_id(source)
            or link.sequence_number != continuity_sequence_number(source)
            or not any(p.kind == ParticipantKind.HUMAN for p in next_case.participants)):
        raise ValueError("没有可切换的已确认下一场。请先在主持台确认续案；不会选择其他案件。")
    access = replace(current.access, session_id=next_case.session_id)
    return PlayerGatewayHandoff(
        replace(current, access=access), source.scenario.title, next_case.scenario.title,
        source.state_version, next_case.state_version, link.previous_browser_join_allowed,
    )


def record_player_gateway_certificate(selection: PlayerGatewaySelection) -> PlayerGatewaySelection:
    with selection.certificate.open("rb") as certificate:
        fingerprint = file_digest(certificate, "sha256").hexdigest()
    if selection.certificate_sha256 is not None and selection.certificate_sha256 != fingerprint:
        raise ValueError("证书文件已变化；请先核对证书，再重新开启玩家入口。")
    return replace(selection, certificate_sha256=fingerprint)


def _validate_handoff_endpoint(selection: PlayerGatewaySelection) -> None:
    from coc_runner.lan_player_runtime import validate_player_tls

    require_windows_private_player_network(selection.access.host)
    validate_player_tls(selection.certificate, selection.key, host=selection.access.host)
    if selection.certificate_sha256 is None:
        raise ValueError("无法确认原玩家入口的证书；请重新开启玩家入口后再切换。")
    record_player_gateway_certificate(selection)


def handoff_player_gateway(
    database: Path,
    current: PlayerGatewaySelection,
    *,
    confirm: Callable[[PlayerGatewayHandoff], bool],
    still_current: Callable[[], bool],
    stop: Callable[[], None],
    start: Callable[[PlayerGatewaySelection], None],
) -> bool:
    if not still_current():
        raise ValueError("当前玩家入口未就绪；没有切换。")
    plan = plan_player_gateway_handoff(database, current)
    _validate_handoff_endpoint(current)
    if not confirm(plan):
        return False
    if not still_current() or plan_player_gateway_handoff(database, current) != plan:
        raise ValueError("确认期间入口或存档已变化；请重新核对，未执行切换。")
    _validate_handoff_endpoint(current)
    # Release the old listener before the one-case successor listener is started.
    stop()
    start(plan.next_gateway)
    return True


def validate_player_bind(access: LanInvestigatorAccess) -> None:
    """Check the chosen endpoint without listening or changing the firewall."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as endpoint:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            endpoint.bind((access.host, access.port))
    except OSError as exc:
        error = getattr(exc, "winerror", None) or exc.errno
        if error in {errno.EADDRNOTAVAIL, 10049}:
            message = "此地址不在主持机上。请填写主持机在当前局域网的 IPv4 地址。"
        elif error in {errno.EADDRINUSE, 10048}:
            message = f"端口 {access.port} 已被占用。请选择其他端口，或先关闭原有的玩家入口。"
        elif error in {errno.EACCES, 10013}:
            message = f"端口 {access.port} 不可用或受系统限制。请选择其他端口；无需关闭防火墙。"
        else:
            message = "无法使用这个地址和端口。请核对主持机的局域网连接后重试。"
        raise ValueError(message) from exc


def playable_protected_sessions(database: Path) -> tuple[tuple[str, str], ...]:
    if not database.is_file():
        return ()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        rows = conn.execute(
            "SELECT s.session_id, s.session_json FROM sessions s "
            "JOIN session_role_access r ON r.session_id = s.session_id "
            "ORDER BY s.updated_at DESC, s.session_id DESC LIMIT 200"
        ).fetchall()
    choices = []
    for sid, payload in rows:
        try:
            session = SessionState.model_validate_json(payload)
        except ValueError:
            continue
        if valid_session_id(sid) and session.status.value != "completed" and any(p.kind == "human" for p in session.participants):
            choices.append((sid, session.scenario.title))
    return tuple(choices)


def select_player_gateway(root: Tk, database: Path) -> PlayerGatewaySelection | None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from coc_runner.lan_player_runtime import validate_player_tls

    try:
        choices = playable_protected_sessions(database)
    except sqlite3.DatabaseError:
        messagebox.showwarning("局域网玩家入口", "无法读取本地团；请先从启动器打开本地团，核对存档。", parent=root)
        return None
    if not choices:
        messagebox.showinfo("局域网玩家入口", "请先创建一个有调查员加入码且未结案的本地团。", parent=root)
        return None
    box = tk.Toplevel(root)
    box.title("开放局域网玩家入口")
    box.transient(root)
    box.grab_set()
    frame = ttk.Frame(box, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="只在确认可信的 Windows 专用网络开放调查员页面；主持台仍限本机。不修改防火墙。",
              wraplength=510).pack(anchor="w", pady=4)
    ttk.Label(frame, text="可准备本机证书，也可选择玩家设备已信任的证书。不要忽略浏览器的证书警告。",
              wraplength=510).pack(anchor="w", pady=4)
    ttk.Label(frame, text="要开放的本地团").pack(anchor="w")
    selector = ttk.Combobox(frame, state="readonly", values=tuple(f"{i}. {title}" for i, (_, title) in enumerate(choices, 1)))
    selector.pack(fill="x", pady=4)
    if len(choices) == 1:
        selector.current(0)
    host = tk.StringVar()
    port = tk.StringVar(value="8443")
    certificate = tk.StringVar()
    key = tk.StringVar()
    confirmed = tk.BooleanVar(value=False)
    ttk.Label(frame, text="主持机地址 · 可从本机地址中选择，或手工填写 IPv4").pack(anchor="w")
    addresses = ttk.Combobox(frame, state="disabled", values=())
    addresses.pack(fill="x", pady=(4, 0))
    options: tuple[LocalPlayerAddress, ...] = ()

    def show_addresses() -> None:
        nonlocal options
        options = local_player_addresses()
        addresses.configure(values=tuple(option.label for option in options),
                            state="readonly" if options else "disabled")
        addresses.set("")
        if not options:
            messagebox.showinfo("没有可列出的本机地址",
                                "可手工填写与玩家处在同一可信局域网的 IPv4；没有地址时仍可在本机主持。",
                                parent=box)

    def use_address(_event: tk.Event) -> None:
        index = addresses.current()
        if 0 <= index < len(options):
            host.set(options[index].host)

    addresses.bind("<<ComboboxSelected>>", use_address)
    ttk.Button(frame, text="列出本机地址", command=show_addresses).pack(anchor="w", pady=4)
    ttk.Entry(frame, textvariable=host).pack(fill="x", pady=(0, 4))
    ttk.Label(frame, text="HTTPS 端口").pack(anchor="w")
    ttk.Entry(frame, textvariable=port).pack(fill="x", pady=4)
    prepared: tuple[str, LocalPlayerCertificate] | None = None
    identity_bar = ttk.Frame(frame)
    identity_bar.pack(fill="x", pady=(5, 2))

    def prepare_identity() -> None:
        nonlocal prepared
        try:
            address = str(private_ipv4(host.get().strip()))
            require_windows_private_player_network(address)
            try:
                identity = prepare_local_player_certificate(database.parent, address)
            except PlayerCertificateRenewalRequired as exc:
                if not messagebox.askyesno("替换本机证书？", str(exc), default="no", parent=box):
                    return
                identity = prepare_local_player_certificate(database.parent, address, renew=True)
        except ValueError as exc:
            messagebox.showwarning("未准备本机证书", str(exc), parent=box)
            return
        prepared = address, identity
        certificate.set(str(identity.certificate))
        key.set(str(identity.key))
        messagebox.showinfo(
            "本机证书已准备 · 尚未开放玩家入口",
            "仅将导出的公开证书发给玩家。用另一个可信渠道核对 SHA-256 指纹；"
            "玩家设备必须信任这张证书才能连接。不要发私钥，也不要跳过浏览器警告。\n\n"
            f"地址：{address}\nSHA-256：{identity.fingerprint}", parent=box,
        )

    def chosen_identity() -> LocalPlayerCertificate:
        if (prepared is None or host.get().strip() != prepared[0] or
                certificate.get() != str(prepared[1].certificate) or key.get() != str(prepared[1].key)):
            raise ValueError("请先为当前地址准备本机证书；不会导出其他文件。")
        return prepared[1]

    def export_identity() -> None:
        try:
            identity = chosen_identity()
            destination = filedialog.asksaveasfilename(
                parent=box, title="导出公开证书（不含私钥）", initialfile="CoC-Runner-LAN.cer",
                defaultextension=".cer", filetypes=(("公开证书", "*.cer"),),
            )
            if destination:
                identity.export_public(Path(destination))
        except (OSError, ValueError):
            messagebox.showwarning("未导出公开证书", "请先为当前地址准备本机证书，并选一个未占用的文件名。", parent=box)

    def copy_fingerprint() -> None:
        try:
            identity = chosen_identity()
        except ValueError as exc:
            messagebox.showwarning("未复制指纹", str(exc), parent=box)
            return
        box.clipboard_clear()
        box.clipboard_append(identity.fingerprint)

    ttk.Button(identity_bar, text="准备本机证书", command=prepare_identity).pack(side="left")
    export_button = ttk.Button(identity_bar, text="导出公开证书", command=export_identity)
    export_button.pack(side="left", padx=5)
    fingerprint_button = ttk.Button(identity_bar, text="复制证书指纹", command=copy_fingerprint)
    fingerprint_button.pack(side="left")
    identity_hint = ttk.Label(frame, wraplength=510)
    identity_hint.pack(anchor="w", pady=(0, 3))

    def refresh_certificate_controls(*_args: str) -> None:
        try:
            chosen_identity()
        except ValueError:
            state, hint = "disabled", "公开证书和指纹须在为当前地址准备本机证书后才能导出。"
        else:
            state, hint = "normal", "只发公开证书；通过另一可信渠道核对指纹。私钥留在主持机。"
        for button in (export_button, fingerprint_button):
            button.configure(state=state)
        identity_hint.configure(text=hint)

    for field in (host, certificate, key):
        field.trace_add("write", refresh_certificate_controls)
    refresh_certificate_controls()
    for label, value in (("选择 HTTPS 证书（PEM）", certificate), ("选择私钥（PEM，只留在主持机）", key)):
        def choose(field: tk.StringVar = value, title: str = label) -> None:
            selection = filedialog.askopenfilename(parent=box, title=title, filetypes=(("PEM", "*.pem"), ("所有文件", "*.*")))
            if selection:
                field.set(selection)
        ttk.Button(frame, text=label, command=choose).pack(anchor="w", pady=4)
        ttk.Entry(frame, textvariable=value, state="readonly").pack(fill="x")
    ttk.Checkbutton(frame, text="我选择了可信局域网和正确的团；只把各自的玩家码私发给对应玩家。",
                    variable=confirmed).pack(anchor="w", pady=8)
    result = None

    def accept() -> None:
        nonlocal result
        try:
            if selector.current() < 0 or not confirmed.get():
                raise ValueError("请明确选择跑团，并确认只向可信的调查员开放。")
            raw_port = port.get().strip()
            if not raw_port.isascii() or not raw_port.isdecimal() or len(raw_port) > 5:
                raise ValueError("端口请输入 1024 到 65535 之间的数字。")
            access = LanInvestigatorAccess(choices[selector.current()][0], host.get().strip(), int(raw_port))
            cert_path, key_path = Path(certificate.get()), Path(key.get())
            require_windows_private_player_network(access.host)
            validate_player_tls(cert_path, key_path, host=access.host)
            validate_player_bind(access)
        except ValueError as exc:
            messagebox.showwarning("没有开放玩家入口", str(exc), parent=box)
            return
        result = PlayerGatewaySelection(access, cert_path, key_path)
        box.destroy()

    ttk.Button(frame, text="确认开启玩家入口", command=accept).pack(fill="x")
    root.wait_window(box)
    return result
