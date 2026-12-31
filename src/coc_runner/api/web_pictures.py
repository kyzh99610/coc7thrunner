"""Pictures on the Keeper's desk and in front of the players."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from html import escape
from typing import Any

from fastapi import Request
from fastapi.responses import Response

from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.api.web_roll_form import investigator_names, render_people_choice
from coc_runner.application.pictures import KeeperPictureUpload
from coc_runner.domain.pictures import MAX_PICTURE_BYTES, PICTURE_SHOWN

VIEWER_FIELD = "picture_viewer__"
_ACCEPT = "image/png,image/jpeg,image/webp"


def render_picture(base: str, picture: Mapping[str, Any]) -> str:
    """A picture as it lies on the table; pressing it opens it large."""
    source = escape(f'{base}/pictures/{picture["picture_id"]}', quote=True)
    title = escape(str(picture.get("title") or "一张图"), quote=True)
    return (f'<figure class="picture"><a href="{source}" target="_blank" rel="noopener" data-picture="{title}">'
            f'<img src="{source}" alt="{title}" loading="lazy" width="{int(picture.get("width") or 1)}" height="{int(picture.get("height") or 1)}">'
            f"</a><figcaption>{title}</figcaption></figure>")


def render_event_picture(base: str, event: Mapping[str, Any]) -> str:
    """The picture an entry in any record is about, if it is about one."""
    payload = event.get("structured_payload") or {}
    return render_picture(base, payload) if payload.get("control_type") == PICTURE_SHOWN else ""


def shown_pictures(events: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Each picture once, the latest first."""
    found = {payload["picture_id"]: payload for event in events
             if (payload := event.get("structured_payload") or {}).get("control_type") == PICTURE_SHOWN}
    last = {payload["picture_id"]: index for index, event in enumerate(events)
            if (payload := event.get("structured_payload") or {}).get("control_type") == PICTURE_SHOWN}
    return sorted(found.values(), key=lambda one: -last[one["picture_id"]])


def render_player_pictures(base: str, events: Sequence[Mapping[str, Any]]) -> str:
    pictures = shown_pictures(events)
    if not pictures:
        return ""
    return ('<section id="investigator-pictures" class="surface"><h2>看过的图</h2><div class="picture-wall">'
            + "".join(render_picture(base, one) for one in pictures) + "</div></section>")


def render_keeper_pictures(session_id: str, snapshot: Mapping[str, Any]) -> str:
    base = f"/app/sessions/{session_id}/keeper"
    names = investigator_names(snapshot)
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
              f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">')
    people = [p["actor_id"] for p in snapshot.get("participants") or [] if p.get("kind") == "human"]
    seen: dict[str, set[str]] = {}
    for event in snapshot.get("timeline") or []:
        payload = event.get("structured_payload") or {}
        if payload.get("control_type") == PICTURE_SHOWN:
            seen.setdefault(payload["picture_id"], set()).update(event.get("visible_to") or people)
    cards = []
    for one in reversed(snapshot.get("pictures") or []):
        url = escape(f'{base}/pictures/{one["picture_id"]}', quote=True)
        watched = seen.get(one["picture_id"], set())
        still = [actor for actor in people if actor not in watched]
        said = ("大家都看过了。" if watched and not still
                else f'看过的人：{"、".join(names.get(actor, actor) for actor in people if actor in watched)}。' if watched
                else "玩家还没看过。")
        show = (f'<form class="form-stack" method="post" action="{url}/show">{hidden}'
                + render_people_choice(snapshot, dict.fromkeys(still), VIEWER_FIELD, "给谁看", tick_all=True)
                + '<button class="button-button" type="submit">给他们看</button></form>') if still else ""
        cards.append(f'<article class="list-card picture-card">{render_picture(base, one)}<div class="form-stack">'
                     f'<p class="helper">{escape(said)}</p>{show}'
                     f'<form method="post" action="{url}/drop">{hidden}<button class="button-button ghost" type="submit" '
                     f'data-confirm="再点一次，从这里拿掉">拿掉</button></form></div></article>')
    return f'''<form class="form-stack" method="post" enctype="multipart/form-data" action="{escape(base, quote=True)}/pictures">{hidden}
        <label>选一张图（地图、照片、信件都行）<input type="file" name="picture" accept="{_ACCEPT}" required data-picture-file></label>
        <label>叫什么（玩家看得到，可以不写）<input name="title" maxlength="80" placeholder="例如：旧码头的地图"></label>
        <div class="toolbar"><button class="button-button" type="submit" name="show" value="everyone">马上给大家看</button>
          <button class="button-button secondary" type="submit" name="show" value="later">先收着</button></div></form>
      {'<div class="card-list">' + "".join(cards) + "</div>" if cards else ""}'''


async def read_picture_upload(request: Request) -> tuple[KeeperPictureUpload, bytes, str]:
    upload = await read_single_multipart_file(
        request, field_name="picture", max_file_bytes=MAX_PICTURE_BYTES,
        allowed_content_types=frozenset({*_ACCEPT.split(","), "image/heic", "image/heif", "application/octet-stream"}),
        error_code_prefix="picture", error_scope="picture", file_label="PNG、JPG 或 WebP 图片")
    form = upload.fields
    return KeeperPictureUpload(
        operator_id=form.get("operator_id") or "", expected_state_version=form.get("expected_state_version") or 0,
        title=form.get("title") or "", show_everyone=form.get("show") == "everyone",
    ), upload.content, upload.filename


def picture_response(request: Request, picture_id: str, stored: tuple[str, bytes]) -> Response:
    """The browser may keep it but asks each time, so it is gone once the seat is."""
    headers = {
        "Cache-Control": "private, no-cache", "ETag": f'"{picture_id}"', "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox", "Content-Disposition": "inline",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if request.headers.get("if-none-match") == headers["ETag"]:
        return Response(status_code=304, headers=headers)
    return Response(stored[1], media_type=stored[0], headers=headers)
