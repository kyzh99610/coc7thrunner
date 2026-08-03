from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.dice import D100Roll, RollOutcome
from coc_runner.domain.models import (
    KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE,
    KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE,
    InvestigatorSanCheckRequest,
    KeeperSanCheckPromptRequest,
)


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _create_active_session(
    client: TestClient,
    *,
    group: str = "san-aftermath-supervised",
) -> tuple[str, str, list[str]]:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "理智后续 Keeper",
            "playtest_group": group,
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": "林舟",
            "investigator_2_name": "顾晴",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    initial = _snapshot(client, session_id)
    keeper_id = str(initial["keeper_id"])
    actor_ids = [str(item["actor_id"]) for item in initial["participants"]]
    started = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={
            "operator_id": keeper_id,
            "target_status": "active",
            "expected_state_version": initial["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_result=lifecycle-updated" in started.headers["location"]
    return session_id, keeper_id, actor_ids


def _fixed_failed_roll(
    target: int,
    *,
    seed: int | None = None,
    bonus_dice: int = 0,
    penalty_dice: int = 0,
) -> D100Roll:
    return D100Roll(
        seed=seed,
        unit_die=8,
        tens_dice=[8],
        selected_tens=8,
        total=88,
        target=target,
        bonus_dice=bonus_dice,
        penalty_dice=penalty_dice,
        outcome=RollOutcome.FAILURE,
    )


def _queue_aftermath(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    session_id: str,
    keeper_id: str,
    actor_id: str,
    *,
    source_label: str = "雾中不自然的海钟回声",
) -> str:
    monkeypatch.setattr(session_service_module, "roll_d100", _fixed_failed_roll)
    monkeypatch.setattr(
        session_service_module,
        "_roll_san_loss_value",
        lambda expression: 5,
    )
    service = client.app.state.session_service
    before_prompt = _snapshot(client, session_id)
    prompt = service.request_investigator_san_check(
        session_id,
        KeeperSanCheckPromptRequest(
            operator_id=keeper_id,
            target_actor_id=actor_id,
            source_label=source_label,
            success_loss="1",
            failure_loss="1d6",
            expected_state_version=before_prompt["state_version"],
        ),
    )
    before_check = _snapshot(client, session_id)
    service.perform_investigator_san_check(
        session_id,
        InvestigatorSanCheckRequest(
            actor_id=actor_id,
            san_check_prompt_action_id=prompt.san_check_prompt_action_id,
            expected_state_version=before_check["state_version"],
        ),
    )
    snapshot = _snapshot(client, session_id)
    aftermath = next(
        item
        for item in snapshot["progress_state"]["queued_kp_prompts"]
        if item.get("category") == "san_aftermath"
        and item.get("san_actor_id") == actor_id
    )
    return str(aftermath["prompt_id"])


def _resolve(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    prompt_id: str,
    *,
    expected_state_version: int | None = None,
    label: str = "偏执警觉",
    duration_rounds: int = 3,
) -> Any:
    version = expected_state_version or int(_snapshot(client, session_id)["state_version"])
    return client.post(
        f"/app/sessions/{session_id}/keeper/san-aftermath/{prompt_id}/resolve",
        data={
            "operator_id": keeper_id,
            "expected_state_version": version,
            "aftermath_label": label,
            "duration_rounds": duration_rounds,
        },
        follow_redirects=False,
    )


def test_main_keeper_workspace_resolves_san_aftermath_without_auto_manifestation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, actor_ids = _create_active_session(client)
    actor_id, peer_id = actor_ids
    prompt_id = _queue_aftermath(
        client,
        monkeypatch,
        session_id,
        keeper_id,
        actor_id,
    )
    before = _snapshot(client, session_id)
    assert before["character_states"][actor_id]["temporary_conditions"] == []

    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "Keeper 人工裁定" in keeper_html
    assert "理智后续" in keeper_html
    assert "雾中不自然的海钟回声" in keeper_html
    assert "采用：" in keeper_html
    assert "确认人工裁定" in keeper_html
    assert "前往人工裁定" in keeper_html
    assert "系统不会随机决定疯狂表现" in keeper_html
    assert "旧版处理区" not in keeper_html
    assert "旧版提示处理区" not in keeper_html

    resolved = _resolve(client, session_id, keeper_id, prompt_id)
    assert resolved.status_code == 303
    assert "demo_result=san-aftermath-resolved" in resolved.headers["location"]
    assert "token" not in resolved.headers["location"].lower()
    after = _snapshot(client, session_id)
    condition = "理智后续：偏执警觉（3 回合）"
    assert after["character_states"][actor_id]["temporary_conditions"] == [condition]
    assert after["character_states"][peer_id]["temporary_conditions"] == []

    resolutions = [
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE
    ]
    assert len(resolutions) == 1
    resolution = resolutions[0]
    assert resolution["source_type"] == "manual_operator"
    assert resolution["actor_type"] == "keeper"
    assert resolution["visibility_scope"] == "investigator_private"
    assert resolution["visible_to"] == [actor_id]
    assert resolution["structured_action"]["san_aftermath_prompt_id"] == prompt_id
    assert resolution["structured_action"]["randomized_manifestation"] is False
    assert resolution["effects"]["status_effects"][0][
        "add_temporary_conditions"
    ] == [condition]

    actor_html = client.get(
        f"/app/sessions/{session_id}/investigator/{actor_id}"
    ).text
    peer_html = client.get(
        f"/app/sessions/{session_id}/investigator/{peer_id}"
    ).text
    assert condition in actor_html
    assert condition not in peer_html
    assert "偏执警觉" not in peer_html
    assert condition in client.get(f"/app/sessions/{session_id}/keeper").text


def test_stale_or_repeated_resolution_never_duplicates_condition(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, (actor_id, _) = _create_active_session(client)
    prompt_id = _queue_aftermath(
        client,
        monkeypatch,
        session_id,
        keeper_id,
        actor_id,
    )
    shared_version = int(_snapshot(client, session_id)["state_version"])
    first = _resolve(
        client,
        session_id,
        keeper_id,
        prompt_id,
        expected_state_version=shared_version,
    )
    assert "demo_result=san-aftermath-resolved" in first.headers["location"]
    stale = _resolve(
        client,
        session_id,
        keeper_id,
        prompt_id,
        expected_state_version=shared_version,
    )
    assert "demo_error=stale-state" in stale.headers["location"]
    snapshot = _snapshot(client, session_id)
    assert snapshot["character_states"][actor_id]["temporary_conditions"] == [
        "理智后续：偏执警觉（3 回合）"
    ]
    assert sum(
        action["structured_action"].get("type")
        == KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE
        for action in snapshot["authoritative_actions"]
    ) == 1


def test_keeper_can_end_san_aftermath_once_and_actor_state_recovers(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, (actor_id, _) = _create_active_session(client)
    prompt_id = _queue_aftermath(
        client,
        monkeypatch,
        session_id,
        keeper_id,
        actor_id,
    )
    _resolve(client, session_id, keeper_id, prompt_id)
    current = _snapshot(client, session_id)
    resolution = next(
        action
        for action in current["authoritative_actions"]
        if action["structured_action"].get("type")
        == KEEPER_SAN_AFTERMATH_RESOLUTION_ACTION_TYPE
    )
    resolution_id = str(resolution["action_id"])

    cleared = client.post(
        f"/app/sessions/{session_id}/keeper/san-aftermath/{resolution_id}/clear",
        data={
            "operator_id": keeper_id,
            "expected_state_version": current["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_result=san-aftermath-cleared" in cleared.headers["location"]
    after = _snapshot(client, session_id)
    assert after["character_states"][actor_id]["temporary_conditions"] == []
    clear_actions = [
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == KEEPER_SAN_AFTERMATH_CLEAR_ACTION_TYPE
    ]
    assert len(clear_actions) == 1
    assert clear_actions[0]["structured_action"]["resolution_action_id"] == resolution_id

    duplicate = client.post(
        f"/app/sessions/{session_id}/keeper/san-aftermath/{resolution_id}/clear",
        data={
            "operator_id": keeper_id,
            "expected_state_version": after["state_version"],
        },
        follow_redirects=False,
    )
    assert "demo_error=san-aftermath-already-cleared" in duplicate.headers["location"]
    final = _snapshot(client, session_id)
    assert final["state_version"] == after["state_version"]
    assert final["character_states"][actor_id]["temporary_conditions"] == []


def test_wrong_keeper_cross_session_and_invalid_duration_fail_closed(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_id, first_keeper, (first_actor, _) = _create_active_session(
        client,
        group="san-aftermath-first",
    )
    second_id, second_keeper, _ = _create_active_session(
        client,
        group="san-aftermath-second",
    )
    prompt_id = _queue_aftermath(
        client,
        monkeypatch,
        first_id,
        first_keeper,
        first_actor,
    )
    before = _snapshot(client, first_id)
    wrong_keeper = _resolve(client, first_id, first_actor, prompt_id)
    assert "demo_error=operation-rejected" in wrong_keeper.headers["location"]
    assert _snapshot(client, first_id)["state_version"] == before["state_version"]

    invalid_duration = _resolve(
        client,
        first_id,
        first_keeper,
        prompt_id,
        duration_rounds=101,
    )
    assert "demo_error=san-aftermath-invalid" in invalid_duration.headers["location"]
    assert _snapshot(client, first_id)["state_version"] == before["state_version"]

    cross_session = client.post(
        f"/app/sessions/{second_id}/keeper/san-aftermath/{prompt_id}/resolve",
        data={
            "operator_id": second_keeper,
            "expected_state_version": _snapshot(client, second_id)["state_version"],
            "aftermath_label": "不应生效",
            "duration_rounds": 2,
        },
        follow_redirects=False,
    )
    assert "demo_error=san-aftermath-not-found" in cross_session.headers["location"]
    assert _snapshot(client, second_id)["character_states"]["investigator-1"][
        "temporary_conditions"
    ] == []


def test_missing_page_version_does_not_resolve_or_clear_aftermath(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, keeper_id, (actor_id, _) = _create_active_session(client)
    prompt_id = _queue_aftermath(
        client,
        monkeypatch,
        session_id,
        keeper_id,
        actor_id,
    )
    before = _snapshot(client, session_id)
    response = client.post(
        f"/app/sessions/{session_id}/keeper/san-aftermath/{prompt_id}/resolve",
        data={
            "operator_id": keeper_id,
            "aftermath_label": "短暂失措",
            "duration_rounds": 2,
        },
        follow_redirects=False,
    )
    assert "demo_error=stale-state" in response.headers["location"]
    after = _snapshot(client, session_id)
    assert after["state_version"] == before["state_version"]
    assert after["character_states"][actor_id]["temporary_conditions"] == []
