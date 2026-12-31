"""Adventures that come with the program."""

from __future__ import annotations

import json

from pydantic import ValidationError

from coc_runner.dnd.models import Adventure, Scene
from coc_runner.dnd.rules import Refusal

FILE_KIND = "paotuan-dnd-adventure"
MOST_BYTES = 2 * 1024 * 1024


def blank() -> Adventure:
    return Adventure(adventure_id="blank", title="自己写一个", hook="", scenes=[Scene(title="开头", notes="在“剧本”里写下大家看到什么，再一个一个加场景。")])


def built_in() -> tuple[Adventure, ...]:
    from coc_runner.dnd.adventures.silent_bell import SILENT_BELL
    from coc_runner.dnd.adventures.snowline_inn import SNOWLINE_INN

    return SILENT_BELL, SNOWLINE_INN, blank()


def as_file(adventure: Adventure) -> str:
    return json.dumps({"kind": FILE_KIND, "adventure": adventure.model_dump(mode="json")}, ensure_ascii=False, indent=1)


def from_file(content: bytes) -> Adventure:
    try:
        given = json.loads(content.decode("utf-8-sig"))
        if not isinstance(given, dict) or given.get("kind") != FILE_KIND:
            raise ValueError
        return Adventure.model_validate(given.get("adventure"))
    except (ValidationError, ValueError, RecursionError):
        raise Refusal("这不是从跑团桌存出来的剧本文件，读不出来。") from None
