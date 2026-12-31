"""Pictures the Keeper shows the players: maps, photographs, a scanned letter.

A picture is taken apart and put back together from the parts that draw it, so where and when
a photograph was taken, who took it and anything glued on behind it never reach the players.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import struct
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PICTURE_SHOWN = "keeper_picture_shown"
MAX_PICTURE_BYTES = 6 * 1024 * 1024
MAX_PICTURES = 60
MAX_SIDE = 12_000
_NOT_A_PICTURE = "这张图读不出来。请换一张 PNG、JPG 或 WebP 图片。"

MediaType = Literal["image/png", "image/jpeg", "image/webp"]


@dataclass(frozen=True, slots=True)
class CleanPicture:
    content: bytes
    media_type: MediaType
    width: int
    height: int

    @property
    def picture_id(self) -> str:
        return sha256(self.content).hexdigest()


class SessionPicture(BaseModel):
    """What the Keeper has at hand. Players only ever learn of it from the event that shows it."""
    model_config = ConfigDict(extra="forbid")

    picture_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    title: str = Field(min_length=1, max_length=80)
    width: int = Field(ge=1, le=MAX_SIDE)
    height: int = Field(ge=1, le=MAX_SIDE)
    added_at: datetime


def clean_picture(content: bytes) -> CleanPicture:
    try:
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            picture = _png(content)
        elif content.startswith(b"\xff\xd8\xff"):
            picture = _jpeg(content)
        elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            picture = _webp(content)
        elif content[4:8] == b"ftyp":
            raise ValueError("手机的 HEIC 照片在这里打不开。请先存成 JPG，或截个图再传。")
        else:
            raise ValueError(_NOT_A_PICTURE)
    except (struct.error, IndexError) as exc:
        raise ValueError(_NOT_A_PICTURE) from exc
    if not (1 <= picture.width <= MAX_SIDE and 1 <= picture.height <= MAX_SIDE):
        raise ValueError(f"这张图太大了，长宽都不能超过 {MAX_SIDE} 像素。")
    return picture


def _png(content: bytes) -> CleanPicture:
    kept, at, size = bytearray(content[:8]), 8, (0, 0)
    drawn = False
    while True:
        length, kind = struct.unpack_from(">I4s", content, at)
        chunk = content[at:at + 12 + length]
        if len(chunk) != 12 + length or (at == 8) != (kind == b"IHDR"):
            raise ValueError(_NOT_A_PICTURE)
        if kind == b"IHDR":
            size = struct.unpack_from(">II", content, at + 8)
        # Capital first letter: needed to draw it. The others kept here are colours, never words or places.
        if kind[:1].isupper() or kind in {b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"acTL", b"fcTL", b"fdAT"}:
            kept += chunk
        drawn = drawn or kind == b"IDAT"
        at += 12 + length
        if kind == b"IEND":
            break
    if not drawn:
        raise ValueError(_NOT_A_PICTURE)
    return CleanPicture(bytes(kept), "image/png", *size)


def _jpeg(content: bytes) -> CleanPicture:
    kept, at, size, turned = bytearray(b"\xff\xd8"), 2, (0, 0), b""
    while True:
        if content[at] != 0xFF:
            raise ValueError(_NOT_A_PICTURE)
        while content[at + 1] == 0xFF:
            at += 1
        marker = content[at + 1]
        if marker == 0xD9:
            break
        length = struct.unpack_from(">H", content, at + 2)[0]
        segment = content[at:at + 2 + length]
        if length < 2 or len(segment) != 2 + length:
            raise ValueError(_NOT_A_PICTURE)
        at += 2 + length
        if marker == 0xE1 and segment[4:10] == b"Exif\0\0":
            turned = turned or _which_way_up(segment[10:])
        elif not (0xE0 <= marker <= 0xEF or marker == 0xFE) or marker in {0xE0, 0xE2, 0xEE}:
            if 0xC0 <= marker <= 0xCF and marker not in {0xC4, 0xC8, 0xCC}:
                height, width = struct.unpack_from(">HH", segment, 5)
                size = (width, height)
            kept += segment
        if marker == 0xDA:
            start = at
            while content[at] != 0xFF or content[at + 1] == 0 or 0xD0 <= content[at + 1] <= 0xD7:
                at += 1
            kept += content[start:at]
    if size == (0, 0) or b"\xff\xda" not in kept:
        raise ValueError(_NOT_A_PICTURE)
    return CleanPicture(bytes(kept[:2]) + turned + bytes(kept[2:]) + b"\xff\xd9", "image/jpeg", *size)


def _which_way_up(tiff: bytes) -> bytes:
    """A phone photograph keeps only which side is up."""
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if order is None:
        return b""
    try:
        first = struct.unpack_from(order + "I", tiff, 4)[0]
        for index in range(min(struct.unpack_from(order + "H", tiff, first)[0], 200)):
            tag, _, _, value = struct.unpack_from(order + "HHIH", tiff, first + 2 + index * 12)
            if tag == 0x0112 and 2 <= value <= 8:
                body = b"Exif\0\0" + b"MM\0*" + struct.pack(">IHHHIHHI", 8, 1, 0x0112, 3, 1, value, 0, 0)
                return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
    except struct.error:
        pass
    return b""


def _webp(content: bytes) -> CleanPicture:
    end = 8 + struct.unpack_from("<I", content, 4)[0]
    if end > len(content) + 1:
        raise ValueError(_NOT_A_PICTURE)
    kept, at, size = bytearray(), 12, (0, 0)
    while at + 8 <= min(end, len(content)):
        kind, length = struct.unpack_from("<4sI", content, at)
        body = bytearray(content[at + 8:at + 8 + length])
        if len(body) != length:
            raise ValueError(_NOT_A_PICTURE)
        at += 8 + length + (length & 1)
        if kind == b"VP8X":
            body[0] &= ~0x0C  # no longer carries words about itself
            size = (int.from_bytes(body[4:7], "little") + 1, int.from_bytes(body[7:10], "little") + 1)
        elif kind == b"VP8 " and size == (0, 0):
            if body[3:6] != b"\x9d\x01\x2a":
                raise ValueError(_NOT_A_PICTURE)
            size = tuple(side & 0x3FFF for side in struct.unpack_from("<HH", body, 6))
        elif kind == b"VP8L" and size == (0, 0):
            bits = struct.unpack_from("<I", body, 1)[0]
            size = ((bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1)
        if kind in {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}:
            kept += struct.pack("<4sI", kind, length) + body + b"\0" * (length & 1)
    if size == (0, 0):
        raise ValueError(_NOT_A_PICTURE)
    return CleanPicture(b"RIFF" + struct.pack("<I", len(kept) + 4) + b"WEBP" + bytes(kept), "image/webp", *size)
