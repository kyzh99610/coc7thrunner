"""One thing a model may ask the program to work out. The answer is a sentence it can pass on as it stands."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

Rules = Literal["coc7", "dnd5"]
Chair = Literal["keeper", "player"]
LONGEST_ANSWER = 1500
ONLY_IF_SAID = {"only_if_said": True}  # On a choice nobody fills in unasked: a form tempts a small model to find a disadvantage.
NOT_HERE = "资料里没有"  # How a tool begins when the thing asked for is not on its shelf. That is an answer too.


class Given(BaseModel):
    """What a tool is told. Small models send numbers as text and leave things out as null; both are fine."""
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, coerce_numbers_to_str=True)


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    what: str
    given: type[Given]
    work: Callable[[Any], str]
    rules: tuple[Rules, ...]
    keeper_only: bool = False

    def schema(self) -> dict[str, Any]:
        made = self.given.model_json_schema()
        return {"type": "object", "properties": {name: _plain(part) for name, part in made.get("properties", {}).items()},
                "required": made.get("required", [])}


    def only_if_said(self) -> set[str]:
        return {name for name, part in self.given.model_json_schema().get("properties", {}).items() if part.get("only_if_said")}


def _plain(part: Mapping[str, Any]) -> dict[str, Any]:
    """No titles, no nulls: less to read, and nothing a small model trips over."""
    kept = {key: value for key, value in part.items() if key not in {"title", "default", *ONLY_IF_SAID}}
    choices = [one for one in kept.pop("anyOf", []) if one.get("type") != "null"]
    for one in choices[:1]:
        kept = {**_plain(one), **kept}
    if isinstance(kept.get("items"), Mapping):
        kept["items"] = _plain(kept["items"])
    return kept


class Toolbox:
    def __init__(self, tools: Iterable[Tool]) -> None:
        self.tools = {tool.name: tool for tool in tools}

    def for_chair(self, rules: Rules | None = None, chair: Chair = "keeper") -> list[Tool]:
        return [tool for tool in self.tools.values()
                if (rules is None or rules in tool.rules) and (chair == "keeper" or not tool.keeper_only)]

    def use(self, name: str, arguments: Any, *, chair: Chair = "keeper") -> tuple[str, bool]:
        """What came of it, and whether it worked. A wrong call gets a sentence back that says what to change."""
        tool = self.tools.get(name)
        if tool is None or chair == "player" and tool.keeper_only:
            return f"没有“{str(name)[:40]}”这个工具。有：{'、'.join(one.name for one in self.for_chair(chair=chair))}。", False
        given = {key: value for key, value in arguments.items() if value not in (None, "")} if isinstance(arguments, Mapping) else {}
        try:
            return tool.work(tool.given.model_validate(given))[:LONGEST_ANSWER], True
        except ValidationError as exc:
            return "填得不对：" + "；".join(_wrong(tool, one) for one in exc.errors()[:4]) + "。", False
        except (ValueError, LookupError) as exc:
            return str(exc)[:300], False


def _wrong(tool: Tool, error: Mapping[str, Any]) -> str:
    where = str(error["loc"][0]) if error.get("loc") else ""
    limits = error.get("ctx") or {}
    if error["type"] == "missing":
        return f"少了 {where}"
    if "ge" in limits:
        return f"{where} 至少是 {limits['ge']}"
    if "le" in limits:
        return f"{where} 最多是 {limits['le']}"
    if error["type"] in {"literal_error", "enum"}:
        return f"{where} 只能是 {limits.get('expected', '')}"
    return f"{where} 看不懂" if where else str(error.get("msg", "")).removeprefix("Value error, ")
