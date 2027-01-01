"""Help for a Keeper whose table is stuck: what is left to find, an Idea roll, and drafts that only the Keeper reads."""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.check_suggestions import lays_hands_on, suggested_checks
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.loose_ends import leads, quiet_declarations, seems_stuck
from coc_runner.domain.models import (
    ActionEffects, ClueStateEffect, KeeperNarrationRequest, ManualActionRequest, ReviewDraftRequest, ScenarioNPC,
)
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _submit

REPLY = {"manner": "把杯子往里推了推", "line": "今晚没有船。你问别人吧。", "holding_back": "他不想说钥匙在谁手上。"}
IDEAS = {"ideas": [{"happens": "潮水退下去，露出一串新鞋印。", "leads_to": "半串潮湿脚印", "roll": ""},
                   {"happens": "旅店的电话响了三声又断了。", "leads_to": "", "roll": "聆听：听清那头的声音"}]}


class Model:
    provider_kind, provider_name, model, base_url = "ollama", "ollama_local", "fixture", "http://127.0.0.1:11546/v1"

    def __init__(self, answer: Any) -> None:
        self.answer, self.prompts = answer, []

    def generate_text(self, *, system_prompt: str, user_prompt: str, **_: Any) -> str:
        self.prompts.append(user_prompt)
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer, ensure_ascii=False)

    def context(self) -> dict[str, Any]:
        text = self.prompts[-1].split("上下文 JSON：", 1)[1]
        return json.JSONDecoder().raw_decode(text.lstrip())[0]


class Table:
    def __init__(self, client: TestClient, *names: str) -> None:
        self.client = client
        self.sid, self.keeper, self.actors = _create_session(client, *(names or ("林舟", "周岚")))
        _start(client, self.sid, self.keeper)

    @property
    def session(self):
        return self.client.app.state.session_service.repository.get(self.sid)

    def say(self, text: str, who: int = 0) -> str:
        _submit(self.client, self.sid, self.actors[who], text)
        return inspect_player_turn(self.session).source_actions[-1].action_id

    def answer(self, *sources: str, text: str = "没有新的发现。", **more: Any) -> None:
        self.client.app.state.session_service.record_keeper_narration(self.sid, KeeperNarrationRequest(
            operator_id=self.keeper, expected_state_version=self.session.state_version, narration_text=text,
            visibility_scope="public", source_player_action_ids=list(sources), narration_confirmed=True, **more))

    def meet(self) -> ScenarioNPC:
        """Someone walks up and says hello."""
        npc = self.session.scenario.npcs[0]
        self.answer(text=f"{npc.name}走过来打了个招呼。", npc_outcome={
            "npc_id": npc.npc_id, "introduction_only": True, "present_in_current_scene": True, "update_confirmed": True})
        return npc

    def give(self, clue_id: str, status: str = "shared_with_party", *to: str) -> None:
        self.client.app.state.session_service.submit_manual_action(self.sid, ManualActionRequest(
            operator_id=self.keeper, expected_state_version=self.session.state_version, action_text="交给他们。",
            effects=ActionEffects(clue_state_effects=[ClueStateEffect(
                clue_id=clue_id, status=status, private_to_actor_ids=list(to))])))

    def model(self, answer: Any) -> Model:
        model = Model(answer)
        self.client.app.state.local_llm_service = LocalLLMService(model, enabled=True)
        return model

    def page(self, who: int | None = None) -> str:
        path = "keeper" if who is None else f"investigator/{self.actors[who]}"
        return self.client.get(f"/app/sessions/{self.sid}/{path}").text

    def draft(self, source: str, npc_id: str):
        return self.client.app.state.keeper_turn_draft_service.prepare(self.sid, KeeperTurnDraftRequest(
            operator_id=self.keeper, source_player_action_id=source, expected_state_version=self.session.state_version,
            authorize_local_generation=True, npc_id=npc_id), self.client.app.state.local_llm_service).draft_action

    def ideas(self, operator: str | None = None):
        return self.client.post(f"/app/sessions/{self.sid}/keeper/table-ideas", data={"operator_id": operator or self.keeper},
                                follow_redirects=False)


def test_leads_put_core_clues_within_reach_first_and_drop_what_everyone_knows(client: TestClient) -> None:
    table = Table(client)
    found = leads(table.session)
    assert found and found[0].clue.core_clue_flag and found[0].here
    order = [(not lead.clue.core_clue_flag, not lead.here, not lead.places) for lead in found]
    assert order == sorted(order)
    first = found[0].clue.clue_id
    table.give(first)
    assert first not in [lead.clue.clue_id for lead in leads(table.session)]


def test_a_clue_only_one_person_holds_is_listed_as_not_told_yet(client: TestClient) -> None:
    table = Table(client)
    clue = leads(table.session)[0].clue
    table.give(clue.clue_id, "private_to_actor", table.actors[1])
    lead = next(lead for lead in leads(table.session) if lead.clue.clue_id == clue.clue_id)
    assert lead.known_to == (table.actors[1],) and leads(table.session)[-1] == lead
    assert "有人知道，还没说" in table.page()
    assert "已经知道了，还没告诉别人" not in table.page(0)


def test_the_table_counts_as_stuck_only_after_a_run_of_fruitless_tries(client: TestClient) -> None:
    table = Table(client)
    for number in range(5):
        assert not seems_stuck(table.session)
        assert "推一把</a>" not in table.page()
        table.answer(table.say(f"我再找找第 {number} 处。", number % 2))
    assert quiet_declarations(table.session) == 5 and seems_stuck(table.session)
    page = table.page()
    assert "大家试了 5 次，还没有新发现" in page and 'id="keeper-loose-ends"' in page
    for who in (0, 1):
        assert "推一把" not in table.page(who) and "没查出来也能这样给" not in table.page(who)
    table.give(leads(table.session)[0].clue.clue_id)
    assert quiet_declarations(table.session) == 0 and not seems_stuck(table.session)


def test_the_idea_roll_goes_to_the_person_chosen(client: TestClient) -> None:
    table = Table(client)
    response = client.post(f"/app/sessions/{table.sid}/keeper/check-calls", data={
        "operator_id": table.keeper, "expected_state_version": str(table.session.state_version),
        "check_selection": "attribute:intelligence", "dice_modifier": "normal", "call_actor": table.actors[1],
        "difficulty": "hard", "reason": "总觉得漏掉了什么。"}, follow_redirects=False)
    assert response.status_code == 303, response.text[:400]
    assert "总觉得漏掉了什么。" in table.page(1) and "总觉得漏掉了什么。" not in table.page(0)
    page = table.page()
    assert 'name="dice_modifier" value="normal"' in page


@pytest.mark.parametrize(("text", "first"), [
    ("我悄悄跟踪他，听他打电话说什么", "skill:潜行"),
    ("我翻阅旧报纸，查这栋楼的历史", "skill:图书馆使用"),
    ("我不说话，看他的反应，他是不是在撒谎", "skill:心理学"),
])
def test_suggested_checks_follow_the_words(text: str, first: str) -> None:
    own = ["skill:潜行", "skill:聆听", "skill:图书馆使用", "skill:历史", "skill:心理学", "skill:侦查"]
    assert suggested_checks(text, own)[0] == first
    assert suggested_checks(text, ["skill:游泳"]) == []
    assert suggested_checks("我去旅店。", own) == []


def test_laying_hands_on_somebody_is_told_from_talking_about_it() -> None:
    own = ["skill:格斗（斗殴）", "skill:射击（手枪）", "skill:侦查", "attribute:strength", "attribute:dexterity"]
    for text in ("我一拳打在老板脸上，逼他说实话。", "我抄起椅子砸他脑袋。", "我不信张嫂，把她绑在椅子上审。", "我从后面掐住他的脖子。", "我把江宁推进地窖。", "我扑倒那个人。"):
        assert lays_hands_on(text) and suggested_checks(text, own)[0] == "skill:格斗（斗殴）", text
    for text in ("我给他打电话。", "我打断他的话。", "我对他说：“再不说就揍你。”", "他要是敢动手，我就揍他。", "我把绳子绑在腰上，慢慢下去。", "我砸开地窖的门。", "我打量他的脸。", "我怕被人打晕，贴着墙走。", "我打开抽屉。"):
        assert not lays_hands_on(text), text
    assert suggested_checks("我直接砸开封死的地窖门。", own)[0] == "attribute:strength" and suggested_checks("我朝他开枪。", own)[0] == "skill:射击（手枪）"


def test_a_person_answers_from_his_own_notes_and_the_keeper_reads_it_first(client: TestClient) -> None:
    table = Table(client)
    npc, source = table.meet(), table.say("我问他今晚有没有船。")
    model = table.model(REPLY)
    assert f'value="{npc.npc_id}">{npc.name}回话' in table.page()
    before = table.session
    draft = table.draft(source, npc.npc_id)
    assert draft.draft_text == f"{npc.name}把杯子往里推了推。“今晚没有船。你问别人吧。”"
    assert table.session.authoritative_actions == before.authoritative_actions
    context = json.dumps(model.context(), ensure_ascii=False)
    for other in table.session.scenario.npcs:
        for note in other.keeper_notes:
            assert (note[:40] in context) == (other.npc_id == npc.npc_id)
    for clue in table.session.scenario.clues:
        assert clue.text not in context
    assert "没说出口的：他不想说钥匙在谁手上。" in table.page()
    for who in (0, 1):
        assert "今晚没有船" not in table.page(who) and "他不想说钥匙" not in table.page(who)
    client.app.state.session_service.review_draft_action(table.sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=table.keeper, decision="edit", final_text=f"{npc.name}摇头：“今晚停航。”",
        expected_state_version=table.session.state_version))
    assert "今晚停航" in table.page(0) and "他不想说钥匙" not in table.page(0)
    table.draft(table.say("我再问一次。"), npc.npc_id)
    assert model.context()["said_before"] == [f"{npc.name}摇头：“今晚停航。”"]


def test_a_reply_that_gives_away_a_clue_is_flagged(client: TestClient) -> None:
    table = Table(client)
    npc, source = table.meet(), table.say("我问他今晚有没有船。")
    clue = leads(table.session)[0].clue
    table.model(REPLY | {"line": clue.text[:60]})
    draft = table.draft(source, npc.npc_id)
    assert f"还没找到的线索“{clue.title}”" in draft.rationale_summary
    assert "小心，这句话说漏了" in table.page() and "小心，这句话说漏了" not in table.page(0)


def test_someone_elsewhere_cannot_answer_and_bad_output_changes_nothing(client: TestClient) -> None:
    table = Table(client)
    npc, source = table.meet(), table.say("我问他今晚有没有船。")
    absent = next(other.npc_id for other in table.session.scenario.npcs if other.npc_id != npc.npc_id)
    model, version = table.model(REPLY), table.session.state_version
    with pytest.raises(ConflictError):
        table.draft(source, absent)
    assert model.prompts == []
    table.model("我不会写 JSON。")
    with pytest.raises(ValueError):
        table.draft(source, npc.npc_id)
    assert table.session.state_version == version


def test_ideas_are_for_the_keeper_only_and_go_when_the_table_moves_on(client: TestClient) -> None:
    table = Table(client)
    assert 'id="keeper-table-ideas"' not in table.page()  # No model, no button.
    model, version = table.model(IDEAS), table.session.state_version
    assert table.ideas(operator=table.actors[0]).status_code == 403 and model.prompts == []
    assert table.ideas().status_code == 303
    assert "潮水退下去，露出一串新鞋印。" in table.page() and table.session.state_version == version
    for who in (0, 1):
        assert "潮水退下去，露出一串新鞋印" not in table.page(who)
    context = model.context()
    assert context["not_found_yet"][0]["core"] and context["not_found_yet"][0]["here"]
    assert "林舟" not in model.prompts[-1] and "周岚" not in model.prompts[-1]  # Unnamed people cannot be played.
    table.say("我去看看柜台。")
    assert "潮水退下去，露出一串新鞋印。" in table.page()
    table.give(leads(table.session)[0].clue.clue_id)
    assert "潮水退下去，露出一串新鞋印。" not in table.page()


def test_ideas_need_a_model_on_this_computer(client: TestClient) -> None:
    table = Table(client)
    model = table.model(IDEAS)
    model.base_url = "https://external.invalid/v1"
    assert table.ideas().status_code == 503 and model.prompts == []
    table.model("没有主意。")
    refused = table.ideas()
    assert refused.status_code == 503 and "这次没想出能用的主意" in refused.text
