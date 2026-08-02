from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import (
    build_fog_harbor_demo_round_token,
    inspect_fog_harbor_demo_round,
)
from coc_runner.domain.models import SessionState, StartCombatContextRequest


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


def _prepare(client: TestClient, session_id: str) -> dict[str, Any]:
    response = _post(
        client,
        f"/app/sessions/{session_id}/keeper/demo-turn-draft",
        session_id=session_id,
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
    assert "所有调查员均已提交" in keeper_page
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
    assert draft["draft_text"].startswith("本轮由 2 名调查员协同行动。")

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


def test_seeded_one_to_four_investigator_self_play_completes_three_rounds(
    client: TestClient,
) -> None:
    round_actions = (
        "我在码头石阶核对潮湿脚印。",
        "我去旅店询问阿岚，并核对未寄出的短信。",
        "我把证言与第三夜账册缺页逐项核对。",
    )
    expected_clue_ids = (
        "clue.fog_harbor_footprints",
        "clue.fog_harbor_unsent_message",
        "clue.fog_harbor_missing_ledger_page",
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
        assert len(final["reviewed_actions"]) == 3
        assert all(
            clue["status"] == "shared_with_party"
            for clue in final["scenario"]["clues"]
        )
        for actor_id in actor_ids:
            page = client.get(
                f"/app/sessions/{session_id}/investigator/{actor_id}"
            ).text
            assert "本段 demo 已完成" in page
            assert 'name="action_text"' not in page
