"""What is said across the table and not in the story: a question to the Keeper, a joke, "who is going first?"."""
from __future__ import annotations

from collections.abc import Collection
import re

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.models import SessionEvent, SessionState

TABLE_TALK = "table_talk"
_ASKS = re.compile(r"[?？]|[吗么呢嘛不][。.…~～！!]*$|什么|怎么|哪|谁|多少|几[个层点人次天把]|能不能|可不可以|有没有|是不是|主持|(?i:\bkp\b|\bdm\b|\bgm\b)|守秘人|求|想问|请问")


class TableTalkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    actor_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=300)
    private: bool = False  # Between this player and the Keeper.


def only_talk(written: str) -> str:
    """What stands in the brackets if all of it does, the way players have always marked what their character does not say. Otherwise nothing."""
    text = written.strip()
    if not text.startswith(("（", "(")):
        return ""
    depth, last = 0, len(text) - 1
    for index, sign in enumerate(text):
        depth += (sign in "（(") - (sign in "）)")
        if depth == 0 and index < last and not text[index + 1:].lstrip().startswith(("（", "(")) and text[index + 1:].strip():
            return ""  # "（悄悄地）我溜进去" is a deed.
    inside = re.sub(r"^[（(]+|[）)]+$", "", text).strip()
    return re.sub(r"[）)]\s*[（(]", " ", inside)


def wants_an_answer(text: str) -> bool:
    return bool(_ASKS.search(text))


def talk(session: SessionState) -> list[SessionEvent]:
    return [event for event in session.timeline if event.structured_payload.get("control_type") == TABLE_TALK]


def unanswered(session: SessionState, people: Collection[str], heard: Collection[str]) -> list[SessionEvent]:
    """Questions of these players nobody has reacted to yet. What one of them asked privately is never mixed with what all may hear."""
    waiting = [event for event in talk(session) if event.actor_id in people and event.event_id not in heard and wants_an_answer(str(event.structured_payload.get("said") or ""))]
    return [event for event in waiting if event.visible_to == waiting[0].visible_to][-4:]
