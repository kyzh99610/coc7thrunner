from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import (
    RULE_CHECK_RECEIPT_ACTION_TYPE,
    build_fog_harbor_demo_round_token,
    inspect_fog_harbor_demo_round,
)
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import SessionState, StartCombatContextRequest
from coc_runner.main import create_app


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _session(client: TestClient, session_id: str) -> SessionState:
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )
    return session


def _create_session(
    client: TestClient,
    *names: str,
) -> tuple[str, str, list[str]]:
    payload = {
        "keeper_name": "多人测试 Keeper",
        "playtest_group": "multi-investigator-round",
        "scenario_template": "fog_harbor_bells",
    }
    payload.update(
        {
            f"investigator_{index}_name": name
            for index, name in enumerate(names, start=1)
        }
    )
    response = client.post("/app/setup", data=payload, follow_redirects=False)
    assert response.status_code == 303
    session_id = response.headers["location"].removeprefix("/app/sessions/")
    snapshot = _snapshot(client, session_id)
    return (
        session_id,
        str(snapshot["keeper_id"]),
        [str(participant["actor_id"]) for participant in snapshot["participants"]],
    )


def _post(
    client: TestClient,
    path: str,
    *,
    session_id: str,
    data: dict[str, Any] | None = None,
) -> Any:
    payload = dict(data or {})
    payload["expected_state_version"] = _snapshot(client, session_id)["state_version"]
    response = client.post(path, data=payload, follow_redirects=False)
    assert response.status_code == 303
    return response


def _start(client: TestClient, session_id: str, keeper_id: str) -> None:
    response = _post(
        client,
        f"/app/sessions/{session_id}/keeper/lifecycle",
        session_id=session_id,
        data={"operator_id": keeper_id, "target_status": "active"},
    )
    assert "demo_result=lifecycle-updated" in response.headers["location"]


def _submit(
    client: TestClient,
    session_id: str,
    actor_id: str,
    text: str,
) -> Any:
    return _post(
        client,
        f"/app/sessions/{session_id}/investigator/{actor_id}/action",
        session_id=session_id,
        data={"action_text": text},
    )


def _use_fixed_rolls(client: TestClient, *totals: int) -> None:
    remaining = iter(totals)

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(remaining)
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=roller
    )


def _submit_rule_check(
    client: TestClient,
    session_id: str,
    actor_id: str,
    *,
    endpoint: str = "skill-check",
    field_name: str = "skill_name",
    field_value: str = "图书馆使用",
    expected_state_version: int | None = None,
    expected_round_token: str | None = None,
) -> Any:
    session = _session(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/{endpoint}",
        data={
            "expected_state_version": (
                session.state_version
                if expected_state_version is None
                else expected_state_version
            ),
            "expected_demo_round_token": (
                build_fog_harbor_demo_round_token(session)
                if expected_round_token is None
                else expected_round_token
            ),
            field_name: field_value,
            "dice_modifier": "normal",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    return response


def _prepare(
    client: TestClient,
    session_id: str,
    selected_source_ids: list[str] | None = None,
) -> dict[str, Any]:
    response = _post(
        client,
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        session_id=session_id,
        data=(
            {"select_draft_sources": "true", **{
                f"draft_source__{source_id}": "true" for source_id in selected_source_ids
            }} if selected_source_ids is not None else None
        ),
    )
    assert "demo_result=draft-prepared" in response.headers["location"]
    return next(
        draft
        for draft in _snapshot(client, session_id)["draft_actions"]
        if draft["review_status"] == "pending"
    )


def _approve(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    draft: dict[str, Any],
) -> None:
    response = _post(
        client,
        f"/app/sessions/{session_id}/draft-actions/{draft['draft_id']}/review",
        session_id=session_id,
        data={
            "reviewer_id": keeper_id,
            "decision": "approve",
            "final_text": draft["draft_text"],
            "editor_notes": "Keeper 已核对多人行动来源与公开范围。",
        },
    )
    assert "demo_result=review-approved" in response.headers["location"]


def _clue(snapshot: dict[str, Any], clue_id: str) -> dict[str, Any]:
    return next(
        clue for clue in snapshot["scenario"]["clues"] if clue["clue_id"] == clue_id
    )


def _turn_card(page: str) -> str:
    return page.split('<article id="keeper-demo-turn"', 1)[1].split('</article>', 1)[0]


@pytest.mark.parametrize("player_count", [2, 4])
def test_keeper_resolves_selected_actions_without_consuming_peers(
    client: TestClient, player_count: int,
) -> None:
    session_id, keeper_id, actors = _create_session(
        client, *(f"独立调查员{i}" for i in range(player_count)),
    )
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actors[0], "我去旅店询问阿岚，核对未寄出的短信。")
    for actor in actors[1:]:
        _submit(client, session_id, actor, "我留在码头检查潮湿脚印。")
    _use_fixed_rolls(client, 20, 99)
    _submit_rule_check(client, session_id, actors[0])
    _submit_rule_check(client, session_id, actors[1])
    original = _snapshot(client, session_id)
    batch = inspect_fog_harbor_demo_round(_session(client, session_id))
    sources = list(batch.source_action_ids)
    page = _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert "选择本次裁定的行动" in page
    for index, source in enumerate(sources):
        control = page.split(f'name="draft_source__{source}"', 1)[1].split("/>", 1)[0]
        assert ("checked" in control) == (index == 0)
    draft = _prepare(client, session_id, sources[:1])
    structured = draft["structured_action"]
    assert structured["source_player_action_ids"] == sources[:1]
    assert structured["source_actor_ids"] == actors[:1]
    assert structured["rule_check_receipt_count"] == 1
    assert structured["failed_rule_check_count"] == 0
    assert structured["rule_check_receipts"][0]["actor_id"] == actors[0]
    assert draft["effects"]["scene_transitions"] == []
    assert "不会移动全队" in draft["rationale_summary"]
    assert "不会移动全队" not in draft["draft_text"]
    for actor in actors:
        assert draft["draft_text"] not in client.get(
            f"/app/sessions/{session_id}/investigator/{actor}"
        ).text
    _approve(client, session_id, keeper_id, draft)
    after = _snapshot(client, session_id)
    assert after["current_scene"] == original["current_scene"]
    assert _clue(after, "clue.fog_harbor_unsent_message")["discovered_by"] == actors[:1]
    assert _clue(after, "clue.fog_harbor_footprints")["discovered_by"] == []
    remaining = inspect_fog_harbor_demo_round(_session(client, session_id))
    assert list(remaining.source_action_ids) == sources[1:]
    assert [receipt.actor_id for receipt in remaining.rule_check_receipts] == actors[1:2]

    settings = client.app.state.settings.model_copy(deep=True)
    with TestClient(create_app(settings)) as resumed:
        assert list(inspect_fog_harbor_demo_round(_session(resumed, session_id)).source_action_ids) == sources[1:]
        peer_draft = _prepare(resumed, session_id, sources[1:])
        assert peer_draft["structured_action"]["source_actor_ids"] == actors[1:]
        assert peer_draft["structured_action"]["failed_rule_check_count"] == 1
        assert peer_draft["structured_action"]["clue_id"] == "clue.fog_harbor_footprints"
        _approve(resumed, session_id, keeper_id, peer_draft)
        assert not inspect_fog_harbor_demo_round(_session(resumed, session_id)).source_actions
        assert _clue(_snapshot(resumed, session_id), "clue.fog_harbor_footprints")["discovered_by"] == actors[1:]


def test_draft_source_selection_rejects_empty_foreign_and_closed_actions(
    client: TestClient,
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟", "周岚")
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actors[0], "我检查脚印。")
    _submit(client, session_id, actors[1], "我核对账册。")
    source_ids = list(inspect_fog_harbor_demo_round(_session(client, session_id)).source_action_ids)
    other_id, other_keeper, others = _create_session(client, "其他会话")
    _start(client, other_id, other_keeper)
    _submit(client, other_id, others[0], "我检查码头。")
    foreign_id = inspect_fog_harbor_demo_round(_session(client, other_id)).source_action_ids[0]

    def rejected(ids: list[str]) -> None:
        before = _snapshot(client, session_id)
        response = _post(
            client, f"/app/sessions/{session_id}/keeper/demo-turn-draft",
            session_id=session_id,
            data={"select_draft_sources": "true", **{
                f"draft_source__{source_id}": "true" for source_id in ids
            }},
        )
        assert "demo_error=invalid-action-selection" in response.headers["location"]
        assert "请至少勾选一条本局尚未裁定的声明" in client.get(response.headers["location"]).text
        assert _snapshot(client, session_id) == before

    rejected([])
    rejected([source_ids[0], foreign_id])
    draft = _prepare(client, session_id, source_ids[:1])
    _approve(client, session_id, keeper_id, draft)
    rejected(source_ids)


def test_explicit_joint_selection_keeps_joint_outcome_and_rejects_resubmission(
    client: TestClient,
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟", "周岚")
    _start(client, session_id, keeper_id)
    for actor in actors:
        _submit(client, session_id, actor, "我与队友共同前往旅店询问阿岚。")
    sources = list(inspect_fog_harbor_demo_round(_session(client, session_id)).source_action_ids)
    old_version = _snapshot(client, session_id)["state_version"]
    draft = _prepare(client, session_id, sources)
    assert draft["structured_action"]["source_actor_ids"] == actors
    assert draft["effects"]["scene_transitions"][0]["scene_id"] == "scene.fog_harbor_inn"
    before = _snapshot(client, session_id)
    repeated = client.post(
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        data={"expected_state_version": old_version, "select_draft_sources": "true", **{
            f"draft_source__{source_id}": "true" for source_id in sources
        }}, follow_redirects=False,
    )
    assert "demo_error=stale-state" in repeated.headers["location"]
    assert _snapshot(client, session_id) == before
    _approve(client, session_id, keeper_id, draft)
    assert _snapshot(client, session_id)["current_scene"]["scene_id"] == "scene.fog_harbor_inn"
    assert not inspect_fog_harbor_demo_round(_session(client, session_id)).source_actions


def test_manual_narration_and_demo_drafts_share_the_same_pending_batch(
    client: TestClient,
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟", "许墨")
    _start(client, session_id, keeper_id)
    for actor, text in zip(actors, ("核对靴印纹路。", "询问夜班证人。"), strict=True):
        _submit(client, session_id, actor, text)
    sources = inspect_fog_harbor_demo_round(_session(client, session_id)).source_actions

    def narrate(source_ids: list[str]) -> Any:
        return client.post(
            f"/app/sessions/{session_id}/keeper/narration",
            data={
                "operator_id": keeper_id,
                "expected_state_version": _snapshot(client, session_id)["state_version"],
                "narration_text": "Keeper 记录眼前的雾气与证人回应。",
                "visibility_scope": "public",
                "narration_confirmed": "true",
                **{f"resolve_player_action__{source_id}": "true" for source_id in source_ids},
            },
        )

    independent = narrate([])
    assert independent.status_code == 200
    assert "2/2" in _turn_card(independent.text)
    first = narrate([sources[0].action_id])
    assert first.status_code == 200
    card = _turn_card(first.text)
    assert "1/2" in card
    assert "核对靴印纹路" not in card
    assert "询问夜班证人" in card
    assert inspect_fog_harbor_demo_round(_session(client, session_id)).source_action_ids == (
        sources[1].action_id,
    )
    resolved_player = client.get(f"/app/sessions/{session_id}/investigator/{actors[0]}").text
    waiting_player = client.get(f"/app/sessions/{session_id}/investigator/{actors[1]}").text
    assert 'name="action_text"' in resolved_player
    assert "Keeper 已确认你的行动结果" in resolved_player
    assert 'name="action_text"' not in waiting_player
    assert "行动已提交，等待 Keeper" in waiting_player
    final = narrate([sources[1].action_id])
    assert final.status_code == 200
    assert "0/2" in _turn_card(final.text)
    assert "收束当前行动并准备待审草稿" not in _turn_card(final.text)
    before = _snapshot(client, session_id)
    assert "0/2" in _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert _snapshot(client, session_id) == before
    replay = _post(client, f"/app/sessions/{session_id}/keeper/demo-turn-draft", session_id=session_id)
    assert "draft-prepared" not in replay.headers["location"]
    assert _snapshot(client, session_id) == before
    assert "action-submitted" in _submit(client, session_id, actors[0], "继续核对下一条线索。").headers["location"]
    draft = _prepare(client, session_id)
    assert not set(draft["structured_action"]["source_player_action_ids"]).intersection(
        source.action_id for source in sources
    )


@pytest.mark.parametrize("resolution", ["clue", "scene"])
def test_keeper_turn_card_removes_manually_resolved_fog_harbor_sources(
    client: TestClient, resolution: str
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟")
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actors[0], "检查湿脚印，沿足迹前往旅店。")
    source = inspect_fog_harbor_demo_round(_session(client, session_id)).source_actions[0]
    if resolution == "clue":
        _use_fixed_rolls(client, 30)
        _submit_rule_check(client, session_id, actors[0], field_value="侦查")
        receipt = inspect_fog_harbor_demo_round(_session(client, session_id)).rule_check_receipts[0]
        response = client.post(
            f"/sessions/{session_id}/keeper/clues/clue.fog_harbor_footprints/discovery-resolution",
            json={
                "operator_id": keeper_id,
                "expected_state_version": _snapshot(client, session_id)["state_version"],
                "source_player_action_id": source.action_id,
                "rule_check_receipt_action_id": receipt.action_id,
                "outcome": "shared_with_party",
                "result_narration": "脚印指向旅店，却在干燥门槛前中断。",
                "resolution_confirmed": True,
            },
        )
    else:
        response = client.post(
            f"/app/sessions/{session_id}/keeper/scene-transition",
            data={
                "operator_id": keeper_id,
                "expected_state_version": _snapshot(client, session_id)["state_version"],
                "target_scene_id": "scene.fog_harbor_inn",
                "reason": "Keeper 确认调查员沿公开路线抵达旅店。",
                "transition_confirmed": "true",
                "keeper_override_confirmed": "true",
                f"resolve_player_action__{source.action_id}": "true",
            },
        )
    assert response.status_code == (201 if resolution == "clue" else 200), response.text
    assert not inspect_fog_harbor_demo_round(_session(client, session_id)).source_actions
    before = _snapshot(client, session_id)
    card = _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert "0/1" in card
    assert "收束当前行动并准备待审草稿" not in card
    assert "叙事后果待审" not in card
    player_page = client.get(f"/app/sessions/{session_id}/investigator/{actors[0]}").text
    assert 'name="action_text"' in player_page
    assert "行动已提交，等待 Keeper" not in player_page
    assert _snapshot(client, session_id) == before


def test_keeper_turn_card_uses_final_luck_receipt_not_discarded_failure(
    client: TestClient,
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟")
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actors[0], "逐一比对石阶上的靴印。")
    _use_fixed_rolls(client, 75)
    _submit_rule_check(client, session_id, actors[0], field_value="侦查")
    failed_card = _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert "75/70" in failed_card
    receipt = inspect_fog_harbor_demo_round(_session(client, session_id)).rule_check_receipts[0]
    spent = _post(
        client,
        f"/app/sessions/{session_id}/investigator/{actors[0]}/luck-spends",
        session_id=session_id,
        data={"rule_check_receipt_action_id": receipt.action_id},
    )
    assert "demo_result=luck-spent" in spent.headers["location"]
    final_card = _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert "75/70" not in final_card
    assert "70/70" in final_card
    assert "1/1" in final_card
    assert "收束当前行动并准备待审草稿" in final_card
    player_page = client.get(f"/app/sessions/{session_id}/investigator/{actors[0]}").text
    turn_status = player_page.split('<article id="investigator-turn-status"', 1)[1].split('</article>', 1)[0]
    assert "70/70" in turn_status
    assert "75/70" not in turn_status


def test_private_manual_resolution_unblocks_only_its_owner_without_leaking_result(
    client: TestClient,
) -> None:
    session_id, keeper_id, actors = _create_session(client, "林舟", "许墨")
    _start(client, session_id, keeper_id)
    for actor in actors:
        _submit(client, session_id, actor, "分别核对自己手边的记录。")
    source = inspect_fog_harbor_demo_round(_session(client, session_id)).source_actions[0]
    private_result = "只有林舟认出了旧便签上的私人联络暗记。"
    response = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": keeper_id,
            "expected_state_version": _snapshot(client, session_id)["state_version"],
            "narration_text": private_result,
            "visibility_scope": "investigator_private",
            "recipient_actor_id": actors[0],
            f"resolve_player_action__{source.action_id}": "true",
            "narration_confirmed": "true",
        },
    )
    assert response.status_code == 200
    before = _snapshot(client, session_id)
    owner = client.get(f"/app/sessions/{session_id}/investigator/{actors[0]}").text
    peer = client.get(f"/app/sessions/{session_id}/investigator/{actors[1]}").text
    assert private_result in owner
    assert 'name="action_text"' in owner
    assert private_result not in peer
    assert 'name="action_text"' not in peer
    assert "行动已提交，等待 Keeper" in peer
    assert "1/2" in _turn_card(client.get(f"/app/sessions/{session_id}/keeper").text)
    assert _snapshot(client, session_id) == before


def test_two_investigators_submit_independently_and_share_one_reviewed_outcome(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟", "周岚")
    first_actor, second_actor = actor_ids
    _start(client, session_id, keeper_id)

    first_text = "我沿码头石阶核对潮湿脚印的方向。"
    first_response = _submit(client, session_id, first_actor, first_text)
    assert "demo_result=action-submitted" in first_response.headers["location"]

    first_page = client.get(
        f"/app/sessions/{session_id}/investigator/{first_actor}"
    ).text
    second_page = client.get(
        f"/app/sessions/{session_id}/investigator/{second_actor}"
    ).text
    assert "行动已提交，等待 Keeper" in first_page
    assert "其他调查员仍可各自声明一次" in first_page
    assert "队友已提交，轮到你声明" in second_page
    assert "林舟 已提交本轮行动" in second_page
    assert 'name="action_text"' not in first_page
    assert 'name="action_text"' in second_page

    before_duplicate = _snapshot(client, session_id)
    duplicate = _submit(client, session_id, first_actor, "我再次提交同一行动。")
    assert "demo_error=action-waiting" in duplicate.headers["location"]
    after_duplicate = _snapshot(client, session_id)
    assert len(after_duplicate["authoritative_actions"]) == len(
        before_duplicate["authoritative_actions"]
    )

    second_text = "我询问码头工人，并把目击时间与脚印交叉核对。"
    second_response = _submit(client, session_id, second_actor, second_text)
    assert "demo_result=action-submitted" in second_response.headers["location"]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "本轮已有 2/2 名调查员提交行动" in keeper_page
    assert "当前无需等待其他在场调查员" in keeper_page
    assert first_text in keeper_page
    assert second_text in keeper_page
    assert "收束当前行动并准备待审草稿" in keeper_page

    draft = _prepare(client, session_id)
    structured = draft["structured_action"]
    assert structured["party_action_count"] == 2
    assert structured["source_actor_ids"] == actor_ids
    assert len(structured["source_player_action_ids"]) == 2
    assert (
        structured["source_player_action_id"]
        == structured["source_player_action_ids"][0]
    )
    assert structured["player_action_excerpts"] == [
        {"actor_id": first_actor, "text": first_text},
        {"actor_id": second_actor, "text": second_text},
    ]
    assert draft["draft_text"].startswith("林舟、周岚的行动：")

    pending_page = client.get(
        f"/app/sessions/{session_id}/investigator/{second_actor}"
    ).text
    assert "Keeper 正在审查本轮汇总" in pending_page
    assert "本轮行动收集已经结束" in pending_page
    assert draft["draft_text"] not in pending_page
    assert "潮洞机械" not in pending_page
    assert 'name="action_text"' not in pending_page

    _approve(client, session_id, keeper_id, draft)
    snapshot = _snapshot(client, session_id)
    clue = _clue(snapshot, "clue.fog_harbor_footprints")
    assert clue["status"] == "shared_with_party"
    assert clue["discovered_by"] == actor_ids
    assert clue["owner_actor_ids"] == actor_ids
    reviewed = snapshot["reviewed_actions"][-1]["final_structured_action"]
    assert reviewed["source_actor_ids"] == actor_ids
    assert reviewed["source_player_action_ids"] == structured["source_player_action_ids"]


def test_keeper_can_close_a_partial_round_without_erasing_absent_investigator(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(
        client,
        "林舟",
        "周岚",
        "沈砚",
    )
    first_actor, second_actor, absent_actor = actor_ids
    _start(client, session_id, keeper_id)
    _submit(client, session_id, first_actor, "我检查石阶上的潮湿脚印。")
    _submit(client, session_id, second_actor, "我记录脚印宽度并寻找相同鞋底。")

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "本轮已有 2/3 名调查员提交行动" in keeper_page
    assert "尚未提交：沈砚" in keeper_page
    assert "视为本轮暂不行动" in keeper_page

    draft = _prepare(client, session_id)
    assert draft["structured_action"]["source_actor_ids"] == actor_ids[:2]
    _approve(client, session_id, keeper_id, draft)

    absent_page = client.get(
        f"/app/sessions/{session_id}/investigator/{absent_actor}"
    ).text
    assert "Keeper 已确认公开结果" in absent_page
    assert 'name="action_text"' in absent_page
    next_response = _submit(
        client,
        session_id,
        absent_actor,
        "上一轮我留守旅店；这一轮我去找阿岚核对短信。",
    )
    assert "demo_result=action-submitted" in next_response.headers["location"]

    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    batch = inspect_fog_harbor_demo_round(session)
    assert batch.round_number == 2
    assert batch.submitted_actor_ids == (absent_actor,)
    assert batch.waiting_actor_ids == (first_actor, second_actor)


def test_four_investigator_round_is_bounded_to_one_action_per_actor(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(
        client,
        "林舟",
        "周岚",
        "沈砚",
        "顾遥",
    )
    _start(client, session_id, keeper_id)
    for index, actor_id in enumerate(actor_ids, start=1):
        response = _submit(
            client,
            session_id,
            actor_id,
            f"第 {index} 名调查员从不同角度核对码头脚印。",
        )
        assert "demo_result=action-submitted" in response.headers["location"]

    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    batch = inspect_fog_harbor_demo_round(session)
    assert batch.submitted_actor_ids == tuple(actor_ids)
    assert batch.waiting_actor_ids == ()
    assert len(batch.source_action_ids) == 4

    draft = _prepare(client, session_id)
    assert draft["structured_action"]["party_action_count"] == 4
    assert draft["structured_action"]["source_actor_ids"] == actor_ids

    late_duplicate = _submit(client, session_id, actor_ids[0], "重复的第五条行动。")
    assert "demo_error=action-waiting" in late_duplicate.headers["location"]
    assert len(_snapshot(client, session_id)["authoritative_actions"]) == 4


def test_pending_draft_blocks_an_investigator_who_had_not_submitted(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟", "周岚")
    first_actor, late_actor = actor_ids
    _start(client, session_id, keeper_id)
    _submit(client, session_id, first_actor, "我检查潮湿脚印。")
    draft = _prepare(client, session_id)
    before = _snapshot(client, session_id)

    late = _submit(client, session_id, late_actor, "我在 Keeper 审查后才提交。")
    assert "demo_error=action-waiting" in late.headers["location"]
    after = _snapshot(client, session_id)
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"])
    late_page = client.get(
        f"/app/sessions/{session_id}/investigator/{late_actor}"
    ).text
    assert "Keeper 正在审查本轮汇总" in late_page
    assert "Keeper 已基于当前已提交的队伍行动" in late_page
    assert draft["draft_text"] not in late_page
    assert "潮洞机械" not in late_page
    assert 'name="action_text"' not in late_page


def test_stale_peer_form_rebases_only_with_the_same_round_token(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(
        client,
        "林舟",
        "周岚",
        "沈砚",
    )
    first_actor, second_actor, third_actor = actor_ids
    _start(client, session_id, keeper_id)
    initial = _session(client, session_id)
    initial_version = initial.state_version
    round_token = build_fog_harbor_demo_round_token(initial)

    second_page = client.get(
        f"/app/sessions/{session_id}/investigator/{second_actor}"
    ).text
    assert f'name="expected_demo_round_token" value="{round_token}"' in second_page

    first = client.post(
        f"/app/sessions/{session_id}/investigator/{first_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": round_token,
            "action_text": "我先沿码头检查潮湿脚印。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in first.headers["location"]
    assert (
        build_fog_harbor_demo_round_token(_session(client, session_id))
        == round_token
    )

    missing_token = client.post(
        f"/app/sessions/{session_id}/investigator/{second_actor}/action",
        data={
            "expected_state_version": initial_version,
            "action_text": "我的页面较旧，且没有 round token。",
        },
        follow_redirects=False,
    )
    assert "demo_error=stale-state" in missing_token.headers["location"]

    wrong_token = client.post(
        f"/app/sessions/{session_id}/investigator/{third_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": "not-the-current-round-token",
            "action_text": "我的页面带了错误 token。",
        },
        follow_redirects=False,
    )
    assert "demo_error=stale-state" in wrong_token.headers["location"]

    second = client.post(
        f"/app/sessions/{session_id}/investigator/{second_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": round_token,
            "action_text": "我从旧页面询问码头工人，并核对目击时间。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in second.headers["location"]

    current_version = _snapshot(client, session_id)["state_version"]
    third = client.post(
        f"/app/sessions/{session_id}/investigator/{third_actor}/action",
        data={
            "expected_state_version": current_version,
            "action_text": "当前版本仍可在不带 token 时提交。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in third.headers["location"]
    assert (
        len(
            inspect_fog_harbor_demo_round(
                _session(client, session_id)
            ).source_actions
        )
        == 3
    )


def test_rule_check_requires_a_declaration_and_never_rolls_when_blocked(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟")
    actor_id = actor_ids[0]
    _start(client, session_id, keeper_id)
    initial = _session(client, session_id)

    page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}").text
    assert "请先提交本轮行动声明" in page
    assert (
        f'action="/app/sessions/{session_id}/investigator/{actor_id}/skill-check"'
        not in page
    )

    def unexpected_roll(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        raise AssertionError("blocked rule check must not consume a roll")

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=unexpected_roll
    )
    blocked = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/skill-check",
        data={
            "expected_state_version": initial.state_version,
            "expected_demo_round_token": build_fog_harbor_demo_round_token(initial),
            "skill_name": "图书馆使用",
            "dice_modifier": "normal",
        },
        follow_redirects=False,
    )

    assert "demo_error=rule-check-action-required" in blocked.headers["location"]
    after = _snapshot(client, session_id)
    assert after["state_version"] == initial.state_version
    assert after["authoritative_actions"] == []


def test_skill_check_receipt_persists_for_refresh_and_keeper_review(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟", "周岚")
    actor_id = actor_ids[0]
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actor_id, "我翻查旅店登记簿，寻找第三夜的缺页。")
    session_after_action = _session(client, session_id)
    before_receipt = _snapshot(client, session_id)
    round_token = build_fog_harbor_demo_round_token(session_after_action)
    _use_fixed_rolls(client, 24)

    response = _submit_rule_check(client, session_id, actor_id)

    assert "demo_result=rule-check-recorded" in response.headers["location"]
    snapshot = _snapshot(client, session_id)
    declaration, receipt = snapshot["authoritative_actions"]
    structured = receipt["structured_action"]
    assert declaration["structured_action"]["type"] == "free_text_action"
    assert structured["type"] == RULE_CHECK_RECEIPT_ACTION_TYPE
    assert structured["source_player_action_id"] == declaration["action_id"]
    assert structured["check_kind"] == "skill"
    assert structured["check_label"] == "图书馆使用"
    assert structured["target_value"] == 70
    assert structured["roll"]["total"] == 24
    assert structured["success"] is True
    assert structured["deterministic_rule_receipt"] is True
    assert structured["narrative_consequence_applied"] is False
    assert structured["keeper_review_required_for_consequence"] is True
    assert structured["fail_forward_required"] is False
    assert receipt["effects"] == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }
    assert receipt["applied_effects"] == []
    assert receipt["applied_beat_transitions"] == []
    for state_key in (
        "current_scene",
        "scenario",
        "progress_state",
        "canonical_state",
    ):
        assert snapshot[state_key] == before_receipt[state_key]
    before_character_state = dict(before_receipt["character_states"][actor_id])
    after_character_state = dict(snapshot["character_states"][actor_id])
    development_marks = after_character_state.pop("skill_development_marks")
    assert len(development_marks) == 1
    assert development_marks[0]["skill_name"] == "图书馆使用"
    assert development_marks[0]["marked_skill_value"] == 70
    assert development_marks[0]["source_check_id"] == receipt["action_id"]
    before_character_state.pop("skill_development_marks")
    before_character_state.pop("last_updated_at")
    after_character_state.pop("last_updated_at")
    assert after_character_state == before_character_state
    for other_actor_id, character_state in snapshot["character_states"].items():
        if other_actor_id != actor_id:
            assert character_state == before_receipt["character_states"][other_actor_id]
    batch = inspect_fog_harbor_demo_round(_session(client, session_id))
    assert batch.source_action_ids == (declaration["action_id"],)
    assert tuple(item.action_id for item in batch.rule_check_receipts) == (
        receipt["action_id"],
    )
    assert build_fog_harbor_demo_round_token(_session(client, session_id)) == round_token

    refreshed_page = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    assert "规则检定已记录" in refreshed_page
    assert "图书馆使用 24/70" in refreshed_page
    assert "叙事后果仍待 Keeper 审查" in refreshed_page
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "规则回执：" in keeper_page
    assert "图书馆使用 24/70" in keeper_page
    assert "叙事后果待审" in keeper_page

    before_duplicate = _snapshot(client, session_id)
    duplicate = _submit_rule_check(client, session_id, actor_id)
    assert "demo_error=rule-check-already-recorded" in duplicate.headers["location"]
    after_duplicate = _snapshot(client, session_id)
    assert after_duplicate["state_version"] == before_duplicate["state_version"]
    assert len(after_duplicate["authoritative_actions"]) == 2
    serialized = str(receipt)
    for forbidden in (
        "private_notes",
        "secret_state_refs",
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
    ):
        assert forbidden not in serialized


def test_failed_attribute_receipt_drives_fail_forward_draft_without_applying_clue(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟")
    actor_id = actor_ids[0]
    _start(client, session_id, keeper_id)
    _submit(client, session_id, actor_id, "我沿码头石阶追查潮湿脚印。")
    _use_fixed_rolls(client, 95)

    response = _submit_rule_check(
        client,
        session_id,
        actor_id,
        endpoint="attribute-check",
        field_name="attribute_name",
        field_value="education",
    )

    assert "demo_result=rule-check-recorded" in response.headers["location"]
    before_draft = _snapshot(client, session_id)
    receipt = before_draft["authoritative_actions"][-1]
    assert receipt["structured_action"]["check_kind"] == "attribute"
    assert receipt["structured_action"]["check_label"] == "教育"
    assert receipt["structured_action"]["success"] is False
    assert receipt["structured_action"]["fail_forward_required"] is True
    assert _clue(before_draft, "clue.fog_harbor_footprints")["status"] == "undiscovered"

    draft = _prepare(client, session_id)
    structured = draft["structured_action"]
    assert structured["rule_check_receipt_count"] == 1
    assert structured["failed_rule_check_count"] == 1
    assert structured["fail_forward_required"] is True
    assert structured["rule_check_receipts"] == [
        {
            "receipt_action_id": receipt["action_id"],
            "source_player_action_id": receipt["structured_action"][
                "source_player_action_id"
            ],
            "actor_id": actor_id,
            "check_kind": "attribute",
            "check_label": "教育",
            "target_value": 75,
            "roll_total": 95,
            "outcome": "failure",
            "success": False,
            "pushed": False,
            "fail_forward_required": True,
        }
    ]
    assert "核心线索仍按 fail-forward 原则通过替代路径推进" in draft["rationale_summary"]
    assert "fail-forward" not in draft["draft_text"]
    after_draft = _snapshot(client, session_id)
    assert _clue(after_draft, "clue.fog_harbor_footprints")["status"] == "undiscovered"
    assert after_draft["reviewed_actions"] == []


def test_peer_stale_round_token_survives_a_linked_rule_check_receipt(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟", "周岚")
    first_actor, second_actor = actor_ids
    _start(client, session_id, keeper_id)
    initial = _session(client, session_id)
    initial_version = initial.state_version
    round_token = build_fog_harbor_demo_round_token(initial)

    first = client.post(
        f"/app/sessions/{session_id}/investigator/{first_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": round_token,
            "action_text": "我核对潮湿脚印的鞋底纹路。",
        },
        follow_redirects=False,
    )
    assert "demo_result=action-submitted" in first.headers["location"]
    _use_fixed_rolls(client, 31)
    check = _submit_rule_check(client, session_id, first_actor)
    assert "demo_result=rule-check-recorded" in check.headers["location"]
    assert build_fog_harbor_demo_round_token(_session(client, session_id)) == round_token

    stale_peer = client.post(
        f"/app/sessions/{session_id}/investigator/{second_actor}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": round_token,
            "action_text": "我从预先打开的页面询问目击者。",
        },
        follow_redirects=False,
    )

    assert "demo_result=action-submitted" in stale_peer.headers["location"]
    batch = inspect_fog_harbor_demo_round(_session(client, session_id))
    assert batch.submitted_actor_ids == tuple(actor_ids)
    assert len(batch.source_actions) == 2
    assert len(batch.rule_check_receipts) == 1


def test_one_to_four_investigators_keep_declarations_and_rule_receipts_distinct(
    client: TestClient,
) -> None:
    for party_size in range(1, 5):
        names = tuple(f"检定组{party_size}-{index}" for index in range(1, party_size + 1))
        session_id, keeper_id, actor_ids = _create_session(client, *names)
        _start(client, session_id, keeper_id)
        _use_fixed_rolls(client, *([35] * party_size))

        for index, actor_id in enumerate(actor_ids):
            _submit(client, session_id, actor_id, f"我负责调查路径 {index + 1}。")
            if index % 2:
                result = _submit_rule_check(
                    client,
                    session_id,
                    actor_id,
                    endpoint="attribute-check",
                    field_name="attribute_name",
                    field_value="education",
                )
            else:
                result = _submit_rule_check(client, session_id, actor_id)
            assert "demo_result=rule-check-recorded" in result.headers["location"]

        batch = inspect_fog_harbor_demo_round(_session(client, session_id))
        assert len(batch.source_actions) == party_size
        assert len(batch.rule_check_receipts) == party_size
        assert batch.submitted_actor_ids == tuple(actor_ids)
        assert batch.waiting_actor_ids == ()
        draft = _prepare(client, session_id)
        assert draft["structured_action"]["party_action_count"] == party_size
        assert draft["structured_action"]["rule_check_receipt_count"] == party_size
        assert len(draft["structured_action"]["rule_check_receipts"]) == party_size


def test_stale_round_token_rejects_a_real_gameplay_state_change(
    client: TestClient,
) -> None:
    session_id, keeper_id, actor_ids = _create_session(client, "林舟", "周岚")
    _start(client, session_id, keeper_id)
    initial = _session(client, session_id)
    initial_version = initial.state_version
    round_token = build_fog_harbor_demo_round_token(initial)

    client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=keeper_id,
            starting_actor_id=actor_ids[0],
        ),
    )
    changed = _session(client, session_id)
    assert changed.state_version > initial_version
    assert build_fog_harbor_demo_round_token(changed) != round_token

    stale = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_ids[1]}/action",
        data={
            "expected_state_version": initial_version,
            "expected_demo_round_token": round_token,
            "action_text": "战斗状态变化后不能沿用旧页面。",
        },
        follow_redirects=False,
    )
    assert "demo_error=stale-state" in stale.headers["location"]
    assert (
        inspect_fog_harbor_demo_round(
            _session(client, session_id)
        ).source_actions
        == ()
    )


def test_seeded_one_to_four_investigator_self_play_completes_six_rounds(
    client: TestClient,
) -> None:
    round_actions = (
        "我在码头石阶核对潮湿脚印。",
        "我去旅店询问阿岚，并核对未寄出的短信。",
        "我把证言与第三夜账册缺页逐项核对。",
        "我检查钟锤下的新铜销、钢索与退潮刻度。",
        "我沿钢索找到潮洞，回应三短一长信号并救援林守潮。",
        "我核对受潮货签夹层、搬运日期与收货暗号。",
    )
    expected_clue_ids = (
        "clue.fog_harbor_footprints",
        "clue.fog_harbor_unsent_message",
        "clue.fog_harbor_missing_ledger_page",
        "clue.fog_harbor_tide_mechanism",
        "clue.fog_harbor_cave_signal",
        "clue.fog_harbor_smuggling_manifest",
    )

    for party_size in range(1, 5):
        names = tuple(f"P{party_size}-{index}" for index in range(1, party_size + 1))
        session_id, keeper_id, actor_ids = _create_session(client, *names)
        _start(client, session_id, keeper_id)

        for round_index, (action_seed, clue_id) in enumerate(
            zip(round_actions, expected_clue_ids, strict=True),
            start=1,
        ):
            active_actor_ids = (
                actor_ids[:-1]
                if party_size > 1 and round_index == 2
                else actor_ids
            )
            for actor_index, actor_id in enumerate(active_actor_ids, start=1):
                response = _submit(
                    client,
                    session_id,
                    actor_id,
                    f"{action_seed} 我负责第 {actor_index} 个角度。",
                )
                assert "demo_result=action-submitted" in response.headers["location"]

            draft = _prepare(client, session_id)
            assert draft["structured_action"]["demo_round"] == round_index
            assert draft["structured_action"]["source_actor_ids"] == active_actor_ids
            _approve(client, session_id, keeper_id, draft)

            snapshot = _snapshot(client, session_id)
            clue = _clue(snapshot, clue_id)
            assert clue["status"] == "shared_with_party"
            assert clue["discovered_by"] == active_actor_ids
            assert clue["owner_actor_ids"] == active_actor_ids

        final = _snapshot(client, session_id)
        assert len(final["reviewed_actions"]) == 6
        assert all(
            clue["status"] == "shared_with_party"
            for clue in final["scenario"]["clues"]
        )
        for actor_id in actor_ids:
            page = client.get(
                f"/app/sessions/{session_id}/investigator/{actor_id}"
            ).text
            assert 'name="action_text"' in page
        # Fresh application instances must recover the full table, not a cached turn.
        settings = client.app.state.settings
        with TestClient(create_app(settings)) as resumed:
            assert _snapshot(resumed, session_id) == final
            continued = _submit(resumed, session_id, actor_ids[0], "我确认获救者是否还有需要协助的事，再决定是否撤离。")
            assert "demo_result=action-submitted" in continued.headers["location"]
            _use_fixed_rolls(resumed, 20)
            checked = _submit_rule_check(resumed, session_id, actor_ids[0])
            assert "demo_error=" not in checked.headers["location"]
            state = _snapshot(resumed, session_id)
            source = inspect_fog_harbor_demo_round(_session(resumed, session_id)).source_actions[0]

        with TestClient(create_app(settings)) as resumed:
            assert _snapshot(resumed, session_id) == state
            keeper_card = _turn_card(
                resumed.get(f"/app/sessions/{session_id}/keeper").text
            )
            assert "调查员声明待裁定" in keeper_card
            assert "#keeper-manual-narration" in keeper_card
            assert "不必立即结案" in keeper_card
            assert "全部核心线索已公开" not in keeper_card
            assert "收束当前行动并准备待审草稿" not in keeper_card
            # An empty roller fails the test if the recovered receipt is rolled again.
            _use_fixed_rolls(resumed)
            duplicate = _submit_rule_check(resumed, session_id, actor_ids[0])
            assert "demo_error=rule-check-already-recorded" in duplicate.headers["location"]
            assert _snapshot(resumed, session_id) == state
            resolved = resumed.post(
                f"/app/sessions/{session_id}/keeper/narration",
                data={
                    "operator_id": keeper_id,
                    "expected_state_version": state["state_version"],
                    "narration_text": "获救者可以自行行走；调查员仍可以决定留下或撤离。",
                    "visibility_scope": "public",
                    f"resolve_player_action__{source.action_id}": "true",
                    "narration_confirmed": "true",
                },
            )
            assert resolved.status_code == 200, resolved.text
            assert _snapshot(resumed, session_id)["status"] == "active"
            assert 'name="action_text"' in resumed.get(
                f"/app/sessions/{session_id}/investigator/{actor_ids[0]}"
            ).text
            settled_card = _turn_card(
                resumed.get(f"/app/sessions/{session_id}/keeper").text
            )
            assert "继续自由行动" in settled_card
            assert "#keeper-manual-narration" in settled_card
            assert "调查员声明待裁定" not in settled_card
