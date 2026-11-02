from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ReviewDraftRequest
from coc_runner.domain.npc_conversation import (
    NpcConversationRecord, project_common_npc_conversations,
)
from coc_runner.main import create_app
from tests.test_keeper_local_turn_draft import Provider
from tests.test_keeper_supervised_npc_conversation_actions import _question
from tests.test_keeper_supervised_npc_conversation_sharing import _decide, _share
from tests.test_keeper_supervised_npc_conversations import (
    KEEPER_ID, SOURCE_ID, SECRET, STATEMENT, _follow, _move, _record, _setup, _snapshot,
)
from tests.test_keeper_supervised_npc_registration import _register
from tests.test_keeper_supervised_npc_dialogue import _reply
from tests.test_keeper_supervised_campaign_world_memory import _follow_up, _resolve
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario


def _generate(client: TestClient, provider: Provider, session_id: str = SOURCE_ID):
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[-1]
    client.app.state.local_llm_service = LocalLLMService(provider, enabled=True)
    return client.app.state.keeper_turn_draft_service.prepare(
        session_id, KeeperTurnDraftRequest(
            operator_id=KEEPER_ID, source_player_action_id=source.action_id,
            expected_state_version=_snapshot(client, session_id)["state_version"],
            authorize_local_generation=True,
        ), client.app.state.local_llm_service,
    )


def _context(provider: Provider) -> dict:
    prompt = provider.calls[-1]["user_prompt"]
    return json.JSONDecoder().raw_decode(prompt.split("上下文 JSON：", 1)[1].lstrip())[0]


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_selected_question_uses_known_claim_and_keeper_followup_without_world_effects(
    client: TestClient, players: int,
) -> None:
    npc = _setup(client, players)
    assert _record(client, npc).status_code == 200
    record = _snapshot(client)["npc_conversations"][-1]
    assert _follow(client, record["record_id"], status="disputed", note="邮戳比证言晚一小时，仍需追问。").status_code == 200
    assert _record(client, npc, text=SECRET, publish_to_witnesses="false").status_code == 200
    actor = "investigator-1" if players == 1 else "investigator-2"
    assert _question(client, record["record_id"], actor_id=actor).status_code == 200
    before = _snapshot(client)
    provider = Provider()
    draft = _generate(client, provider).draft_action
    memory = _context(provider)["known_npc_conversations"]
    assert len(memory) == 1 and memory[0]["text"] == STATEMENT
    assert memory[0]["status"] == "disputed"
    assert memory[0]["follow_up_notes"] == ["邮戳比证言晚一小时，仍需追问。"]
    assert memory[0]["kind_label"] == "证言"
    assert SECRET not in provider.calls[-1]["user_prompt"]
    assert "不等同事实" in provider.calls[-1]["user_prompt"]
    after = _snapshot(client)
    for key in ("npc_conversations", "scenario", "canonical_state", "character_states", "progress_state", "authoritative_actions", "behavior_memory"):
        assert after[key] == before[key], key
    assert draft.review_status.value == "pending" and not any(draft.effects.model_dump().values())
    assert len(inspect_player_turn(client.app.state.session_service.repository.get(SOURCE_ID)).source_actions) == 1


def test_relayed_copy_cannot_pull_newer_witness_only_followup_into_group_draft(client: TestClient) -> None:
    npc = _setup(client, 4)
    assert _record(client, npc).status_code == 200
    record = _snapshot(client)["npc_conversations"][-1]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, record["record_id"]).status_code == 200
    assert _decide(client, record["record_id"]).status_code == 200
    secret_update = "仅原听众新知：邮戳证明蓝箱子里是替换证据。"
    assert _follow(client, record["record_id"], note=secret_update).status_code == 200
    assert _question(client, "", actor_id="investigator-1", action_text="我请旧电台值班员再说一次当晚的见闻。").status_code == 200
    provider = Provider()
    _generate(client, provider)
    memory = _context(provider)["known_npc_conversations"]
    assert memory[0]["text"] == STATEMENT and memory[0]["status"] is None
    assert memory[0]["follow_up_notes"] == []
    assert secret_update not in provider.calls[-1]["user_prompt"]
    assert "尚无共同核验状态" in memory[0]["status_label"]


def test_group_draft_omits_unshared_claim_even_after_party_reunion(client: TestClient) -> None:
    npc = _setup(client, 4)
    assert _record(client, npc).status_code == 200
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _question(client, "", actor_id="investigator-1", action_text="我向旧电台值班员询问昨夜的事。").status_code == 200
    provider = Provider()
    _generate(client, provider)
    assert _context(provider)["known_npc_conversations"] == []
    assert STATEMENT not in provider.calls[-1]["user_prompt"]


def test_private_question_and_named_old_claim_survive_unrelated_recent_records(client: TestClient) -> None:
    npc = _setup(client, 1)
    promise = "明晚我把夜班簿送到旅店；现在还没有交付。"
    assert _record(client, npc, text=promise, kind="promise").status_code == 200
    reference = _snapshot(client)["npc_conversations"][-1]["record_id"]
    for index in range(9):
        assert _record(client, npc, text=f"无关的第{index}项旧见闻。").status_code == 200
    assert _question(client, reference, actor_id="investigator-1", action_text="我追问这条旧约定，不把承诺当作已经交付。", private_action="true").status_code == 200
    provider = Provider()
    _generate(client, provider)
    memory = _context(provider)["known_npc_conversations"]
    assert 1 <= len(memory) <= 6
    old = next(item for item in memory if item["record_id"] == reference)
    assert old["text"] == promise and old["kind"] == "promise" and old["status"] == "open"
    assert old["kind_label"] == "约定"


def test_common_projection_strips_unknown_reply_parent_and_does_not_mutate_records() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    parent = NpcConversationRecord(
        record_id="parent-secret", npc_id="npc1", npc_name="甲", kind="statement", text="不应传出的旧说法",
        source_session_id="session-before", source_scene_id="scene1", source_event_id="event1",
        heard_by_actor_ids=["a"], created_at=now,
    )
    reply = NpcConversationRecord(
        record_id="reply-public", npc_id="npc1", npc_name="甲", kind="statement", text="各位现在只知道这一句",
        source_session_id="session-before", source_scene_id="scene1", source_event_id="event2",
        heard_by_actor_ids=["a", "b"], reply_to_record_id=parent.record_id, created_at=now + timedelta(seconds=1),
    )
    before = [item.model_dump_json() for item in (parent, reply)]
    shared = project_common_npc_conversations([parent, reply], viewer_ids=["b", "a", "a"])
    assert len(shared) == 1 and shared[0].reply_to_record_id is None
    assert "parent-secret" not in shared[0].model_dump_json()
    assert project_common_npc_conversations([parent, reply], viewer_ids=[]) == []
    assert [item.model_dump_json() for item in (parent, reply)] == before


def test_named_old_npc_and_quoted_reply_keep_relevant_history_within_budget(client: TestClient) -> None:
    npc = _setup(client, 1)
    assert _record(client, npc).status_code == 200
    parent = _snapshot(client)["npc_conversations"][-1]["record_id"]
    assert _question(client, parent, actor_id="investigator-1").status_code == 200
    source = inspect_player_turn(client.app.state.session_service.repository.get(SOURCE_ID)).source_actions[-1]
    answer = "我先前记错了时间，不能只凭这段记忆确认邮差行踪。"
    assert _reply(client, npc, source.action_id, text=answer).status_code == 200
    reply = _snapshot(client)["npc_conversations"][-1]["record_id"]
    assert _register(client, SOURCE_ID, operator_id=KEEPER_ID,
                     expected_state_version=_snapshot(client)["state_version"], name="茶摊老板",
                     introduce_now=True, introduction_confirmed=True).status_code == 200
    other = next(item["npc_id"] for item in _snapshot(client)["scenario"]["npcs"] if item["name"] == "茶摊老板")
    for index in range(8):
        assert _record(client, other, text=f"茶摊第{index}次无关的谈话。").status_code == 200
    assert _question(client, "", actor_id="investigator-1", action_text="我再向旧电台值班员核对他前后不同的说法。").status_code == 200
    provider = Provider()
    _generate(client, provider)
    memory = _context(provider)["known_npc_conversations"]
    assert len(memory) <= 6
    assert {parent, reply} <= {item["record_id"] for item in memory}
    assert next(item for item in memory if item["record_id"] == reply)["reply_to_record_id"] == parent
    assert memory.index(next(item for item in memory if item["record_id"] == parent)) < memory.index(next(item for item in memory if item["record_id"] == reply))


def test_prior_case_claim_is_available_after_followup_and_restart_without_reviving_npc(client: TestClient) -> None:
    npc = _setup(client, 3)
    promise = "下次在旅店碰面时，我会把夜班簿带来。"
    assert _record(client, npc, text=promise, kind="promise").status_code == 200
    parent = _resolve(client, SOURCE_ID)
    child = _activate(client, _follow_up(client, parent, scenario=_returning_scenario(suffix="draft-memory")))
    sid = child["session_id"]
    record = child["npc_conversations"][-1]["record_id"]
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _question(restarted, record, session_id=sid, action_text="我和同伴讨论上回的约定，准备下次见面追问。").status_code == 200
        before = _snapshot(restarted, sid)
        provider = Provider()
        _generate(restarted, provider, sid)
        memory = _context(provider)["known_npc_conversations"]
        assert memory[0]["text"] == promise and memory[0]["status"] == "open"
        assert "记录不表示 NPC 现在在场" in provider.calls[-1]["user_prompt"]
        assert _snapshot(restarted, sid)["canonical_state"] == before["canonical_state"]
        assert _snapshot(restarted, SOURCE_ID) == parent


def test_approved_edit_and_restarted_memory_continue_without_discarded_draft(client: TestClient) -> None:
    npc = _setup(client, 2)
    assert _record(client, npc, kind="promise", text="明晚交来夜班簿，尚未履行。").status_code == 200
    record = _snapshot(client)["npc_conversations"][-1]
    assert _question(client, record["record_id"]).status_code == 200
    provider = Provider("丢弃模型说法：柜员现在已经交出了夜班簿。")
    draft = _generate(client, provider).draft_action
    final = "主持人改写：约定仍未履行，先核对交付地点。"
    client.app.state.session_service.review_draft_action(SOURCE_ID, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision="edit", final_text=final,
        expected_state_version=_snapshot(client)["state_version"],
    ))
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _question(restarted, record["record_id"], action_text="我继续问交付地点，不替他履约。").status_code == 200
        assert "本次草稿会参考共同已知的 NPC 证言与约定" in restarted.get(f"/app/sessions/{SOURCE_ID}/keeper").text
        next_provider = Provider()
        _generate(restarted, next_provider)
        context = _context(next_provider)
        assert context["known_npc_conversations"][0]["status"] == "open"
        assert final in next_provider.calls[-1]["user_prompt"]
        assert "丢弃模型说法" not in next_provider.calls[-1]["user_prompt"]
