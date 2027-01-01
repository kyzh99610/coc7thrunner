"""Somebody at the table asks a rules question in plain words. The model looks things up and the program does the sums."""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Protocol

from coc_runner.toolbox.box import TOOLBOX
from coc_runner.toolbox.finding import facts
from coc_runner.toolbox.skills import skill_for
from coc_runner.toolbox.tool import NOT_HERE, Chair, Rules, Tool

ROUNDS = 3  # of looking things up; then it has to answer with what it has.
AT_ONCE = 4
LONGEST_QUESTION = 400
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "local_llm" / "rules_answer_system_prompt.txt"
_GAMES = {"coc7": "《克苏鲁的呼唤》第七版", "dnd5": "《龙与地下城》第五版"}
_NONE = "都用不上"
_CHAIRS = {"keeper": "主持人", "player": "玩家"}


class CannotUseTools(Exception):
    """This model was not made to call tools."""


class Talks(Protocol):
    def converse(
        self, messages: Sequence[Mapping[str, Any]], *, tools: Sequence[Mapping[str, Any]], temperature: float, max_output_tokens: int,
        form: dict[str, Any] | None = None,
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


def _look_up(model: Talks, system: Mapping[str, Any], question: str, tools: Sequence[Tool], chair: Chair) -> Used | None:
    """The tool as a form to fill in: first which one, then its numbers.

    Small models say they used a tool when they did not. Any model can fill in a form, also one that was never taught to call tools.
    """
    def filled(task: str, form: dict[str, Any]) -> dict[str, Any]:
        said = model.converse([system, {"role": "user", "content": f"有人问：{question}\n\n{task}"}], tools=[], temperature=0, max_output_tokens=300, form=form)
        try:
            made = json.loads(str(said.get("content") or ""))
        except ValueError:
            return {}
        return made if isinstance(made, dict) else {}

    menu = "\n".join(f"- {tool.name}：{tool.what}" for tool in tools)
    wanted = filled(f"先别回答。要把这个问题算清楚、查清楚，该用下面哪一个工具？真的没有合适的才写“{_NONE}”。\n{menu}",
                    {"type": "object", "properties": {"tool": {"type": "string", "enum": [*(tool.name for tool in tools), _NONE]}}, "required": ["tool"], "additionalProperties": False}).get("tool")
    tool = next((one for one in tools if one.name == wanted), None)
    if tool is None:
        return None
    form, wrong = tool.schema(), ""
    fields = "\n".join(f"- {name}{'' if name in form['required'] else '（问题里没说就不写）'}：{part.get('description', '')}" for name, part in form["properties"].items())
    for _ in range(2):
        given = filled(f"先别回答。用工具 {tool.name}（{tool.what}）来算。从问题里把这几项抄出来，没给的数字别编：\n{fields}{wrong}", {**form, "additionalProperties": False})
        given, missing = _only_what_was_said(question, given, tool.only_if_said())
        said, worked = TOOLBOX.use(tool.name, given, chair=chair)
        if worked or said.startswith(NOT_HERE):
            return Used(tool.name, said)
        wrong = f"\n刚才填得不对：{said}" + (f"问题里没有这几个数：{'、'.join(missing)}。" if missing else "")
    return None


def _only_what_was_said(question: str, given: dict[str, Any], named: Collection[str] = ()) -> tuple[dict[str, Any], list[str]]:
    """A form tempts a small model to fill every line. A number that is not in the question is not taken."""
    said = {int(number) for number in re.findall(r"\d+", question)} | ({100} if re.search(r"(?<!\d)00(?!\d)", question) else set())
    in_words = bool(re.search("[一二两三四五六七八九十]", question))

    def heard(value: Any) -> bool:
        if isinstance(value, list):
            return all(map(heard, value))
        if isinstance(value, str):
            return all(heard(int(number)) for number in re.findall(r"\d+", value))
        return not isinstance(value, int) or isinstance(value, bool) or abs(value) in said or in_words and 0 < value <= 20

    given = {name: value for name, value in given.items() if name not in named or str(value) in question}
    return {name: value for name, value in given.items() if heard(value)}, [name for name, value in given.items() if not heard(value)]


def ask(model: Talks, question: str, *, rules: Rules, chair: Chair = "keeper", notes: Sequence[str] = ()) -> Answer:
    """``notes``: paragraphs of the table's own that share words with the question. They come before the book."""
    prompt = _PROMPT.read_text(encoding="utf-8").replace("{{game}}", _GAMES[rules]).replace("{{chair}}", _CHAIRS[chair])
    prompt = prompt.replace("{{skill}}", skill_for(rules, chair).body)
    looked_up = [said for _, said in facts(question, chair)] if rules == "dnd5" else []
    if looked_up:
        prompt += "\n\n## 资料里查到的\n" + "\n".join(f"- {said}" for said in looked_up)
    if notes:
        prompt += "\n\n## 这张桌子自己的规定（和上面不一样时照这里）\n" + "\n".join(f"- {' '.join(note.split())[:300]}" for note in notes[:5])
    question = " ".join(question.split())[:LONGEST_QUESTION]
    messages: list[dict[str, Any]] = [{"role": "system", "content": prompt}, {"role": "user", "content": question}]
    at_hand = TOOLBOX.for_chair(rules, chair)
    tools, used = offered(at_hand), []
    unsure = bool(looked_up or re.search(r"\d|多少|几", question))  # Something to work out: an answer off the top of its head will not do.
    for turn in range(ROUNDS + 1):
        try:
            said = model.converse(messages, tools=tools if turn < ROUNDS else [], temperature=.1, max_output_tokens=400)
        except CannotUseTools:
            tools = []
            said = model.converse(messages, tools=[], temperature=.1, max_output_tokens=400)
        calls = [one for one in said.get("tool_calls") or [] if isinstance(one, Mapping) and isinstance(one.get("function"), Mapping)][:AT_ONCE]
        if not calls and at_hand and unsure and turn == 0 and (found := _look_up(model, messages[0], question, [one for one in at_hand if not (looked_up and one.name == "roll_dice")], chair)):
            used.append(found)
            told = f"{question}\n\n" + (
                f"去查过了：{found.said}\n上面的规则里写着的，就照规则回答；规则里也没有的，直说没有。" if found.said.startswith(NOT_HERE)
                else f"程序已经算好、查好了：{found.said}\n照这个结论回答，问了几件就答几件，数字和输赢都别改。")
            said = model.converse([messages[0], {"role": "user", "content": told}], tools=[], temperature=.1, max_output_tokens=400)
            break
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
