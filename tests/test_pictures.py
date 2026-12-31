"""Maps and photographs: who sees them, and what is left out of them."""
from __future__ import annotations

import struct
import zlib

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.pictures import MAX_PICTURE_BYTES, clean_picture
from coc_runner.infrastructure.models import SessionPictureRecord
from tests.helpers import part
from tests.test_keeper_supervised_clue_discovery_resolution import KEEPER_ID, _start_session

SECRET = b"GPS 31.2304N 121.4737E"


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png(shade: int = 0, *, width: int = 3, height: int = 2, extra: bytes = b"") -> bytes:
    rows = b"".join(b"\0" + bytes([shade]) * 3 * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + extra
            + _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b""))


def _segment(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


def jpeg(*, turned: int = 6) -> bytes:
    exif = b"Exif\0\0II*\0" + struct.pack("<IHHHIHHI", 8, 1, 0x0112, 3, 1, turned, 0, 0) + SECRET
    return (b"\xff\xd8" + _segment(0xE0, b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0") + _segment(0xE1, exif)
            + _segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + SECRET) + _segment(0xFE, SECRET)
            + _segment(0xDB, b"\0" + b"\x01" * 64) + _segment(0xC0, struct.pack(">BHHB", 8, 40, 60, 1) + b"\x01\x11\0")
            + _segment(0xDA, b"\x01\x01\0\0\x3f\0") + b"\x12\xff\0\x34\xff\xd0\x56" + b"\xff\xd9" + SECRET)


def webp() -> bytes:
    def piece(kind: bytes, body: bytes) -> bytes:
        return struct.pack("<4sI", kind, len(body)) + body + b"\0" * (len(body) & 1)
    body = (piece(b"VP8X", bytes([0x0C, 0, 0, 0]) + (59).to_bytes(3, "little") + (39).to_bytes(3, "little"))
            + piece(b"VP8 ", b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", 60, 40) + b"\x01\x02\x03")
            + piece(b"EXIF", SECRET + b"!") + piece(b"XMP ", SECRET))
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


def _session(client: TestClient, session_id: str) -> SessionState:
    return client.app.state.session_service.repository.get(session_id)


def _put(client: TestClient, session_id: str, content: bytes, *, name: str = "旧码头.png", status: int = 200, **fields: str) -> str:
    answer = client.post(f"/app/sessions/{session_id}/keeper/pictures", files={"picture": (name, content, "image/png")}, data={
        "operator_id": KEEPER_ID, "expected_state_version": str(_session(client, session_id).state_version), "show": "later", **fields})
    assert answer.status_code == status, answer.text
    return answer.text


def _act(client: TestClient, session_id: str, step: str, picture_id: str, *actors: str, status: int = 200) -> str:
    answer = client.post(f"/app/sessions/{session_id}/keeper/pictures/{picture_id}/{step}", data={
        "operator_id": KEEPER_ID, "expected_state_version": str(_session(client, session_id).state_version),
        **{f"picture_viewer__{actor}": "true" for actor in actors}})
    assert answer.status_code == status, answer.text
    return answer.text


def test_only_what_draws_the_picture_is_kept() -> None:
    dressed = clean_picture(png(extra=_chunk(b"tEXt", b"Comment\0" + SECRET) + _chunk(b"eXIf", SECRET)) + SECRET)
    assert dressed.content == png() and (dressed.width, dressed.height) == (3, 2)
    photograph = clean_picture(jpeg())
    assert SECRET not in photograph.content and (photograph.width, photograph.height) == (60, 40)
    assert photograph.content.endswith(b"\x12\xff\0\x34\xff\xd0\x56\xff\xd9")
    assert photograph.content.count(b"Exif\0\0") == 1, "which side is up stays"
    assert clean_picture(photograph.content) == photograph
    assert b"Exif" not in clean_picture(jpeg(turned=1)).content
    scan = clean_picture(webp())
    assert SECRET not in scan.content and (scan.width, scan.height) == (60, 40) and scan.content[20] == 0
    assert struct.unpack_from("<I", scan.content, 4)[0] == len(scan.content) - 8
    assert clean_picture(scan.content) == scan


@pytest.mark.parametrize("content", [
    b"", b"<svg onload=alert(1)>", b"GIF89a" + b"\0" * 40, png()[:40], jpeg()[:60], webp()[:30],
    b"\x89PNG\r\n\x1a\n" + _chunk(b"IEND", b""), png(width=20_000), b"\0\0\0\x18ftypheic" + b"\0" * 40])
def test_what_is_not_a_picture_is_refused(content: bytes) -> None:
    with pytest.raises(ValueError, match="图|照片"):
        clean_picture(content)


def test_a_picture_waits_until_the_keeper_shows_it(client: TestClient) -> None:
    sid = _start_session(client)
    assert "“旧码头”收好了" in _put(client, sid, png())
    picture_id = _session(client, sid).pictures[0].picture_id
    keeper, one, two = f"/app/sessions/{sid}/keeper", *(f"/app/sessions/{sid}/investigator/investigator-{n}" for n in (1, 2))
    seen = client.get(f"{keeper}/pictures/{picture_id}")
    assert seen.content == png() and seen.headers["content-type"] == "image/png"
    assert seen.headers["x-content-type-options"] == "nosniff" and "sandbox" in seen.headers["content-security-policy"]
    assert client.get(f"{keeper}/pictures/{picture_id}", headers={"If-None-Match": seen.headers["etag"]}).status_code == 304
    for page in (one, two):
        assert client.get(f"{page}/pictures/{picture_id}").status_code == 404
        assert picture_id not in client.get(page).text and "旧码头" not in client.get(page).text
    view = client.app.state.session_service.get_session_view(sid, viewer_role=ViewerRole.INVESTIGATOR, viewer_id="investigator-1")
    assert picture_id not in view.model_dump_json()

    _act(client, sid, "show", picture_id, "investigator-1")
    assert client.get(f"{one}/pictures/{picture_id}").content == png()
    page = client.get(one).text
    assert f"{one}/pictures/{picture_id}" in page and "旧码头" in part(page, "investigator-pictures")
    assert client.get(f"{two}/pictures/{picture_id}").status_code == 404 and picture_id not in client.get(two).text
    assert "看过的人：" in client.get(keeper).text
    assert f"{one}/pictures/{picture_id}" in client.get(f"{one}/recap").text
    assert f"{keeper}/pictures/{picture_id}" in client.get(f"{keeper}/history").text

    _act(client, sid, "drop", picture_id)
    assert _session(client, sid).pictures == []
    assert client.get(f"{one}/pictures/{picture_id}").status_code == 200, "what somebody has seen stays theirs"
    _act(client, sid, "show", picture_id, "investigator-2", status=404)


def test_everyone_sees_one_shown_at_once(client: TestClient) -> None:
    sid = _start_session(client)
    page = _put(client, sid, jpeg(), name="C:\\相册\\DSC_01.jpg", title="一张<b>旧</b>照片", show="everyone")
    assert "&lt;b&gt;旧&lt;/b&gt;" in page and "<b>旧</b>" not in page
    picture = _session(client, sid).pictures[0]
    for actor in ("investigator-1", "investigator-2"):
        assert client.get(f"/app/sessions/{sid}/investigator/{actor}/pictures/{picture.picture_id}").status_code == 200
    assert "大家都看过了" in client.get(f"/app/sessions/{sid}/keeper").text


def test_a_refused_picture_leaves_nothing_behind(client: TestClient) -> None:
    sid = _start_session(client)
    before = _session(client, sid)
    assert "读不出来" in _put(client, sid, b"<script>alert(1)</script>", status=400)
    assert "不能超过" in _put(client, sid, b"\x89PNG" + b"\0" * MAX_PICTURE_BYTES, status=400)
    assert _session(client, sid) == before
    _put(client, sid, png())
    assert "已经在这里了" in _put(client, sid, png(), status=409)
    assert "请选给谁看" in _act(client, sid, "show", _session(client, sid).pictures[0].picture_id, status=400)


def test_a_picture_goes_with_the_last_campaign_that_has_it(client: TestClient) -> None:
    first, second = _start_session(client), _start_session(client)
    for sid in (first, second):
        _put(client, sid, png())
    _put(client, first, png(9), name="另一张.png")
    service = client.app.state.session_service

    def stored() -> int:
        with service.repository.session_factory() as db:
            return db.query(SessionPictureRecord).count()

    assert stored() == 2, "the same picture is kept once"
    service.delete_session(first)
    assert stored() == 1 and client.get(
        f"/app/sessions/{second}/keeper/pictures/{_session(client, second).pictures[0].picture_id}").status_code == 200
    service.delete_session(second)
    assert stored() == 0


def test_players_on_the_network_may_fetch_pictures_and_nothing_else() -> None:
    from starlette.requests import Request

    access = LanInvestigatorAccess(session_id="session-1", host="192.168.1.20", port=8443)

    def allowed(suffix: str, method: str = "GET") -> bool:
        path = f"/app/sessions/session-1/{suffix}"
        return access.allows(Request({"type": "http", "method": method, "path": path, "raw_path": path.encode(), "headers": []}))

    assert allowed("investigator/investigator-1/pictures/" + "a" * 64)
    assert not allowed("investigator/investigator-1/pictures/" + "a" * 64, "POST")
    assert not allowed("investigator/investigator-1/pictures/" + "a" * 63 + "/")
    assert not allowed("keeper/pictures/" + "a" * 64)
