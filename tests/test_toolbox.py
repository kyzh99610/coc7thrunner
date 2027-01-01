"""The rules toolbox: what it works out, who may ask, and how other programs reach it."""
from __future__ import annotations

from io import BytesIO
import json
import re
import subprocess
import sys
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from coc_runner.config import Settings
from coc_runner.application.local_llm_service import LocalLLMService, LocalTurnDraftUnavailable, OllamaLocalLLMProvider
from coc_runner.dnd.bestiary import BESTIARY
from coc_runner.dnd.rules import CALLINGS, STATES
from coc_runner.dnd.spells import SPELLS, SPELLS_ALSO_CALLED
from coc_runner.main import create_app
from coc_runner.toolbox import asking
from coc_runner.toolbox.asking import ask
from coc_runner.toolbox.box import TOOLBOX
from coc_runner.toolbox.finding import find
from coc_runner.toolbox.mcp import MODERN, reply, serve_lines
from coc_runner.toolbox.skills import NAMES, skill


def use(tool: str, /, **given: Any) -> str:
    said, worked = TOOLBOX.use(tool, given)
    assert worked, said
    return said


@pytest.mark.parametrize(("given", "must"), [
    ({"skill": 45, "roll": 25}, ["普通成功", "过了"]), ({"skill": 55, "roll": 26}, ["困难成功"]), ({"skill": 40, "roll": 8}, ["极难成功"]),
    ({"skill": 15, "roll": 96}, ["大失败", "不能孤注一掷"]), ({"skill": 50, "roll": 99}, ["99 是失败"]), ({"skill": 60, "roll": 1, "need": "极难"}, ["大成功", "过了"]),
    ({"skill": 75, "roll": 38, "need": "困难"}, ["界线是 37", "没过"]), ({"skill": 70, "roll": 85, "luck": 58}, ["要花 15 点幸运", "剩 43"]),
    ({"skill": "70", "roll": "85", "luck": 3}, ["不够"]),
    # A harder task leaves less than 50 to roll under, and then 96 is already a fumble.
    ({"skill": 80, "roll": 97, "need": "困难"}, ["大失败"]),
])
def test_a_check_is_graded(given: dict[str, Any], must: list[str]) -> None:
    said = use("coc_check", **given)
    assert all(part in said for part in must), said


def test_dice_nobody_threw_are_thrown_and_bonus_dice_are_read() -> None:
    said = use("coc_check", skill=50, bonus=2, penalty=1)
    thrown = re.search(r"工具掷出 (\d+)，十位掷出 (\d+)、(\d+)", said)
    assert thrown and int(thrown[1]) // 10 * 10 in {int(thrown[2]), int(thrown[3]), 100}
    assert "结果是 13" in use("coc_read_dice", ones=3, tens=[50, 10, 20], kind="奖励")
    assert "结果是 100" in use("coc_read_dice", ones=0, tens=[0, 40], kind="惩罚")


@pytest.mark.parametrize(("kind", "rolls", "end"), [
    ("对抗", (75, 31, 65, 96), "甲赢。"), ("对抗", (75, 49, 80, 70), "乙赢。"), ("对抗", (50, 40, 50, 45), "平手。"), ("对抗", (50, 60, 50, 65), "谁也没成。"),
    ("反击", (75, 52, 55, 43), "打中了。"), ("闪避", (75, 52, 55, 43), "躲开了。"), ("反击", (65, 73, 55, 23), "反被打中。"), ("闪避", (40, 46, 70, 73), "没打中。"),
])
def test_who_wins(kind: str, rolls: tuple[int, int, int, int], end: str) -> None:
    given = dict(zip(("first_skill", "first_roll", "second_skill", "second_roll"), rolls))
    assert use("coc_contest", kind=kind, **given).endswith(end)


def test_a_body_a_wound_a_shock_and_growth() -> None:
    told = use("coc_body", strength=65, constitution=50, size=75, dexterity=65, power=35, age=48)
    assert all(part in told for part in ("+1d4", "生命 12", "魔法 7", "理智 35", "移动力 6"))
    assert "还不够" in TOOLBOX.use("coc_body", {"strength": 50})[0]
    assert "濒死" in use("coc_wound", damage=8, hp=6, max_hp=10) and "昏迷，暂时不会死" in use("coc_wound", damage=6, hp=4, max_hp=13)
    assert "濒死" in use("coc_wound", damage=3, hp=3, max_hp=12, already_major=True) and "当场死亡" in use("coc_wound", damage=14, hp=12, max_hp=12)
    assert "临时疯狂" in use("coc_sanity", sanity=64, lost=7, intelligence=55, roll=32) and "没有疯" in use("coc_sanity", sanity=64, lost=7, intelligence=55, roll=80)
    assert "不定性疯狂" in use("coc_sanity", sanity=44, lost=4, lost_today=6) and "永久疯狂" in use("coc_sanity", sanity=5, lost=5)
    assert "能涨" in use("coc_growth", skill_name="说服", skill=97, roll=96) and "不打勾" in use("coc_growth", skill_name="克苏鲁神话", skill=5, roll=90)


def test_dnd_rolls_and_facts() -> None:
    assert all(part in use("dnd_check", score=16, level=5, proficient=True, roll=9, dc=15) for part in ("+6", "= 15", "成功"))
    assert "属性检定和豁免里，20 不是必成" in use("dnd_check", bonus=0, roll=20, dc=25)
    assert "重击" in use("dnd_attack", bonus=4, ac=30, roll=20) and "必定不中" in use("dnd_attack", bonus=20, ac=5, roll=1)
    assert "劣势" in use("dnd_attack", bonus=4, ac=12, target=["倒地"], ranged=True) and "优势" in use("dnd_attack", bonus=4, ac=12, target=["倒地"])
    assert use("dnd_attack", bonus=4, ac=12, attacker=["中毒"], target=["倒地"]).startswith("这次攻击正常")
    assert use("dnd_attack", attacker=["中毒"]).startswith("这次攻击有劣势") and use("dnd_attack", attacker=["中毒"], target=["束缚"]).startswith("这次攻击正常")
    assert "bonus（命中加值）" in TOOLBOX.use("dnd_attack", {"roll": 7, "ac": 12})[0]
    assert "伤害 10d6火焰" in use("dnd_spell", name="火球", slot=5) and "共 5 发" in use("dnd_spell", name="飞弹术", slot=3)
    assert "伤害 2d10火焰" in use("dnd_spell", name="火焰箭", level=5) and "3 环 2 个" in use("dnd_hero", calling="法师", level=5)
    assert "法术豁免 DC 14" in use("dnd_hero", calling="牧师", level=5, casting_score=16)
    assert "一共 650 经验" in use("dnd_fight", foes=["哥布林 x4", "食人魔"], levels=[2, 2, 2, 2])
    # Two words that share one character are not the same word.
    assert "3 级攻击和豁免也有劣势" in use("dnd_state", name="力竭") and "三次失败死亡" in use("dnd_state", name="死亡豁免")
    assert TOOLBOX.use("dnd_state", {"name": "力气"})[1] is False
    # What is not on the shelf is said to be missing, and nothing is made up.
    said, worked = TOOLBOX.use("dnd_monster", {"name": "霜火巨龙王"})
    assert not worked and "别编数字" in said


def test_every_entry_can_be_read_out() -> None:
    for tool, key, names in (("dnd_spell", "name", SPELLS), ("dnd_state", "name", STATES), ("dnd_monster", "name", BESTIARY), ("dnd_hero", "calling", CALLINGS)):
        for name in names:
            assert name in use(tool, **{key: name})


def test_a_wrong_call_says_what_to_change() -> None:
    said, worked = TOOLBOX.use("coc_wound", {"damage": "很多", "hp": 300})
    assert not worked and all(part in said for part in ("damage 看不懂", "hp 最多是 200", "少了 max_hp"))
    assert "只能是" in TOOLBOX.use("coc_check", {"skill": 50, "need": "简单"})[0] and TOOLBOX.use("coc_check", "50")[1] is False
    assert "coc_check" in TOOLBOX.use("掷骰", {})[0]


def test_players_get_no_keeper_tools() -> None:
    for rules in ("coc7", "dnd5"):
        mine, all_of_them = ({tool.name for tool in TOOLBOX.for_chair(rules, chair)} for chair in ("player", "keeper"))
        assert mine <= all_of_them and not {"dnd_monster", "dnd_fight"} & mine
    said, worked = TOOLBOX.use("dnd_monster", {"name": "哥布林"}, chair="player")
    assert not worked and "15" not in said and "dnd_monster" not in said.partition("有：")[2]


def test_the_pages_are_proper_skills_and_name_real_tools() -> None:
    for (rules, chair), name in NAMES.items():
        page = skill(name)
        assert page.name == name and 20 < len(page.what) < 1024 and re.fullmatch(r"[a-z0-9-]{1,64}", name)
        named = set(re.findall(r"\b(?:coc|dnd)_[a-z_]+|\broll_dice\b", page.body))
        assert named and named <= {tool.name for tool in TOOLBOX.for_chair(rules, chair)}
    assert "怪物" not in [where for where, _ in find("哥布林的护甲", rules="dnd5", chair="player")]
    assert "怪物" in [where for where, _ in find("哥布林的护甲", rules="dnd5")]


def test_looking_up_without_a_model() -> None:
    assert find("火球能烧几个人", rules="dnd5")[0][1].startswith("火球术") and "闪电束" in find("闪电束", rules="dnd5")[0][1]
    assert "孤注一掷" in find("孤注一掷", rules="coc7")[0][1] and find("xyzzy", rules="coc7") == []


class Scripted:
    """A model that says what it was told to say, one turn after the other, and fills in forms from ``forms``."""

    def __init__(self, *turns: dict[str, Any], tools: bool = True, forms: tuple[dict[str, Any], ...] = ()) -> None:
        self.turns, self.tools, self.forms, self.heard, self.asked = list(turns), tools, list(forms), [], []

    def converse(self, messages, *, tools, temperature, max_output_tokens, form=None):
        if form is not None:
            self.asked.append((messages[-1]["content"], form))
            return {"content": json.dumps(self.forms.pop(0) if self.forms else {"tool": "都用不上"}, ensure_ascii=False)}
        if tools and not self.tools:
            raise asking.CannotUseTools
        self.heard.append((json.loads(json.dumps(messages)), [one["function"]["name"] for one in tools]))
        return self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]


def call(name: str, arguments: Any, number: str = "a") -> dict[str, Any]:
    return {"content": "", "tool_calls": [{"id": number, "type": "function", "function": {"name": name, "arguments": arguments}}]}


def test_a_question_goes_through_the_tools() -> None:
    model = Scripted(call("coc_check", '{"skill": 60, "roll": 35}'), {"content": "**普通成功**，过了。"})
    answer = ask(model, "侦查 60 掷了 35", rules="coc7", notes=["我们桌上 01 到 05 都是大成功"])
    assert answer.text == "普通成功，过了。" and "35 是普通成功" in answer.used[0].said
    first, last = model.heard[0][0], model.heard[-1][0]
    assert "01 到 05" in first[0]["content"] and "{{" not in first[0]["content"] and last[-1]["role"] == "tool" and last[-1]["tool_call_id"] == "a"


def test_an_answer_off_the_top_of_its_head_is_worked_out_after_all() -> None:
    # Small models say they used a tool when they did not. Then it is put to them as a form: which one, and its numbers.
    model = Scripted({"content": "工具算过了，8d6，体质豁免。"}, {"content": "10d6，敏捷豁免。"}, forms=({"tool": "dnd_spell"}, {"name": "火球术", "slot": 5}))
    answer = ask(model, "用 5 环放火球术伤害多少？", rules="dnd5")
    assert answer.text == "10d6，敏捷豁免。" and [one.tool for one in answer.used] == ["dnd_spell"]
    assert "火球术：3 环" in model.heard[0][0][0]["content"]  # The facts are on its desk before it is asked.
    assert "10d6" in model.heard[1][0][-1]["content"] and "体质" not in model.heard[1][0][-1]["content"]
    assert set(model.asked[0][1]["properties"]["tool"]["enum"]) == {tool.name for tool in TOOLBOX.for_chair("dnd5")} - {"roll_dice"} | {"都用不上"}

    stubborn = Scripted({"content": "就是 8d6。"})
    assert ask(stubborn, "用 5 环放火球术伤害多少？", rules="dnd5").text == "就是 8d6。" and len(stubborn.heard) == len(stubborn.asked) == 1
    chatty = Scripted({"content": "先讲清楚换了什么办法。"})
    assert ask(chatty, "孤注一掷怎么用？", rules="coc7").text and not chatty.asked


def test_a_number_nobody_said_is_not_taken() -> None:
    forms = ({"tool": "coc_check"}, {"skill": 75, "roll": 40, "need": "普通", "bonus": 2})
    answer = ask(Scripted({"content": "八十。"}, {"content": "37 和 15。"}, forms=forms), "75 的困难和极难界线在哪？", rules="coc7")
    assert "困难看 37，极难看 15" in answer.used[0].said and "工具掷出" in answer.used[0].said
    nothing = Scripted({"content": "永久疯狂。"}, forms=({"tool": "coc_sanity"}, {"sanity": 5, "lost": 5}, {"sanity": 5, "lost": 5}))
    assert ask(nothing, "理智到 0 了怎么办？", rules="coc7").text == "永久疯狂。" and "问题里没有这几个数：sanity、lost" in nothing.asked[2][0]
    eager = Scripted({"content": "没中。"}, {"content": "中了。"}, forms=({"tool": "dnd_attack"}, {"bonus": 9, "ac": 12, "roll": 7, "mode": "劣势"}))
    assert ask(eager, "命中 +9 打护甲 12，掷了 7，中了没？", rules="dnd5").used[0].said.endswith("命中。") and "劣势" not in eager.heard[1][0][-1]["content"]
    in_words = Scripted({"content": "？"}, {"content": "13。"}, forms=({"tool": "coc_read_dice"}, {"ones": 3, "tens": [50, 10], "kind": "奖励"}))
    assert ask(in_words, "个位三，十位 50 和 10，奖励骰", rules="coc7").used


def test_what_is_not_on_the_shelf_is_said_to_be_missing() -> None:
    model = Scripted({"content": "460 点。"}, {"content": "资料里没有霜火巨龙王。"}, forms=({"tool": "dnd_monster"}, {"name": "霜火巨龙王"}))
    assert ask(model, "霜火巨龙王生命 460 对吗？", rules="dnd5").text == "资料里没有霜火巨龙王。" and "别编数字" in model.heard[1][0][-1]["content"]
    assert "治愈真言：" in use("dnd_spell", name="治疗真言", slot=3) and "4 发" in use("dnd_spell", name="魔法飞弹", slot=2)
    assert all(name in SPELLS and other not in SPELLS for other, name in SPELLS_ALSO_CALLED.items())
    assert find("魔法飞弹打几发", rules="dnd5")[0][1].startswith("飞弹术：") and "伤害一半" in find("专注时受伤", rules="dnd5")[0][1]
    picky = Scripted({"content": "？"}, {"content": "3d8。"}, forms=({"tool": "dnd_spell"}, {"name": "疗伤术", "slot": 3, "edition": "2024"}))
    assert "3 环放恢复 3d8" in ask(picky, "疗伤术3 环放恢复多少？", rules="dnd5").used[0].said


def test_a_form_filled_in_wrongly_comes_back_once() -> None:
    forms = ({"tool": "coc_check"}, {"skill": 400}, {"skill": 45, "roll": 25})
    model = Scripted({"content": "失败。"}, {"content": "普通成功。"}, forms=forms, tools=False)
    answer = ask(model, "潜行 45 掷了 25", rules="coc7", chair="player")
    assert "25 是普通成功" in answer.used[0].said and "刚才填得不对" in model.asked[2][0] and answer.text == "普通成功。"
    assert ask(Scripted({"content": "失败。"}, forms=({"tool": "coc_check"}, {}, {})), "潜行 45 掷了 25", rules="coc7").text == "失败。"


def test_a_model_that_never_stops_asking_is_stopped() -> None:
    model = Scripted(call("coc_check", {"skill": 60, "roll": 35}))
    answer = ask(model, "侦查 60 掷了 35", rules="coc7")
    assert len(model.heard) == asking.ROUNDS + 1 and model.heard[-1][1] == [] and "35 是普通成功" in answer.text


def test_a_model_without_tools_still_reads_the_page() -> None:
    model = Scripted({"content": "<think>嗯</think>一半以内。"}, tools=False)
    assert ask(model, "困难是什么", rules="coc7", chair="player").text == "一半以内。" and "五分之一" in model.heard[0][0][0]["content"]


def test_what_the_model_server_is_sent(monkeypatch) -> None:
    sent: list[dict[str, Any]] = []

    def post(url, *, json, **_):
        sent.append(json)
        if json.get("tools") and len(sent) == 1:
            return httpx.Response(400, json={"error": {"message": "this model does not support tools"}}, request=httpx.Request("POST", url))
        return httpx.Response(200, json={"choices": [{"message": {"content": "好。"}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    llm = LocalLLMService(OllamaLocalLLMProvider(base_url="http://127.0.0.1:11434", model="small"), enabled=True)
    assert llm.answer_rules("困难是什么", rules="coc7").text == "好。"
    assert "tools" in sent[0] and "tools" not in sent[1] and "response_format" not in sent[0] and sent[0]["reasoning_effort"] == "none"
    with pytest.raises(LocalTurnDraftUnavailable, match="这台电脑"):
        LocalLLMService(OllamaLocalLLMProvider(base_url="http://example.com", model="m"), enabled=True).answer_rules("困难", rules="coc7")
    with pytest.raises(LocalTurnDraftUnavailable, match="先在"):
        LocalLLMService().answer_rules("困难", rules="coc7")


# --- other programs ------------------------------------------------------------------------------------------------------

def request(method: str, params: dict[str, Any] | None = None, *, modern: bool = False) -> dict[str, Any]:
    given = {**(params or {}), **({"_meta": {"io.modelcontextprotocol/protocolVersion": MODERN}} if modern else {})}
    return {"jsonrpc": "2.0", "id": 7, "method": method, "params": given}


def test_the_older_handshake_and_the_newer_way_get_the_same_tools() -> None:
    hello = reply(request("initialize", {"protocolVersion": "2025-06-18"})).body["result"]
    assert hello["protocolVersion"] == "2025-06-18" and reply({"jsonrpc": "2.0", "method": "notifications/initialized"}).status == 202
    assert reply(request("initialize", {"protocolVersion": "1999-01-01"})).body["result"]["protocolVersion"] == "2025-11-25"
    old, new = (reply(request("tools/list", modern=modern)).body["result"] for modern in (False, True))
    assert old["tools"] == new["tools"] and new["resultType"] == "complete" and "resultType" not in old and new["ttlMs"] > 0
    assert MODERN in reply(request("server/discover", modern=True)).body["result"]["supportedVersions"]
    done = reply(request("tools/call", {"name": "coc_check", "arguments": {"skill": 45, "roll": 25}}, modern=True)).body["result"]
    assert done["isError"] is False and "普通成功" in done["content"][0]["text"]
    assert reply(request("tools/call", {"name": "coc_check", "arguments": {}})).body["result"]["isError"] is True


def test_what_the_protocol_refuses() -> None:
    assert reply([request("ping")]).status == 400 and reply(request("tools/call", {"name": "rm"})).body["error"]["code"] == -32602
    unknown = reply(request("resources/list", modern=True))
    assert unknown.status == 404 and unknown.body["error"]["code"] == -32601
    later = request("tools/list", modern=True)
    later["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "2099-01-01"
    assert reply(later).body["error"]["code"] == -32022 and MODERN in reply(later).body["error"]["data"]["supported"]
    headers = {"mcp-protocol-version": MODERN, "mcp-method": "tools/call", "mcp-name": "=?base64?Y29jX2NoZWNr?="}
    asked = request("tools/call", {"name": "coc_check", "arguments": {"skill": 50, "roll": 20}}, modern=True)
    assert reply(asked, headers=headers).status == 200
    assert reply(asked, headers={**headers, "mcp-name": "roll_dice"}).body["error"]["code"] == -32020


def test_a_seat_has_its_own_page_and_tools() -> None:
    names = [one["name"] for one in reply(request("tools/list"), seat="dnd5-player").body["result"]["tools"]]
    assert "dnd_spell" in names and not {"dnd_monster", "coc_check"} & set(names)
    assert reply(request("tools/call", {"name": "dnd_monster", "arguments": {"name": "狼"}}), seat="dnd5-player").body["error"]["code"] == -32602
    page = reply(request("tools/call", {"name": "rules_page", "arguments": {"name": "dnd5-dungeon-master"}}), seat="dnd5-player").body["result"]
    assert page["content"][0]["text"] == skill("dnd5-player").body
    assert [one["name"] for one in reply(request("prompts/list"), seat="dnd5-player").body["result"]["prompts"]] == ["dnd5-player"]


def test_over_standard_input_and_output() -> None:
    heard = BytesIO(b"\n".join([json.dumps(request("ping")).encode(), b"", b"nonsense", json.dumps({"jsonrpc": "2.0", "method": "x"}).encode()]) + b"\n")
    says = BytesIO()
    serve_lines(heard, says)
    lines = [json.loads(line) for line in says.getvalue().splitlines()]
    assert lines[0]["result"] == {} and lines[1]["error"]["code"] == -32700 and len(lines) == 2


# --- in the program ------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(db_url=f"sqlite:///{tmp_path / 'rules.db'}"))
    with TestClient(app, base_url="http://127.0.0.1") as browser:
        yield browser


def test_other_programs_reach_it_over_http(client) -> None:
    told = client.post("/mcp/coc7-keeper", json=request("tools/call", {"name": "coc_check", "arguments": {"skill": 45, "roll": 25}}))
    assert told.status_code == 200 and "普通成功" in told.json()["result"]["content"][0]["text"]
    assert client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert client.get("/mcp").status_code == 405 and client.post("/mcp/nobody", json=request("ping")).status_code == 404
    assert client.post("/mcp", content=b"{").status_code == 400 and client.post("/mcp", content=b" " * 300_000).status_code == 413
    assert client.post("/mcp", content=b"[" * 150_000).status_code == 400


@pytest.mark.parametrize(("host", "origin", "status"), [
    ("127.0.0.1:8000", None, 200), ("localhost:8000", "http://localhost:3000", 200), ("127.0.0.1:8000", "https://example.com", 403),
    ("127.0.0.1:8000", "null", 403), ("example.com", None, 403)])
def test_only_programs_on_this_computer_may_call(client, host: str, origin: str | None, status: int) -> None:
    headers = {"Host": host, **({"Origin": origin} if origin else {})}
    assert client.post("/mcp", json=request("tools/list"), headers=headers).status_code == status


def test_the_rules_page_answers_with_and_without_a_model(client, monkeypatch) -> None:
    page = client.get("/app/rules")
    assert page.status_code == 200 and "问本地 AI</button>" not in page.text and "/app/local-ai" in page.text
    assert "10d6" not in page.text and "火球术：3 环" in client.get("/app/rules", params={"q": "火球", "game": "dnd5"}).text
    assert "没有找到" in client.get("/app/rules", params={"q": "xyzzy"}).text
    local = {"Origin": "http://127.0.0.1"}
    assert client.post("/app/rules/ask", data={"q": "困难是什么", "game": "coc7"}, headers=local).status_code == 503
    model = Scripted(call("coc_check", {"skill": 60, "roll": 35}), {"content": "普通成功。<b>"})
    model.model, model.base_url, model.provider_kind = "small", "http://127.0.0.1:1", "ollama"
    client.app.state.local_llm_service = LocalLLMService(model, enabled=True)
    monkeypatch.setattr(client.app.state.local_ai_configuration, "synchronize", lambda publish: None)
    client.post("/app/knowledge/notes", data={"note_title": "房规", "note_kind": "house_rule", "note_text": "侦查失败也给一点提示。"}, headers=local)
    answer = client.post("/app/rules/ask", data={"q": "侦查 60 掷了 35", "game": "coc7"}, headers=local)
    assert answer.status_code == 200 and "普通成功。&lt;b&gt;" in answer.text and "35 是普通成功" in answer.text
    assert "侦查失败也给一点提示" in model.heard[0][0][0]["content"]


def test_the_settings_page_shows_the_addresses(client) -> None:
    page = client.get("/app/local-ai").text
    assert all(f"http://127.0.0.1/mcp/{name}" in page for name in NAMES.values())


def test_the_program_lends_its_tools_to_whoever_starts_it() -> None:
    asked = json.dumps(request("tools/call", {"name": "dnd_state", "arguments": {"name": "倒地"}})) + "\n"
    ran = subprocess.run([sys.executable, "-m", "coc_runner.launcher", "--tools", "dnd5-player"], input=asked.encode(), capture_output=True, timeout=60, check=True)
    assert "近战打自己有优势" in json.loads(ran.stdout)["result"]["content"][0]["text"] and not ran.stderr
