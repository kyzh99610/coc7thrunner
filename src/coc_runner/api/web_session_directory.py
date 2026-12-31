from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from html import escape
from urllib.parse import quote, urlencode

from coc_runner.domain.models import SessionState


CAMPAIGN_HISTORY_PAGE_SIZE = 12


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


def keeper_directory_entry(session: SessionState) -> DirectoryEntry:
    continuity = session.continuity
    return DirectoryEntry(
        session_id=session.session_id,
        title=session.scenario.title,
        status=session.status.value,
        updated_at=session.updated_at.isoformat(),
        previous_session_id=continuity.previous_session_id if continuity else "",
        sequence_number=continuity.sequence_number if continuity else 1,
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


def _render_campaign_history(
    completed: tuple[DirectoryEntry, ...], card_for: Callable[[str], str], *,
    group_id: str, section_id: str, selected: bool, requested_page: int,
) -> str:
    if not completed:
        return ""
    anchor = f"{section_id}-history-{group_id}"
    size = CAMPAIGN_HISTORY_PAGE_SIZE
    pages = (len(completed) + size - 1) // size
    page = min(max(requested_page, 1), pages) if selected else 1
    start = (page - 1) * size
    displayed = completed[start:start + size]
    cards = "".join(
        f'<div class="campaign-case"><p class="helper">第 {entry.sequence_number} 场 · 已结束</p>'
        f'{card_for(entry.session_id)}</div>' for entry in displayed
    )

    def nav_link(target: int, label: str) -> str:
        query = urlencode({"history_section": section_id, "history_group": group_id, "history_page": target})
        url = f"/app/sessions?{query}#{quote(anchor, safe='')}"
        return f'<a class="button-link ghost" href="{escape(url, quote=True)}">{label}</a>'

    pager = ""
    if pages > 1:
        links = ((nav_link(1, "最新一页") if page > 2 else "")
                 + (nav_link(page - 1, "较新一页") if page > 1 else "")
                 + (nav_link(page + 1, "较早一页") if page < pages else "")
                 + (nav_link(pages, "最早一页") if page < pages - 1 else ""))
        pager = (
            f'<nav aria-label="往期分页"><p class="helper">第 {page} / {pages} 页 · '
            f'显示第 {start + 1}–{start + len(displayed)} 条，共 {len(completed)} 条</p>'
            f'<div class="toolbar">{links}</div></nav>'
        )
    details_id = f' id="{escape(anchor, quote=True)}"' if pages > 1 else ""
    return (
        f'<details class="campaign-history"{details_id}{" open" if selected else ""}>'
        f'<summary>之前的场次（{len(completed)}）</summary>{pager}'
        f'<div class="card-list">{cards}</div></details>'
    )


def render_campaign_directory(
    entries: Sequence[DirectoryEntry], cards: Mapping[str, str] | Callable[[str], str], *,
    heading: str, section_id: str,
    history_section: str = "", history_group: str = "", history_page: int = 1,
) -> str:
    if not entries:
        return ""
    groups = group_visible_campaigns(entries)
    card_for = cards if callable(cards) else cards.__getitem__
    rendered: list[str] = []
    for group in groups:
        ongoing = sorted(group.ongoing, key=lambda item: (
            {"active": 0, "paused": 1, "planned": 2}.get(item.status, 3),
            -item.sequence_number, item.session_id,
        ))
        if len(group.entries) == 1:
            rendered.append(card_for(group.entries[0].session_id))
            continue
        current = "".join(
            f'<div class="campaign-case"><p class="helper">第 {entry.sequence_number} 场</p>'
            f'{card_for(entry.session_id)}</div>' for entry in ongoing
        )
        if len(ongoing) > 1:
            current = '<p class="helper">有几场还没结束，选一场继续。</p>' + current
        if not current:
            current = '<p class="helper">都已经结束了。</p>'
        first = group.entries[0]
        history_html = _render_campaign_history(
            group.completed, card_for, group_id=first.session_id, section_id=section_id,
            selected=history_section == section_id and history_group == first.session_id,
            requested_page=history_page,
        )
        rendered.append(
            '<article class="list-card campaign-directory-group">'
            f'<h3>{escape(first.title)}<span class="helper"> · 一共 {len(group.entries)} 场</span></h3>'
            f'<div class="card-list">{current}</div>{history_html}</article>'
        )
    return (
        f'<section id="{escape(section_id, quote=True)}" class="surface">'
        f'<h2>{escape(heading)}</h2>'
        f'<div class="card-list">{"".join(rendered)}</div></section>'
    )
