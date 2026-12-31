"""Every message the rules service can raise has words behind it, in both table languages."""
from __future__ import annotations

import ast
import re
from pathlib import Path
from string import Formatter

import pytest

from coc_runner.application import scenario_resolution
from coc_runner.application.scenario_resolution import blocked_message, blocker_label
from coc_runner.application.session_messages import EN_MESSAGES, ZH_MESSAGES
from coc_runner.domain import inventory_adjustment

SERVICE = Path(scenario_resolution.__file__).with_name("session_service.py")


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def _message_calls() -> list[ast.Call]:
    return [
        node for node in ast.walk(ast.parse(SERVICE.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_message"
    ]


def test_both_languages_carry_the_same_messages() -> None:
    assert ZH_MESSAGES.keys() == EN_MESSAGES.keys()
    assert all(text.strip() for text in (*ZH_MESSAGES.values(), *EN_MESSAGES.values()))


def test_every_message_named_in_the_service_exists_and_gets_its_values() -> None:
    checked = 0
    for call in _message_calls():
        if not (call.args and isinstance(call.args[0], ast.Constant)):
            continue
        key = call.args[0].value
        assert key in ZH_MESSAGES, key
        if any(keyword.arg is None for keyword in call.keywords):
            continue
        given = {keyword.arg for keyword in call.keywords}
        assert _fields(ZH_MESSAGES[key]) <= given, key
        assert _fields(EN_MESSAGES[key]) <= given, key
        checked += 1
    assert checked > 300


def test_every_inventory_refusal_has_words() -> None:
    codes = set(re.findall(r'ValidationError\(\s*"([a-z_]+)"', Path(inventory_adjustment.__file__).read_text(encoding="utf-8")))
    assert codes and all(f"keeper_inventory_{code}" in ZH_MESSAGES for code in codes)


def test_chinese_messages_do_not_show_codes_or_placeholders_for_ids() -> None:
    for key, text in ZH_MESSAGES.items():
        assert not re.search(r"\b[a-z]+_[a-z_]+\b", re.sub(r"\{\w+\}", "", text)), key
        assert not _fields(text) & {"session_id", "draft_id", "prompt_id", "checkpoint_id", "source_id", "actor_id"}, key


def test_every_reason_to_wait_reads_as_a_sentence() -> None:
    raised = set()
    for path in SERVICE.parent.glob("*.py"):
        if "blocker" in (text := path.read_text(encoding="utf-8")):
            raised |= set(re.findall(r'blockers?\.(?:append|add)\(\s*f?"([a-z_]+)', text))
    assert "active_combat" in raised
    for code in raised:
        assert re.search(r"[\u4e00-\u9fff]", blocker_label(code)), code
    assert blocker_label("investigator_death_confirmed:investigator-1", {"investigator-1": "林舟"}) == "林舟：已经死亡，只能退场"
    assert blocked_message(["active_combat", "pending_draft"]) == "先处理完再继续：战斗还没结束；还有草稿没审。"


def test_an_unknown_reason_is_a_programming_error() -> None:
    with pytest.raises(KeyError):
        blocker_label("not_a_blocker")
