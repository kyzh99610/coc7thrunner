"""The program's one entry point: the launcher window, and the services it starts behind itself."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import traceback
from urllib.request import HTTPCookieProcessor, build_opener

from coc_runner.host_key import HOST_KEY_VARIABLE
from coc_runner.launcher_files import RUN_DIRECTORY, child_environment, is_packaged, program_root
from coc_runner.local_server import ParentWatch, RunRecord, use_log_file


TITLE = "跑团桌"


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--root", type=Path, default=None, help="where the saves live; next to the program by default")
    work = parser.add_mutually_exclusive_group()
    work.add_argument("--check", type=Path, metavar="FILE", help="start and stop everything once, and write what happened")
    work.add_argument("--tools", nargs="?", const="", metavar="SKILL", help="lend the rules and dice to another AI program over standard input and output (MCP)")
    work.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    work.add_argument("--serve-players", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--record", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--log", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--parent", type=int, help=argparse.SUPPRESS)
    for name in ("--session", "--host"):
        parser.add_argument(name, help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    for name in ("--certificate", "--key"):
        parser.add_argument(name, type=Path, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def _serve(args: argparse.Namespace, root: Path) -> int:
    folder = root / RUN_DIRECTORY
    if args.record is None or args.log is None or {args.record.parent.resolve(), args.log.parent.resolve()} != {folder.resolve()}:
        raise ValueError("The service writes only inside its own run folder.")
    use_log_file(args.log)
    record = RunRecord(args.record)
    try:
        os.environ.update(child_environment(root))
        os.chdir(root)
        parent = ParentWatch(args.parent) if args.parent else None
        if args.serve:
            from coc_runner.local_server import PREFERRED_PORT, serve_keeper

            return serve_keeper(
                record=record, parent=parent, port=PREFERRED_PORT if args.port is None else args.port,
                host_key=os.environ.pop(HOST_KEY_VARIABLE, ""),
            )
        from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
        from coc_runner.lan_player_runtime import serve_players

        if not (args.session and args.host and args.port and args.certificate and args.key):
            raise ValueError("玩家入口的设置不完整。")
        return serve_players(
            LanInvestigatorAccess(args.session, args.host, args.port),
            certificate=args.certificate, key=args.key, record=record, parent=parent,
        )
    except Exception as exc:
        from coc_runner.local_server import explain_start_failure

        traceback.print_exc()
        record.write("failed", message=explain_start_failure(exc))
        return 1


def _check(root: Path, target: Path) -> int:
    """What a player would do first, without a window: open the table, look at a few pages, stop."""
    from coc_runner.launcher_service import KeeperService

    opened: list[str] = []
    service = KeeperService(root, opener=lambda url: not opened.append(url))
    result: dict[str, object] = {"packaged": is_packaged()}
    try:
        result["started"] = service.start() and service.wait_until_ready()
        result["problem"] = service.problem
        if result["started"]:
            service.open("/app/sessions")
            pages, browser = {}, build_opener(HTTPCookieProcessor())
            for path in ("/app/sessions", "/app/setup?sample=1", "/app/dnd/new", "/app/join", "/app/scenarios/new"):
                with browser.open(service.address(path), timeout=20) as page:
                    pages[path] = page.status
            result["pages"] = pages
    except OSError as exc:
        result["problem"] = repr(exc)
    finally:
        service.stop()
    result["stopped"] = service.state == "stopped"
    result["ok"] = bool(result.get("started") and result["stopped"] and opened and
                        set(dict(result.get("pages") or {}).values()) == {200})
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["ok"] else 1


def _lend_tools(seat: str) -> int:
    """No window, no saves, no port: only rules and dice, until the other program hangs up."""
    from coc_runner.toolbox.mcp import serve_lines, standard_streams
    from coc_runner.toolbox.skills import skill

    if seat:
        skill(seat)
    serve_lines(*standard_streams(), seat=seat)
    return 0


def already_open(root: Path) -> bool:
    """One window per folder. A second start brings the first one to the front."""
    if os.name != "nt":
        return False
    import ctypes
    from hashlib import sha256

    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.windll.user32
    name = "Local\\coc-table-" + sha256(str(root).casefold().encode("utf-8")).hexdigest()[:24]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel.CreateMutexW(None, False, name)
    if not handle or ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return False
    user.FindWindowW.restype = ctypes.c_void_p
    window = user.FindWindowW(None, TITLE)
    if window:
        user.ShowWindow(ctypes.c_void_p(window), 9)  # SW_RESTORE
        user.SetForegroundWindow(ctypes.c_void_p(window))
    return True


def _tell(message: str) -> None:
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)
    elif sys.stderr is not None:
        print(message, file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    if args.tools is not None:
        return _lend_tools(args.tools)
    root = (args.root or program_root()).resolve()
    if args.serve or args.serve_players:
        return _serve(args, root)
    if args.check:
        return _check(root, args.check)
    try:
        if already_open(root):
            return 0
        from coc_runner.launcher_window import show_launcher

        show_launcher(root)
        return 0
    except Exception:
        log = root / RUN_DIRECTORY / "launcher.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(traceback.format_exc(), encoding="utf-8")
            where = f"\n\n详细记录在：{log}"
        except OSError:
            where = "\n\n程序所在的文件夹写不进去。把整个文件夹搬到“文档”或桌面再打开。"
        _tell("跑团桌没能打开。" + where)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
