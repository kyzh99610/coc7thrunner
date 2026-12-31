"""The launcher window: open the table, let players in, look after the saves."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
import os
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Any

from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError, create_campaign_backup, export_campaign_bundle, keep_daily_backup, list_campaign_backups,
    prepare_campaign_restore,
)
from coc_runner.launcher_files import RUN_DIRECTORY, SAVES, saves_path
from coc_runner.launcher_player_gateway import PlayerGatewayHandoff, handoff_player_gateway
from coc_runner.launcher_players_dialog import ask_who_may_join
from coc_runner.launcher_saves import describe_archive_problem, restore_question, summarize_saves
from coc_runner.launcher_service import KeeperService, PlayerEntrance, clear_old_records


TITLE = "跑团桌"
FONT = "Microsoft YaHei UI"
TITLE_FONTS = ("Noto Serif SC", "Source Han Serif SC", "STZhongsong", FONT)
# The same table as in the browser: a wooden top, and sheets of paper lying on it.
_TABLE = {
    "bg": "#40382f", "ink": "#f4ecdb", "muted": "#cfc5af", "bad": "#ffb9af", "soft": "#574d42", "soft_hover": "#675c4f", "off": "#4d443a",
    "main": "#f2dcae", "main_hover": "#f8e8c6", "on_main": "#2b1c08", "brass": "#d9ab57",
}
LIGHT = _TABLE | {
    "card": "#f5f2ea", "line": "#d6cebd", "paper_ink": "#1f1c17", "paper_muted": "#5b5447", "paper_bad": "#96271f", "paper_soft": "#e4ddcc", "paper_hover": "#d8cfba",
}
DARK = _TABLE | {
    "bg": "#171411", "soft": "#2d2822", "soft_hover": "#3b352d", "off": "#24201b", "muted": "#b9ad96",
    "card": "#24211d", "line": "#423c33", "paper_ink": "#ebe4d6", "paper_muted": "#b3aa98", "paper_bad": "#f5a99f", "paper_soft": "#38332c", "paper_hover": "#474037",
}


def prefers_dark() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def use_sharp_text() -> None:
    """Without this, Windows stretches the window like a picture on a scaled screen."""
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def dark_title_bar(window: tk.Misc) -> None:
    if os.name == "nt":
        try:
            frame = ctypes.windll.user32.GetParent(window.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(frame, 20, ctypes.byref(ctypes.c_int(1)), 4)
        except (AttributeError, OSError):
            pass


def pixels(window: tk.Misc, size: int) -> int:
    """A size meant for a normal screen, on this one."""
    return round(size * window.winfo_fpixels("1i") / 96)


def new_window() -> tk.Tk:
    """Tk reads its own scripts from disk at each start, and a virus scanner can be holding one of them."""
    for pause in (0.2, 0.5, 1.0):
        try:
            return tk.Tk()
        except tk.TclError:
            time.sleep(pause)
    return tk.Tk()


def style_window(root: tk.Misc, colors: dict[str, str]) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=colors["bg"], foreground=colors["ink"], font=(FONT, 10))
    known = set(tkfont.families(root))
    style.configure("Title.TLabel", font=(next((one for one in TITLE_FONTS if one in known), FONT), 20, "bold"))
    style.configure("Head.TLabel", font=(FONT, 11, "bold"))
    style.configure("Muted.TLabel", foreground=colors["muted"])
    style.configure("Bad.TLabel", foreground=colors["bad"])
    style.configure("Card.TFrame", background=colors["card"], bordercolor=colors["line"], relief="solid", borderwidth=1)
    for name, ink in (("Head", "paper_ink"), ("Muted", "paper_muted"), ("Bad", "paper_bad")):
        style.configure(f"{name}Card.TLabel", background=colors["card"], foreground=colors[ink],
                        font=style.lookup(f"{name}.TLabel", "font") or (FONT, 10))
    common = {"borderwidth": 0, "focusthickness": 2, "focuscolor": colors["muted"], "relief": "flat"}
    style.configure("Main.TButton", background=colors["main"], foreground=colors["on_main"],
                    font=(FONT, 14, "bold"), padding=(18, 14), **common)
    style.map("Main.TButton", background=[("disabled", colors["soft"]), ("active", colors["main_hover"])],
              foreground=[("disabled", colors["muted"])])
    style.configure("TButton", background=colors["soft"], foreground=colors["ink"], padding=(12, 7), **common)
    style.map("TButton", background=[("disabled", colors["off"]), ("active", colors["soft_hover"])], foreground=[("disabled", colors["muted"])])
    style.configure("Paper.TButton", background=colors["paper_soft"], foreground=colors["paper_ink"])
    style.map("Paper.TButton", background=[("active", colors["paper_hover"])], foreground=[("disabled", colors["paper_muted"])])
    style.configure("Wide.TButton", font=(FONT, 11), padding=(14, 11))
    style.configure("Link.TButton", background=colors["bg"], foreground=colors["muted"], padding=(0, 4))
    style.map("Link.TButton", background=[("active", colors["bg"])], foreground=[("active", colors["ink"])])
    for kind in ("TEntry", "TCombobox"):
        style.configure(kind, fieldbackground=colors["card"], background=colors["paper_soft"], foreground=colors["paper_ink"],
                        bordercolor=colors["line"], arrowcolor=colors["paper_ink"], insertcolor=colors["paper_ink"], padding=6)
        style.map(kind, fieldbackground=[("readonly", colors["card"])], foreground=[("readonly", colors["paper_ink"])],
                  selectbackground=[("readonly", colors["card"])], selectforeground=[("readonly", colors["paper_ink"])])
    root.option_add("*TCombobox*Listbox.background", colors["card"])
    root.option_add("*TCombobox*Listbox.foreground", colors["paper_ink"])
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))


def draw_die(home: tk.Misc, size: int, colors: dict[str, str]) -> tk.Canvas:
    """The twenty-sided die that stands for this program."""
    die = tk.Canvas(home, width=size, height=size, background=colors["bg"], highlightthickness=0)
    for line in ("12,2 21,7 21,17 12,22 3,17 3,7 12,2", "12,7.5 7,15.5 17,15.5 12,7.5", "12,7.5 12,2", "12,7.5 3,7", "12,7.5 21,7", "7,15.5 3,7", "17,15.5 21,7",
                 "7,15.5 3,17", "17,15.5 21,17", "12,22 7,15.5", "12,22 17,15.5"):
        die.create_line([float(one) * size / 24 for point in line.split() for one in point.split(",")], fill=colors["brass"], width=max(1, size // 20), joinstyle="round")
    return die


class LauncherWindow:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        clear_old_records(folder)
        self.keeper = KeeperService(folder)
        self.players = PlayerEntrance(folder)
        self._answers: queue.Queue[tuple[Callable[[Any], None], Any]] = queue.Queue()
        self._busy = ""
        self._open_when_ready: str | None = None
        self._notice, self._notice_is_bad = "", False
        self._last_look = 0.0

        self.root = root = new_window()
        root.title(TITLE)
        self.colors = DARK if prefers_dark() else LIGHT
        root.configure(background=self.colors["bg"])
        style_window(root, self.colors)
        icon = Path(__file__).parent / "api" / "static" / "icon.ico"
        if icon.is_file() and os.name == "nt":
            root.iconbitmap(default=str(icon))
        self._build()
        root.update_idletasks()
        if self.colors is DARK:
            dark_title_bar(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Return>", lambda _event: self._main.invoke() if root.focus_get() in {None, root} else None)
        self._look_at_saves()
        self._tick()

    # ---- layout ----

    def _build(self) -> None:
        width = pixels(self.root, 500)
        outer = ttk.Frame(self.root, padding=(pixels(self.root, 26), pixels(self.root, 22)))
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1, minsize=width)
        name = ttk.Frame(outer)
        name.grid(sticky="w")
        draw_die(name, pixels(self.root, 34), self.colors).pack(side="left", padx=(0, pixels(self.root, 10)))
        ttk.Label(name, text=TITLE, style="Title.TLabel").pack(side="left")
        self.saves_text = tk.StringVar()
        ttk.Label(outer, textvariable=self.saves_text, style="Muted.TLabel", wraplength=width).grid(
            sticky="w", pady=(2, 16))

        self._main_path = "/app/sessions"
        self._main = ttk.Button(outer, style="Main.TButton", command=lambda: self.play(self._main_path))
        self._main.grid(sticky="ew")
        row = ttk.Frame(outer)
        row.grid(sticky="ew", pady=(10, 0))
        row.columnconfigure((0, 1), weight=1, uniform="start")
        self._new = ttk.Button(row, text="开新团", style="Wide.TButton", command=lambda: self.play("/app/setup"))
        self._sample = ttk.Button(
            row, text="试玩一局", style="Wide.TButton", command=lambda: self.play("/app/setup?sample=1"))

        status = self._status_row = ttk.Frame(outer)
        status.grid(sticky="ew", pady=(12, 0))
        status.columnconfigure(0, weight=1)
        self.status_text = tk.StringVar()
        self._status = ttk.Label(status, textvariable=self.status_text, wraplength=width - pixels(self.root, 210))
        self._status.grid(row=0, column=0, sticky="w")
        self._address = ttk.Button(status, text="复制网址", command=self.copy_address)
        self._address.grid(row=0, column=1, sticky="e", padx=(0, 8))
        self._stop = ttk.Button(status, text="停下", command=self.stop_service)
        self._stop.grid(row=0, column=2, sticky="e")

        card = self._card(outer, "玩家用自己的设备加入")
        self.players_text = tk.StringVar()
        self._players = ttk.Label(card, textvariable=self.players_text, style="MutedCard.TLabel", wraplength=width - pixels(self.root, 40))
        self._players.grid(row=1, column=0, sticky="w", pady=(2, 8))
        self.invite = tk.StringVar()
        self._invite = ttk.Entry(card, textvariable=self.invite, state="readonly")
        self._invite.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        buttons = ttk.Frame(card, style="Card.TFrame", borderwidth=0)
        buttons.grid(row=3, column=0, sticky="w")
        self._let_in = ttk.Button(buttons, text="开放…", style="Paper.TButton", command=self.let_players_in)
        self._copy = ttk.Button(buttons, text="复制链接", style="Paper.TButton", command=self.copy_invite)
        self._certificate = ttk.Button(buttons, text="存一份证书…", style="Paper.TButton", command=self.save_certificate)
        self._next = ttk.Button(buttons, text="换到下一场…", style="Paper.TButton", command=self.move_players_on)
        self._shut = ttk.Button(buttons, text="关闭入口", style="Paper.TButton", command=self.shut_players_out)

        card = self._card(outer, "存档")
        self.backup_text = tk.StringVar()
        ttk.Label(card, textvariable=self.backup_text, style="MutedCard.TLabel", wraplength=width - pixels(self.root, 40)).grid(
            row=1, column=0, sticky="w", pady=(2, 8))
        buttons = ttk.Frame(card, style="Card.TFrame", borderwidth=0)
        buttons.grid(row=2, column=0, sticky="w")
        for text, command in (("现在备份", self.back_up), ("另存到别处…", self.export), ("恢复…", self.restore)):
            ttk.Button(buttons, text=text, style="Paper.TButton", command=command).pack(side="left", padx=(0, 8))

        self._details_shown = False
        ttk.Button(outer, text="出问题了？", style="Link.TButton", command=self._toggle_details).grid(
            sticky="w", pady=(12, 0))
        self._details = ttk.Frame(outer)
        self._details.columnconfigure(0, weight=1)
        ttk.Label(self._details, style="Muted.TLabel", wraplength=width, text=(
            "先点“停下”，再重新打开。还不行，就把下面的记录发给帮你看的人。"
            "记录里可能带着几句剧情，别发给玩家。")).grid(sticky="w", pady=(0, 6))
        self._log = tk.Text(
            self._details, height=8, wrap="word", state="disabled", relief="flat", padx=8, pady=6, font=(FONT, 9),
            background=self.colors["card"], foreground=self.colors["paper_ink"], insertbackground=self.colors["paper_ink"])
        self._log.grid(sticky="ew")
        tools = ttk.Frame(self._details)
        tools.grid(sticky="w", pady=(8, 0))
        ttk.Button(tools, text="复制记录", command=self._copy_log).pack(side="left")
        ttk.Button(tools, text="打开存档文件夹", command=self._show_folder).pack(side="left", padx=8)
        self._details_row = outer.grid_size()[1]
        self.root.resizable(False, False)

    def _card(self, outer: ttk.Frame, title: str) -> ttk.Frame:
        card = ttk.Frame(outer, style="Card.TFrame", padding=(16, 12))
        card.grid(sticky="ew", pady=(14, 0))
        card.columnconfigure(0, weight=1)
        ttk.Label(card, text=title, style="HeadCard.TLabel").grid(row=0, column=0, sticky="w")
        return card

    # ---- keeping the window alive while something takes a while ----

    def _work(self, doing: str, work: Callable[[], Any], done: Callable[[Any], None]) -> None:
        """Run slow work beside the window. ``done`` gets the result, or the exception."""
        if self._busy:
            return
        self._busy = doing
        self._show()

        def run() -> None:
            try:
                answer: Any = work()
            except Exception as exc:
                answer = exc
            self._answers.put((done, answer))

        threading.Thread(target=run, daemon=True).start()

    def _tick(self) -> None:
        while not self._answers.empty():
            done, answer = self._answers.get()
            self._busy = ""
            done(answer)
        if not self._busy:
            before = self.keeper.state
            now = self.keeper.poll()
            if now == "running" and self._open_when_ready:
                path, self._open_when_ready = self._open_when_ready, None
                self._open_page(path)
            elif now == "failed" and before != now:
                self._open_when_ready = None
                self._say(self.keeper.problem, bad=True)
            if self.players.poll() == "running" and now != "running":
                self.shut_players_out()
        if time.monotonic() - self._last_look > 5:
            self._look_at_saves()
        self._show()
        self.root.after(200, self._tick)

    # ---- what the window says ----

    def _say(self, text: str, *, bad: bool = False) -> None:
        self._notice, self._notice_is_bad = text, bad

    def _show(self) -> None:
        state = self.keeper.state
        text = self._busy or self._notice or {
            "stopped": "", "failed": self.keeper.problem, "starting": "正在打开，几秒钟就好…",
            "running": "跑团桌开着。网页关掉了，再点“继续跑团”就能回来。",
        }[state]
        self.status_text.set(text)
        bad = not self._busy and (self._notice_is_bad if self._notice else state == "failed")
        self._status.configure(style="Bad.TLabel" if bad else "Muted.TLabel")
        if text or state in {"running", "starting"}:
            self._status_row.grid()
        else:
            self._status_row.grid_remove()
        for button in (self._main, self._new, self._sample):
            button.configure(state="disabled" if self._busy or state == "starting" else "normal")
        for button, shown in ((self._address, state == "running"), (self._stop, state in {"running", "starting"})):
            if shown:
                button.grid()
            else:
                button.grid_remove()
        door = self.players.state
        self.players_text.set({
            "stopped": "同一个 Wi-Fi 里的玩家可以在手机或电脑上打开自己的人物页。",
            "starting": "正在开放…", "failed": self.players.problem,
            "running": "开着。到网页的“团概况与邀请”里复制每个人的加入链接，发给本人。第一次打开时浏览器会提醒证书不认识，把证书也发给他们装上就好。",
        }[door])
        self._players.configure(style="BadCard.TLabel" if door == "failed" else "MutedCard.TLabel")
        if self.invite.get() != self.players.invite_url:
            self.invite.set(self.players.invite_url)
        shown = [self._copy, self._certificate, self._next, self._shut] if door == "running" else (
            [self._shut] if door == "starting" else [self._let_in])
        if [*self._let_in.master.pack_slaves()] != shown:
            for button in self._let_in.master.pack_slaves():
                button.pack_forget()
            for button in shown:
                button.pack(side="left", padx=(0, 8))
            if door == "running":
                self._invite.grid()
            else:
                self._invite.grid_remove()
        if self._details_shown:
            self._refresh_log()

    def _look_at_saves(self) -> None:
        self._last_look = time.monotonic()
        summary = summarize_saves(self.folder)
        self.saves_text.set(summary.text)
        self._main_path = "/app/sessions" if summary.tables else "/app/setup"
        self._main.configure(text="继续跑团" if summary.tables else "开新团")
        if summary.tables:
            self._new.grid(row=0, column=0, sticky="ew", padx=(0, 5))
            self._sample.grid(row=0, column=1, columnspan=1, sticky="ew", padx=(5, 0))
        else:
            self._new.grid_remove()
            self._sample.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
        last = summary.last_backup
        self.backup_text.set(
            f"上次备份：{last.year} 年 {last.month} 月 {last.day} 日 {last:%H:%M}。每天第一次打开时也会自动备份。" if last
            else "都存在这台电脑上。每天第一次打开时会自动备份。")

    # ---- the table ----

    def play(self, path: str) -> None:
        self._say("")
        if self.keeper.poll() == "running":
            self._open_page(path)
            return
        self._open_when_ready = path

        def start() -> bool:
            keep_daily_backup(self.folder)
            return self.keeper.start()

        self._work("正在打开，几秒钟就好…", start, lambda _answer: None)

    def _open_page(self, path: str) -> None:
        if not self.keeper.open(path):
            self._put_on_clipboard(self.keeper.address(path))
            self._say("浏览器没有自己打开。网址已经复制好了，粘贴到浏览器的地址栏就行。", bad=True)

    def _put_on_clipboard(self, text: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def copy_address(self) -> None:
        """For another browser on this computer: the address works once, for the Keeper."""
        self._put_on_clipboard(self.keeper.address())
        self._say("主持人的网址复制好了，十分钟内粘贴到这台电脑的另一个浏览器里打开。别发给玩家。")

    def stop_service(self) -> None:
        if self.players.state == "running" and not messagebox.askokcancel(
            "停下跑团桌", "玩家的连接也会断开。进度都已经存好了。", parent=self.root,
        ):
            return
        self._say("")
        self._work("正在停下…", self._stop_everything, lambda _answer: self._look_at_saves())

    def _stop_everything(self) -> None:
        self.players.stop()
        self.keeper.stop()

    # ---- players on their own devices ----

    def let_players_in(self) -> None:
        if self.keeper.poll() != "running":
            messagebox.showinfo("先打开跑团桌", "先打开一个团，再让玩家加入。", parent=self.root)
            return
        try:
            selected = ask_who_may_join(self.root, saves_path(self.folder), self.colors)
            if selected is not None:
                self.players.start(selected)
        except (OSError, ValueError) as exc:
            messagebox.showwarning("没有开放", str(exc) if isinstance(exc, ValueError) else "证书文件读不出来。", parent=self.root)

    def shut_players_out(self) -> None:
        self._work("正在关上玩家入口…", self.players.stop, lambda _answer: None)

    def copy_invite(self) -> None:
        self._put_on_clipboard(self.players.invite_url)
        self._copy.configure(text="已复制")
        self.root.after(1500, lambda: self._copy.configure(text="复制链接"))

    def save_certificate(self) -> None:
        selection = self.players.selection
        target = filedialog.asksaveasfilename(
            parent=self.root, title="把证书存成文件，发给玩家", initialfile="跑团桌证书.crt", defaultextension=".crt",
            filetypes=(("证书", "*.crt"),))
        if not target or selection is None:
            return
        try:
            Path(target).write_bytes(selection.certificate.read_bytes())
        except OSError:
            messagebox.showwarning("没有存成", "换个位置再试一次。", parent=self.root)
            return
        messagebox.showinfo(
            "证书存好了", "发给玩家。在 Windows 上双击它，点“安装证书”，放进“受信任的根证书颁发机构”；"
            "手机在“设置”里搜“证书”安装。\n\n只装你亲手给的这一张，玩完可以删掉。", parent=self.root)

    def move_players_on(self) -> None:
        current = self.players.selection
        if current is None:
            return

        def confirm(plan: PlayerGatewayHandoff) -> bool:
            note = ("在原来的浏览器里点一下就能进下一场。" if plan.previous_browser_join_allowed
                    else "玩家要用下一场的加入码重新进来。")
            return messagebox.askyesno(
                "换到下一场", f"从《{plan.source_title}》换到《{plan.next_title}》，链接会变。\n\n{note}", parent=self.root)

        try:
            handoff_player_gateway(
                saves_path(self.folder), current, confirm=confirm,
                still_current=lambda: self.players.poll() == "running" and self.players.selection is current,
                stop=self.players.stop, start=self.players.start,
            )
        except (OSError, ValueError) as exc:
            messagebox.showwarning("没有换", str(exc) if isinstance(exc, ValueError) else "证书文件读不出来。", parent=self.root)

    # ---- saves ----

    def _archive_work(self, doing: str, work: Callable[[], Any], done: Callable[[Any], None]) -> None:
        def finish(answer: Any) -> None:
            if isinstance(answer, Exception):
                code = str(answer) if isinstance(answer, CampaignArchiveError) else ""
                messagebox.showwarning("存档", describe_archive_problem(code), parent=self.root)
                return
            done(answer)
            self._look_at_saves()

        self._say("")
        self._work(doing, work, finish)

    def back_up(self) -> None:
        self._archive_work("正在备份…", lambda: create_campaign_backup(self.folder),
                           lambda backup: self._say(f"备份好了，里面有 {backup.session_count} 个团。"))

    def export(self) -> None:
        target = filedialog.asksaveasfilename(
            parent=self.root, title="把全部存档存成一个文件", defaultextension=".cocsave",
            initialfile=f"跑团存档-{time.strftime('%Y%m%d')}.cocsave", filetypes=(("跑团存档", "*.cocsave"),))
        if target:
            self._archive_work("正在另存…", lambda: export_campaign_bundle(self.folder, Path(target)),
                               lambda saved: self._say(f"存好了：{saved.name}。里面有剧本秘密，别发给玩家。"))

    def restore(self) -> None:
        if self.keeper.state in {"running", "starting"} and not messagebox.askokcancel(
            "恢复存档", "恢复前要先停下跑团桌，正在玩的人会断开。", parent=self.root,
        ):
            return

        def ready(_answer: Any) -> None:
            chosen = choose_backup(self.root, self.folder, self.colors)
            if chosen is not None:
                self._restore_from(chosen)

        self._archive_work("正在停下…", self._stop_everything, ready)

    def _restore_from(self, chosen: Path) -> None:
        try:
            with prepare_campaign_restore(self.folder, chosen) as preview:
                if not messagebox.askyesno("恢复存档", restore_question(preview), default="no", parent=self.root):
                    return
                restored = preview.restore()
        except CampaignArchiveError as exc:
            messagebox.showwarning("没有恢复", describe_archive_problem(str(exc)), parent=self.root)
            return
        self._say(f"恢复好了，现在有 {restored.session_count} 个团。原来的存档留在备份文件夹里。")

    # ---- when something is wrong ----

    def _toggle_details(self) -> None:
        self._details_shown = not self._details_shown
        if self._details_shown:
            self._details.grid(row=self._details_row, sticky="ew", pady=(4, 0))
            self._refresh_log()
        else:
            self._details.grid_remove()

    def _log_text(self) -> str:
        parts = []
        for service in (self.keeper, self.players):
            try:
                parts.append(service.log_path.read_text(encoding="utf-8", errors="replace")[-6000:].strip())
            except OSError:
                continue
        return "\n".join(filter(None, parts)) or "没有出错记录。"

    def _refresh_log(self) -> None:
        text = self._log_text()
        if self._log.get("1.0", "end-1c") != text:
            self._log.configure(state="normal")
            self._log.delete("1.0", "end")
            self._log.insert("1.0", text)
            self._log.see("end")
            self._log.configure(state="disabled")

    def _copy_log(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self._log_text())

    def _show_folder(self) -> None:
        folder = (self.folder / SAVES).parent
        (self.folder / RUN_DIRECTORY).mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(folder)

    def close(self) -> None:
        if self.keeper.state == "running" and not messagebox.askokcancel(
            "关掉跑团桌", "网页会断开。进度都已经存好了，下次点“继续跑团”接着玩。", parent=self.root,
        ):
            return
        self.root.withdraw()
        self._stop_everything()
        self.root.destroy()


def choose_backup(root: tk.Misc, folder: Path, colors: dict[str, str]) -> Path | None:
    """The kept backups, newest first, or a file from somewhere else."""
    kept = list_campaign_backups(folder)
    box = tk.Toplevel(root, background=colors["bg"])
    if colors is DARK:
        dark_title_bar(box)
    box.title("恢复存档")
    box.transient(root)
    box.resizable(False, False)
    frame = ttk.Frame(box, padding=20)
    frame.pack(fill="both", expand=True)
    chosen: list[Path] = []
    ttk.Label(frame, style="Head.TLabel", text="回到哪一份备份？" if kept else "这里还没有备份").pack(anchor="w")
    listing = tk.Listbox(
        frame, height=min(max(len(kept), 1), 9), width=46, activestyle="none", relief="flat", font=(FONT, 10),
        background=colors["card"], foreground=colors["paper_ink"], highlightthickness=1, highlightbackground=colors["line"],
        selectbackground=colors["main"], selectforeground=colors["on_main"], exportselection=False)
    for backup in kept:
        moment = time.localtime(backup.path.stat().st_mtime)
        listing.insert("end", f"  {time.strftime('%Y-%m-%d  %H:%M', moment)}    {backup.session_count} 个团")
    if kept:
        listing.pack(fill="x", pady=(10, 0))
        listing.selection_set(0)
        listing.focus_set()

    def finish(path: Path | None) -> None:
        if path is not None:
            chosen.append(path)
        box.destroy()

    def use_selected(_event: object = None) -> None:
        if picked := listing.curselection():
            finish(kept[picked[0]].path)

    def use_file() -> None:
        path = filedialog.askopenfilename(
            parent=box, title="选一个存档文件", filetypes=(("跑团存档", "*.cocsave"),))
        if path:
            finish(Path(path))

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(14, 0))
    if kept:
        ttk.Button(buttons, text="用这一份…", command=use_selected).pack(side="left")
        listing.bind("<Double-Button-1>", use_selected)
        listing.bind("<Return>", use_selected)
    ttk.Button(buttons, text="从文件里选…", command=use_file).pack(side="left", padx=8)
    ttk.Button(buttons, text="算了", command=box.destroy).pack(side="right")
    box.bind("<Escape>", lambda _event: box.destroy())
    box.grab_set()
    root.wait_window(box)
    return chosen[0] if chosen else None


def show_launcher(folder: Path) -> None:
    use_sharp_text()
    LauncherWindow(folder).root.mainloop()
