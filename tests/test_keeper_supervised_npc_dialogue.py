from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest, KeeperNpcDialogueResolutionRequest, KeeperNpcStateRequest,
    KeeperParticipantAttendanceRequest, PlayerActionRequest,
)
from coc_runner.domain.npc_dialogue import KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
from coc_runner.main import create_app
from coc_runner.application.player_turn_resolution import finalized_rule_check_receipt_ids, inspect_player_turn
from tests.test_keeper_supervised_npc_conversation_actions import _question, _session
from tests.test_keeper_supervised_npc_conversations import (
    KEEPER_ID, SOURCE_ID, SECRET, _setup, _record, _snapshot, _move,
)
from tests.test_keeper_supervised_campaign_world_memory import _resolve, _follow_up
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_keeper_supervised_clue_discovery_resolution import _use_rolls
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


ANSWER = "我记错了钟声时间；港务副本由旅店柜台保管。"


def _prepare(client: TestClient, count: int = 4) -> tuple[str, str, str]:
    npc_id = _setup(client, count)
    assert _record(client, npc_id).status_code == 200
    record_id = _snapshot(client)["npc_conversations"][0]["record_id"]
    actor = "investigator-1" if count == 1 else "investigator-2"
    assert _question(client, record_id, actor_id=actor).status_code == 200
    source_id = inspect_player_turn(_session(client)).source_actions[0].action_id
    return npc_id, record_id, source_id


def _reply(client: TestClient, target_npc: str, source_id: str, **overrides):
    data = {"operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client)["state_version"]),
            "source_player_action_id": source_id, "npc_id": target_npc, "kind": "statement",
            "text": ANSWER, "dialogue_confirmed": "true"}
    data.update(overrides)
    return client.post(f"/app/sessions/{SOURCE_ID}/keeper/npc-dialogue-resolution", data=data)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_keeper_reply_records_statement_and_closes_only_question_atomically(client: TestClient, count: int) -> None:
    npc_id, record_id, source_id = _prepare(client, count)
    before = _snapshot(client)
    page = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    assert "回应待裁定的 NPC 提问" in page.text and "确认回答并结束提问" in page.text
    assert _reply(client, npc_id, source_id).status_code == 200
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 1
    assert not inspect_player_turn(_session(client)).source_actions
    assert after["npc_conversations"][0] == before["npc_conversations"][0]
    new = after["npc_conversations"][-1]
    assert new["text"] == ANSWER and new["status"] == "open"
    assert new["heard_by_actor_ids"] == before["npc_conversations"][0]["heard_by_actor_ids"]
    action, event = after["authoritative_actions"][-1], after["timeline"][-1]
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
    assert len(after["timeline"]) == len(before["timeline"]) + 1
    assert action["canonical_event_id"] == new["source_event_id"] == event["event_id"]
    assert action["structured_action"]["type"] == KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE
    assert action["structured_action"]["source_player_action_ids"] == [source_id]
    assert action["structured_action"]["npc_conversation_record_id"] == new["record_id"]
    for key in ("scenario", "canonical_state", "character_states", "progress_state", "behavior_memory", "draft_actions", "reviewed_actions"):
        assert after[key] == before[key], key
    actor = "investigator-1" if count == 1 else "investigator-2"
    player_page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{actor}")
    assert "Keeper 已确认你的行动结果" in player_page.text
    assert _question(client, new["record_id"], actor_id=actor, action_text="我接着问副本由谁签收。").status_code == 200
    assert len(inspect_player_turn(_session(client)).source_actions) == 1
    assert _session(client).authoritative_actions[-1].structured_action["npc_conversation_reference"]["text"] == ANSWER
    assert record_id != new["record_id"]


def test_reply_does_not_close_other_investigator_declaration_or_leak_to_other_group(client: TestClient) -> None:
    npc_id, record_id, source_id = _prepare(client)
    assert _question(client, record_id, actor_id="investigator-3", action_text="我另问箱子颜色。").status_code == 200
    assert _record(client, npc_id, text=SECRET, publish_to_witnesses="false").status_code == 200
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id, kind="promise", text="明晚我把港务副本带来。").status_code == 200
    batch = inspect_player_turn(_session(client))
    assert len(batch.source_actions) == 1 and batch.source_actions[0].actor_id == "investigator-3"
    assert _snapshot(client)["npc_conversations"][:-1] == before["npc_conversations"]
    for actor, sees in (("investigator-1", False), ("investigator-2", True), ("investigator-3", True), ("investigator-4", True)):
        data = json.dumps(_investigator_state(client, SOURCE_ID, actor), ensure_ascii=False)
        assert ("明晚我把港务副本带来" in data) is sees
        assert SECRET not in data


def test_private_question_stays_private_even_with_present_public_npc(client: TestClient) -> None:
    npc_id = _setup(client, 4)
    service = client.app.state.session_service
    source = service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-2", action_text="我避开其他人，低声询问保管人。",
        visibility_scope="investigator_private", expected_state_version=_snapshot(client)["state_version"],
    )).authoritative_action
    assert _reply(client, npc_id, source.action_id).status_code == 200
    assert _snapshot(client)["npc_conversations"][-1]["heard_by_actor_ids"] == ["investigator-2"]
    for actor in ("investigator-1", "investigator-3", "investigator-4"):
        assert ANSWER not in json.dumps(_investigator_state(client, SOURCE_ID, actor), ensure_ascii=False)


@pytest.mark.parametrize("overrides,status", [
    ({"dialogue_confirmed": "false"}, 400), ({"operator_id": "investigator-2"}, 403),
    ({"expected_state_version": "1"}, 409), ({"source_player_action_id": "guessed-source"}, 400),
    ({"npc_id": "unknown-npc"}, 400), ({"kind": "automatic_truth"}, 400),
    ({"text": "  "}, 400), ({"text": "x" * 601}, 400),
])
def test_invalid_or_unconfirmed_reply_does_not_change_state(client: TestClient, overrides: dict, status: int) -> None:
    npc_id, _, source_id = _prepare(client)
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id, **overrides).status_code == status
    assert _snapshot(client) == before


def test_moved_missing_or_unknown_npc_cannot_answer(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    client.app.state.session_service.update_keeper_npc_state(SOURCE_ID, npc_id, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client)["state_version"], stance="戒备",
        known_to_investigators=True, present_in_current_scene=False, public_note="值班员离开了码头。", update_confirmed=True,
    ))
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id).status_code == 400
    assert _snapshot(client) == before
    assert "确认回答并结束提问" not in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text


def test_absent_actor_is_not_answered_and_absent_witnesses_do_not_acquire_reply(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    service = client.app.state.session_service
    def absent(actor: str) -> None:
        service.update_keeper_participant_attendance(SOURCE_ID, KeeperParticipantAttendanceRequest(
            operator_id=KEEPER_ID, actor_id=actor, status="absent", absence_reason="暂时离线",
            expected_state_version=_snapshot(client)["state_version"],
        ))
    absent("investigator-4")
    assert _reply(client, npc_id, source_id).status_code == 200
    assert ANSWER not in json.dumps(_investigator_state(client, SOURCE_ID, "investigator-4"), ensure_ascii=False)
    new = _snapshot(client)["npc_conversations"][-1]
    assert _question(client, new["record_id"]).status_code == 200
    next_id = inspect_player_turn(_session(client)).source_actions[0].action_id
    absent("investigator-2")
    before = _snapshot(client)
    assert _reply(client, npc_id, next_id).status_code == 400
    assert _snapshot(client) == before


def test_open_check_request_blocks_reply_until_keeper_cancels(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    service = client.app.state.session_service
    prompt = service.request_investigator_check(SOURCE_ID, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client)["state_version"],
        target_actor_id="investigator-2", source_player_action_id=source_id, check_kind="skill",
        check_name="侦查", difficulty="regular",
    ))
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id).status_code == 409
    assert _snapshot(client) == before
    service.cancel_investigator_check(SOURCE_ID, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=KEEPER_ID, expected_state_version=before["state_version"],
    ))
    assert _reply(client, npc_id, source_id).status_code == 200


def test_existing_deterministic_receipt_is_preserved_and_finalized(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    _use_rolls(client, [90])
    checked = client.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2/skill-check", data={
        "expected_state_version": str(_snapshot(client)["state_version"]), "skill_name": "侦查", "dice_modifier": "normal",
    })
    assert checked.status_code == 200
    before = _snapshot(client)
    receipt = inspect_player_turn(_session(client)).rule_check_receipts[0]
    assert _reply(client, npc_id, source_id).status_code == 200
    after = _snapshot(client)
    assert after["authoritative_actions"][:-1] == before["authoritative_actions"]
    assert after["authoritative_actions"][-1]["structured_action"]["rule_check_receipt_action_ids"] == [receipt.action_id]
    assert receipt.action_id in finalized_rule_check_receipt_ids(_session(client))


def test_reply_conflicts_with_pending_ai_draft(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    drafted = client.post(f"/app/sessions/{SOURCE_ID}/keeper/demo-turn-draft", data={
        "expected_state_version": str(_snapshot(client)["state_version"]),
    }, follow_redirects=False)
    assert drafted.status_code == 303
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id).status_code == 409
    assert _snapshot(client) == before


def test_reply_cannot_bypass_open_pushed_roll(client: TestClient) -> None:
    from tests.test_supervised_pushed_check_workflow import _record_failed_skill_check, _request_push, _decide_push
    npc_id, _, source_id = _prepare(client)
    _use_rolls(client, [90])
    receipt = _record_failed_skill_check(client, SOURCE_ID, "investigator-2", source_player_action_id=source_id)
    push = _request_push(client, SOURCE_ID, "investigator-2", receipt, justification="我取出公开值班表再次询问时间。")
    before = _snapshot(client)
    assert _reply(client, npc_id, source_id).status_code == 409
    assert _snapshot(client) == before
    _decide_push(client, SOURCE_ID, KEEPER_ID, push, decision="reject")
    assert _reply(client, npc_id, source_id).status_code == 200


def test_late_arrival_does_not_expand_original_question_audience(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    client.app.state.session_service.update_keeper_npc_state(SOURCE_ID, npc_id, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client)["state_version"], stance="戒备",
        known_to_investigators=True, present_in_current_scene=True,
        public_note="新到的人也认识值班员，但没有听到刚才的提问。", update_confirmed=True,
    ))
    assert _reply(client, npc_id, source_id).status_code == 200
    assert _snapshot(client)["npc_conversations"][-1]["heard_by_actor_ids"] == ["investigator-2", "investigator-3", "investigator-4"]
    assert ANSWER not in json.dumps(_investigator_state(client, SOURCE_ID, "investigator-1"), ensure_ascii=False)


def test_generic_manual_action_cannot_forge_dialogue_resolution(client: TestClient) -> None:
    _, _, source_id = _prepare(client)
    before = _snapshot(client)
    response = client.post(f"/sessions/{SOURCE_ID}/manual-action", json={
        "operator_id": KEEPER_ID, "action_text": "试图跳过专用确认。",
        "expected_state_version": before["state_version"],
        "structured_action": {"type": KEEPER_NPC_DIALOGUE_RESOLUTION_ACTION_TYPE,
                              "resolves_player_actions": True, "source_player_action_ids": [source_id]},
    })
    assert response.status_code == 400
    assert _snapshot(client) == before


def test_racing_and_duplicate_replies_are_saved_exactly_once(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    service = client.app.state.session_service
    before = _snapshot(client)
    def reply(_: int) -> str:
        try:
            service.resolve_keeper_npc_dialogue(SOURCE_ID, npc_id, KeeperNpcDialogueResolutionRequest(
                operator_id=KEEPER_ID, expected_state_version=before["state_version"],
                source_player_action_id=source_id, kind="statement", text=ANSWER, dialogue_confirmed=True,
            ))
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reply, range(2))) == ["conflict", "saved"]
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["npc_conversations"]) == len(before["npc_conversations"]) + 1
    assert _reply(client, npc_id, source_id).status_code == 400
    assert _snapshot(client) == after


def test_response_record_and_closed_turn_survive_restart_and_follow_up_session(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _reply(restarted, npc_id, source_id).status_code == 200
    assert not inspect_player_turn(_session(client)).source_actions
    original = _resolve(client, SOURCE_ID)
    child = _activate(client, _follow_up(client, original, scenario=_returning_scenario(suffix="dialogue")))
    for actor, sees in (("investigator-1", False), ("investigator-2", True)):
        assert (ANSWER in json.dumps(_investigator_state(client, child["session_id"], actor), ensure_ascii=False)) is sees
    assert _snapshot(client) == original


def test_remote_player_cross_origin_and_operator_spoofing_cannot_answer(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    before = _snapshot(client)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-2"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _reply(player, npc_id, source_id).status_code == 403
        assert _snapshot(client) == before
    with _network_client(client.app) as keeper:
        keeper.get(f"/app/sessions/{SOURCE_ID}/join")
        assert keeper.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "keeper"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        keeper.headers["origin"] = "http://invalid.example"
        assert _reply(keeper, npc_id, source_id).status_code == 403
        assert _snapshot(client) == before


def test_answer_html_is_escaped_and_cannot_inject_effects(client: TestClient) -> None:
    npc_id, _, source_id = _prepare(client)
    with pytest.raises(ValidationError):
        KeeperNpcDialogueResolutionRequest(operator_id=KEEPER_ID, expected_state_version=1,
            source_player_action_id=source_id, kind="statement", text=ANSWER, dialogue_confirmed=True,
            effects={"auto_approve": True})
    text = '<script>alert("unsafe")</script>我拒绝回答。'
    assert _reply(client, npc_id, source_id, text=text).status_code == 200
    for path in (f"/app/sessions/{SOURCE_ID}/keeper", f"/app/sessions/{SOURCE_ID}/investigator/investigator-2"):
        page = client.get(path)
        assert text not in page.text and "&lt;script&gt;" in page.text


def test_four_investigators_can_finish_multiscene_module_after_dialogue_and_restart(client: TestClient) -> None:
    from tests.test_keeper_supervised_scenario_resolution import _confirm_fog_harbor_rescue, _play_round, FULL_CONCLUSION_ID
    npc_id, _, source_id = _prepare(client)
    assert _reply(client, npc_id, source_id).status_code == 200
    assert _record(client, npc_id, text=SECRET, publish_to_witnesses="false").status_code == 200
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    actions = (
        "我沿潮湿脚印检查码头石阶。",
        "我去旅店询问阿岚并核对林守潮未寄出的短信。",
        "我逐项核对第三夜账册缺页和复写纸压痕。",
        "我检查钟锤下的新铜销、钢索和退潮刻度。",
        "我沿钢索抵达潮洞，回应三短一长信号并寻找林守潮。",
        "我拆开受潮货签夹层，固定搬运日期、暗号与走私证据。",
    )
    scenes = (
        ("scene.fog_harbor_dock", "码头", "沿退潮石阶核对脚印。"),
        ("scene.fog_harbor_inn", "旅店", "在柜台询问目击者。"),
        ("scene.fog_harbor_inn", "旅店", "核对账册与压痕。"),
        ("scene.fog_harbor_tower_mechanism", "钟楼机械层", "查看铜销与钢索。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "沿钢索回应敲击。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "固定受潮货签。"),
    )
    visited: set[str] = set()
    def rounds(test_client: TestClient, indices: range) -> None:
        for index in indices:
            target, title, summary = scenes[index]
            if investigator_scene(_session(test_client), "investigator-1").scene_id != target:
                moved = test_client.post(f"/app/sessions/{SOURCE_ID}/keeper/investigator-movement", data={
                    "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(test_client)["state_version"]),
                    **{f"move_actor__investigator-{i}": "true" for i in range(1, 5)},
                    "target_scene_id": target, "public_title": title, "public_summary": summary,
                    "reason": "Keeper 确认全队选择这条调查路线。", "transition_confirmed": "true",
                    "keeper_override_confirmed": "true",
                })
                assert moved.status_code == 200
            assert all(investigator_scene(_session(test_client), f"investigator-{i}").scene_id == target for i in range(1, 5))
            if _snapshot(test_client)["current_scene"]["scene_id"] != target:
                focused = test_client.post(f"/app/sessions/{SOURCE_ID}/keeper/scene-focus", data={
                    "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(test_client)["state_version"]),
                    "actor_id": "investigator-1", "focus_confirmed": "true",
                })
                assert focused.status_code == 200
            visited.add(target)
            for actor in ("investigator-2", "investigator-3", "investigator-4"):
                submitted = test_client.post(f"/app/sessions/{SOURCE_ID}/investigator/{actor}/action", data={
                    "expected_state_version": str(_snapshot(test_client)["state_version"]),
                    "action_text": f"我与队友协作，本轮重点：{actions[index]}",
                }, follow_redirects=False)
                assert submitted.status_code == 303
            if index == 0:
                _use_rolls(test_client, [90])
                assert test_client.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2/skill-check", data={
                    "expected_state_version": str(_snapshot(test_client)["state_version"]),
                    "skill_name": "侦查", "dice_modifier": "normal",
                }).status_code == 200
            _play_round(test_client, session_id=SOURCE_ID, keeper_id=KEEPER_ID,
                        investigator_id="investigator-1", action_text=actions[index])
            assert not inspect_player_turn(_session(test_client)).source_actions
    rounds(client, range(3))
    saved = _snapshot(client)
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted) == saved
        rounds(restarted, range(3, 6))
        _confirm_fog_harbor_rescue(restarted, session_id=SOURCE_ID, keeper_id=KEEPER_ID)
        before = _snapshot(restarted)
        assert len(visited) >= 4
        assert len(before["progress_state"]["completed_beats"]) == 6
        result = restarted.post(f"/sessions/{SOURCE_ID}/keeper/scenario-resolution", json={
            "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID, "public_epilogue": "四名调查员固定证据，结束了这次调查。",
            "resolution_confirmed": True, "override_confirmed": False,
        })
        assert result.status_code == 201, result.text
        assert _snapshot(restarted)["status"] == "completed"
        for index in range(1, 5):
            view = _investigator_state(restarted, SOURCE_ID, f"investigator-{index}")
            assert view["scenario_resolution"]["outcome"] == "resolved"
            assert SECRET not in json.dumps(view, ensure_ascii=False)
