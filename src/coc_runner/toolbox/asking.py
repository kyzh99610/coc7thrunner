"""Somebody at the table asks a rules question in plain words. The model looks things up and the program does the sums."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Protocol

from coc_runner.toolbox.box import TOOLBOX
from coc_runner.toolbox.finding import facts
from coc_runner.toolbox.skills import skill_for
from coc_runner.toolbox.tool import Chair, Rules, Tool

ROUNDS = 3  # of looking things up; then it has to answer with what it has.
AT_ONCE = 4
LONGEST_QUESTION = 400
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "local_llm" / "rules_answer_system_prompt.txt"
_GAMES = {"coc7": "《克苏鲁的呼唤》第七版", "dnd5": "《龙与地下城》第五版"}
_CHECK = "先用合适的工具核对一遍数字，再重新回答我刚才的问题。没有合适的工具，就照规则再说一次。别提核对这件事。"
_CHAIRS = {"keeper": "主持人", "player": "玩家"}


class CannotUseTools(Exception):
    """This model was not made to call tools."""


class Talks(Protocol):
    def converse(
        self, messages: Sequence[Mapping[str, Any]], *, tools: Sequence[Mapping[str, Any]], temperature: float, max_output_tokens: int,
    ) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class Used:
    tool: str
    said: str


@dataclass(slots=True)
class Answer:
    text: str
    used: list[Used] = field(default_factory=list)


def offered(tools: Sequence[Tool]) -> list[dict[str, Any]]:
    return [{"type": "function", "function": {"name": tool.name, "description": tool.what, "parameters": tool.schema()}} for tool in tools]


def ask(model: Talks, question: str, *, rules: Rules, chair: Chair = "keeper", notes: Sequence[str] = ()) -> Answer:
    """``notes``: paragraphs of the table's own that share words with the question. They come before the book."""
    prompt = _PROMPT.read_text(encoding="utf-8").replace("{{game}}", _GAMES[rules]).replace("{{chair}}", _CHAIRS[chair])
    prompt = prompt.replace("{{skill}}", skill_for(rules, chair).body)
    looked_up = [said for _, said in facts(question, chair)] if rules == "dnd5" else []
    if looked_up:
        prompt += "\n\n## 资料里查到的\n" + "\n".join(f"- {said}" for said in looked_up)
    if notes:
        prompt += "\n\n## 这张桌子自己的规定（和上面不一样时照这里）\n" + "\n".join(f"- {' '.join(note.split())[:300]}" for note in notes[:5])
    messages: list[dict[str, Any]] = [{"role": "system", "content": prompt}, {"role": "user", "content": " ".join(question.split())[:LONGEST_QUESTION]}]
    tools, used = offered(TOOLBOX.for_chair(rules, chair)), []
    unsure = bool(looked_up or re.search(r"\d", question))  # Something to work out: an answer off the top of its head will not do.
    for turn in range(ROUNDS + 1):
        try:
            said = model.converse(messages, tools=tools if turn < ROUNDS else [], temperature=.1, max_output_tokens=400)
        except CannotUseTools:
            tools = []
            said = model.converse(messages, tools=[], temperature=.1, max_output_tokens=400)
        calls = [one for one in said.get("tool_calls") or [] if isinstance(one, Mapping) and isinstance(one.get("function"), Mapping)][:AT_ONCE]
        if not calls and tools and unsure and not used and turn == 0:
            messages += [{"role": "assistant", "content": said.get("content") or ""}, {"role": "user", "content": _CHECK}]
            continue
        if not calls or not tools or turn == ROUNDS:
            break
        messages.append({"role": "assistant", "content": said.get("content") or "", "tool_calls": calls})
        for call in calls:
            name, arguments = str(call["function"].get("name") or ""), call["function"].get("arguments")
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    arguments = {}
            result, worked = TOOLBOX.use(name, arguments, chair=chair)
            if worked:
                used.append(Used(name, result))
            messages.append({"role": "tool", "tool_call_id": str(call.get("id") or name), "name": name, "content": result})
    text = _plain(str(said.get("content") or ""))
    return Answer(text or "".join(one.said for one in used[-1:]), used)


def _plain(text: str) -> str:
    """What a small model writes around its answer: thoughts, stars and headings."""
    text = re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S)
    text = re.sub(r"^\s*#+\s*|\*\*|`", "", text, flags=re.M)
    return re.sub(r"\n{2,}", "\n", text).strip()[:1200]
