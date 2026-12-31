"""What the launcher says about saves, backups and restoring them."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sqlite3

from coc_runner.infrastructure.local_campaign_archive import CampaignRestorePreview
from coc_runner.launcher_files import BACKUPS, saves_path


_PROBLEMS = {
    "no_campaign": "还没有存档。先开一个团。",
    "unsafe_campaign_path": "存档文件夹被指到了别处，没有动它。",
    "unsafe_backup_path": "请选程序备份文件夹里的备份，或者一个 .cocsave 文件。",
    "invalid_database": "这份存档坏了，没有动现在的存档。",
    "invalid_session_payload": "这份备份里有读不出来的团，没有动现在的存档。",
    "invalid_manifest": "这份备份缺了同名的 .json 文件。把它们放在一起再试。",
    "backup_verification_failed": "这份备份和它的 .json 文件对不上，可能被改过或没拷完整。",
    "backup_changed_during_copy": "备份的时候存档还在变。停下服务再试一次。",
    "campaign_changed_during_copy": "恢复的时候存档还在变，已经停手。再试一次。",
    "campaign_changed_after_preview": "你确认的时候存档又变了，没有恢复。再选一次。",
    "backup_changed_after_preview": "你确认的时候这份备份变了，没有恢复。再选一次。",
    "restore_preview_expired": "等得太久了。再选一次备份。",
    "campaign_in_use": "存档还在用。关掉别的跑团桌窗口再试。",
    "unsafe_campaign_use_file": "看不出存档有没有在用，没有动它。",
    "pending_sqlite_journal": "存档上次没有正常关闭。先点“继续跑团”打开一次，再来恢复。",
    "incompatible_schema": "这份备份是别的版本存的，用不了。",
    "backup_failed": "没有备份成。看看磁盘是不是满了。",
    "restore_failed": "没有恢复成。原来的存档还在。",
    "restored_database_invalid": "恢复出来的存档有问题。旧存档留在备份文件夹里。",
    "invalid_bundle": "这不是能用的备份文件。",
    "bundle_too_large": "存档太大，装不进一个文件。请用“备份”，再把整个备份文件夹拷走。",
    "insufficient_archive_space": "磁盘空间不够。腾出一些再试。",
    "invalid_export_path": "文件名要以 .cocsave 结尾，存在这台电脑上。",
    "export_path_exists": "已经有同名的文件了。换个名字。",
    "export_failed": "没有存成。看看磁盘是不是满了，或者换个位置。",
    "import_failed": "读不了这个备份文件。看看它是不是还在。",
}


def describe_archive_problem(code: str) -> str:
    return _PROBLEMS.get(code, "没有做成，存档没有变。")


@dataclass(frozen=True, slots=True)
class SavesSummary:
    tables: int
    latest_title: str
    last_backup: datetime | None

    @property
    def text(self) -> str:
        if not self.tables:
            return "还没有团。先开一个，或者试玩看看。"
        return f"上次玩的是《{self.latest_title or '未命名的团'}》，一共 {self.tables} 个团。"


def summarize_saves(root: Path) -> SavesSummary:
    """A quick look for the window. Anything unreadable is left for the service to explain."""
    count, title = 0, ""
    try:
        path = saves_path(root)
        if path.is_file():
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as saves:
                count = int(saves.execute("SELECT COUNT(*) FROM sessions").fetchone()[0])
                row = saves.execute(
                    "SELECT json_extract(session_json, '$.scenario.title') FROM sessions "
                    "ORDER BY updated_at DESC, session_id DESC LIMIT 1").fetchone()
                title = str(row[0] or "") if row else ""
    except (OSError, ValueError, sqlite3.Error):
        count, title = 0, ""
    kept = [*(root / BACKUPS).glob("*.sqlite")]
    newest = max((path.stat().st_mtime for path in kept), default=None)
    return SavesSummary(count, title, datetime.fromtimestamp(newest) if newest else None)


def restore_question(preview: CampaignRestorePreview) -> str:
    if not preview.current_exists:
        current = "这里现在没有存档。"
    elif preview.current_session_count is None:
        current = "现在的存档读不出来，会先原样留一份。"
    else:
        current = f"现在的存档有 {preview.current_session_count} 个团，会先备份一份。"
    titles = "、".join(f"《{title}》" for title in preview.recent_scenario_titles) or "（空的）"
    return (
        f"{' '.join(preview.source_name.split())[:120]}\n"
        f"里面有 {preview.session_count} 个团：{titles}\n\n"
        f"{current}\n换过的加入码不会变回旧的。\n\n用这份备份换掉现在的存档吗？"
    )
