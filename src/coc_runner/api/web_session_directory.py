from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html import escape
from typing import Any


@dataclass(frozen=True)
class DirectoryEntry:
    session_id: str
    title: str
    status: str
    updated_at: str
    previous_session_id: str = ""
    sequence_number: int = 1


@dataclass(frozen=True)
class CampaignGroup:
    entries: tuple[DirectoryEntry, ...]

    @property
    def ongoing(self) -> tuple[DirectoryEntry, ...]:
        return tuple(entry for entry in self.entries if entry.status != "completed")

    @property
    def completed(self) -> tuple[DirectoryEntry, ...]:
        return tuple(entry for entry in reversed(self.entries) if entry.status == "completed")


def keeper_directory_entry(session: Mapping[str, Any]) -> DirectoryEntry:
    continuity = session.get("continuity") or {}
    return DirectoryEntry(
        session_id=session["session_id"],
        title=session["scenario"]["title"],
        status=session["status"],
        updated_at=session["updated_at"],
        previous_session_id=continuity.get("previous_session_id", ""),
        sequence_number=continuity.get("sequence_number", 1),
    )


def investigator_directory_entry(entry: Mapping[str, str]) -> DirectoryEntry:
    return DirectoryEntry(
        session_id=entry["session_id"], title=entry["title"], status=entry["status"],
        updated_at=entry["updated_at"],
        previous_session_id=entry.get("previous_session_id", ""),
        sequence_number=int(entry.get("sequence_number", "1")),
    )


def group_visible_campaigns(entries: Sequence[DirectoryEntry]) -> tuple[CampaignGroup, ...]:
    """Group only explicit edges whose two endpoints are already authorized."""
    by_id = {entry.session_id: entry for entry in entries}
    neighbors: dict[str, set[str]] = {session_id: set() for session_id in by_id}
    for entry in entries:
        parent = by_id.get(entry.previous_session_id)
        if parent is not None and parent.sequence_number + 1 == entry.sequence_number:
            neighbors[parent.session_id].add(entry.session_id)
            neighbors[entry.session_id].add(parent.session_id)
    groups: list[CampaignGroup] = []
    visited: set[str] = set()
    for entry in entries:
        if entry.session_id in visited:
            continue
        pending = [entry.session_id]
        members: list[DirectoryEntry] = []
        while pending:
            session_id = pending.pop()
            if session_id in visited:
                continue
            visited.add(session_id)
            members.append(by_id[session_id])
            pending.extend(neighbors[session_id] - visited)
        groups.append(CampaignGroup(tuple(sorted(
            members, key=lambda item: (item.sequence_number, item.updated_at, item.session_id),
        ))))
    groups.sort(key=lambda group: max(entry.updated_at for entry in group.entries), reverse=True)
    groups.sort(key=lambda group: not bool(group.ongoing))
    return tuple(groups)


def render_campaign_directory(
    entries: Sequence[DirectoryEntry], cards: Mapping[str, str], *,
    heading: str, description: str, section_id: str,
) -> str:
    if not entries:
        return ""
    groups = group_visible_campaigns(entries)
    rendered: list[str] = []
    for group in groups:
        ongoing = sorted(group.ongoing, key=lambda item: (
            {"active": 0, "paused": 1, "planned": 2}.get(item.status, 3),
            -item.sequence_number, item.session_id,
        ))
        current = "".join(
            f'<div class="campaign-case"><p class="helper">第 {entry.sequence_number} 案</p>'
            f'{cards[entry.session_id]}</div>' for entry in ongoing
        )
        if len(ongoing) > 1:
            current = '<p class="helper">本团有多个未结束案件，请选择要继续的一案。</p>' + current
        if not current:
            current = '<p class="helper">当前可见案件均已结束，可展开往期记录回顾。</p>'
        history = "".join(
            f'<div class="campaign-case"><p class="helper">第 {entry.sequence_number} 案 · 已结束</p>'
            f'{cards[entry.session_id]}</div>' for entry in group.completed
        )
        history_html = (
            '<details class="campaign-history">'
            f'<summary>往期案件（{len(group.completed)}）</summary>'
            f'<div class="card-list">{history}</div></details>' if history else ""
        )
        rendered.append(
            '<article class="list-card campaign-directory-group">'
            f'<h3>{escape(group.entries[0].title)} · 团档案</h3>'
            f'<div class="card-list">{current}</div>{history_html}</article>'
        )
    return (
        f'<section id="{escape(section_id, quote=True)}" class="surface">'
        f'<h2>{escape(heading)}</h2><p>{escape(description)}</p>'
        f'<div class="card-list">{"".join(rendered)}</div></section>'
    )
