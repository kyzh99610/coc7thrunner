from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.campaign_thread_continuation import (
    CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
    CAMPAIGN_THREAD_CONTINUATION_CHARACTER_SHEET_REFERENCE,
    CAMPAIGN_THREAD_CONTINUATION_RULE_REFERENCE,
)
from coc_runner.application.scenario_resolution import (
    collect_scenario_resolution_runtime_blockers,
)
from coc_runner.domain.models import ActionEffects, QueuedKPPrompt, SessionState
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID,
    SECRET_LOCATION_NOTE,
    SECRET_NPC_NOTE,
    SECRET_THREAD,
    SOURCE_ID,
    _follow_up,
    _resolve,
    _start_seeded_source,
)
from tests.test_keeper_supervised_returning_npc_reentry import _activate


PUBLIC_OBJECTIVE_ID = "objective.fog_harbor.question_alan"
PRIVATE_OBJECTIVE_ID = "objective.fog_harbor.connect_evidence"
PUBLIC_NOTE = "调查员决定在本案继续核对阿岚证言与潮湿脚印的时间关系。"


def _continuation_scenario(suffix: str) -> dict:
    scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    scenario["scenario_id"] = f"scenario.campaign_thread_{suffix}"
    scenario["title"] = f"前案续查 {suffix}"
    serialized = json.dumps(scenario, ensure_ascii=False)
    serialized = serialized.replace(
        "objective.fog_harbor.",
        f"objective.campaign_thread_{suffix}.",
    )
    return json.loads(serialized)


def _snapshot(client: TestClient, session_id: str) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _continue_thread(
    client: TestClient,
    snapshot: dict,
    *,
    source_session_id: str = SOURCE_ID,
    objective_id: str = PUBLIC_OBJECTIVE_ID,
    public_note: str | None = PUBLIC_NOTE,
    confirmed: bool = True,
    operator_id: str = KEEPER_ID,
    expected_state_version: int | None = None,
):
    payload = {
        "operator_id": operator_id,
        "expected_state_version": (
            snapshot["state_version"]
            if expected_state_version is None
            else expected_state_version
        ),
        "source_session_id": source_session_id,
        "source_objective_id": objective_id,
        "continuation_confirmed": confirmed,
    }
    if public_note is not None:
        payload["public_note"] = public_note
    return client.post(
        f"/sessions/{snapshot['session_id']}/keeper/campaign-threads/continue",
        json=payload,
    )


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_continues_latest_public_thread_without_mutating_world_or_character_sheet(
    client: TestClient,
    participant_count: int,
) -> None:
    source = _start_seeded_source(client, participant_count=participant_count)
    child = _follow_up(
        client,
        source,
        scenario=_continuation_scenario(f"public-{participant_count}"),
    )
    planned_page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert planned_page.status_code == 200
    assert "前案未解事项续接" in planned_page.text
    assert "等待会话开始" in planned_page.text

    active = _activate(client, child)
    before_canonical = json.dumps(
        active["canonical_state"], ensure_ascii=False, sort_keys=True
    )
    before_participants = json.dumps(
        active["participants"], ensure_ascii=False, sort_keys=True
    )
    before_scenario = json.dumps(active["scenario"], ensure_ascii=False, sort_keys=True)
    response = _continue_thread(client, active)

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["prompt"]["category"] == CAMPAIGN_THREAD_CONTINUATION_CATEGORY
    assert result["prompt"]["priority"] == "high"
    assert result["prompt"]["status"] == "pending"
    assert result["prompt"]["assigned_to"] == KEEPER_ID
    assert CAMPAIGN_THREAD_CONTINUATION_RULE_REFERENCE in result["prompt"]["notes"]
    assert (
        CAMPAIGN_THREAD_CONTINUATION_CHARACTER_SHEET_REFERENCE
        in result["prompt"]["notes"]
    )
    continuation = result["continuation"]
    assert continuation["source_session_id"] == SOURCE_ID
    assert continuation["source_objective_id"] == PUBLIC_OBJECTIVE_ID
    assert continuation["public_to_investigators"] is True
    assert continuation["public_note"] == PUBLIC_NOTE
    assert "COC7th核心规则书v1.2.1.pdf" in continuation["rules_reference"]
    assert "COC七版规则空白卡.xlsx" in continuation["character_sheet_reference"]
    assert result["authoritative_event"]["visibility_scope"] == "public"
    assert result["authoritative_event"]["structured_payload"] == {
        "control_type": "continue_campaign_thread",
        "prompt_id": result["prompt"]["prompt_id"],
        "public_note": PUBLIC_NOTE,
        "continuation_supervised_by_keeper": True,
        "scene_transitioned": False,
        "clue_revealed": False,
        "objective_completed": False,
    }

    after = _snapshot(client, child["session_id"])
    assert json.dumps(after["canonical_state"], ensure_ascii=False, sort_keys=True) == (
        before_canonical
    )
    assert json.dumps(after["participants"], ensure_ascii=False, sort_keys=True) == (
        before_participants
    )
    assert json.dumps(after["scenario"], ensure_ascii=False, sort_keys=True) == (
        before_scenario
    )
    action = next(
        item
        for item in after["authoritative_actions"]
        if item.get("structured_action", {}).get("control_type")
        == "continue_campaign_thread"
    )
    assert action["effects"] == ActionEffects().model_dump(mode="json")
    audit = next(
        item
        for item in reversed(after["audit_log"])
        if item.get("details", {}).get("control_type")
        == "continue_campaign_thread"
    )
    assert audit["details"]["canonical_state_mutated"] is False
    assert audit["details"]["character_state_mutated"] is False

    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert keeper_page.status_code == 200
    for expected in (
        "前案未解事项续接",
        "已经过 Keeper 明确续接",
        "本案正在追踪",
        "COC7th核心规则书v1.2.1.pdf",
        "COC七版规则空白卡.xlsx",
        "HP、SAN、MP、Luck、技能、状态、资产与随身物品不会被本操作修改",
    ):
        assert expected in keeper_page.text

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = client.get(
            f"/sessions/{child['session_id']}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        )
        assert state.status_code == 200
        payload = state.json()
        assert payload["keeper_campaign_world_memory_history"] == []
        assert payload["keeper_campaign_thread_continuations"] == []
        serialized = json.dumps(payload, ensure_ascii=False)
        assert PUBLIC_NOTE in serialized
        assert SECRET_NPC_NOTE not in serialized
        assert SECRET_LOCATION_NOTE not in serialized
        assert SECRET_THREAD not in serialized


def test_keeper_only_thread_stays_out_of_investigator_views_and_public_pages(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_continuation_scenario("private"),
    )
    active = _activate(client, child)
    response = _continue_thread(
        client,
        active,
        objective_id=PRIVATE_OBJECTIVE_ID,
        public_note=None,
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["continuation"]["public_to_investigators"] is False
    assert result["continuation"]["public_note"] is None
    assert result["authoritative_event"]["visibility_scope"] == "kp_only"
    assert SECRET_THREAD in result["continuation"]["thread_text"]

    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert SECRET_THREAD in keeper_page.text
    for response in (
        client.get(f"/app/sessions/{child['session_id']}"),
        client.get(
            f"/app/sessions/{child['session_id']}/investigator/investigator-1"
        ),
        client.get(f"/app/sessions/{child['session_id']}/recap"),
    ):
        assert response.status_code == 200
        assert SECRET_THREAD not in response.text
        assert PRIVATE_OBJECTIVE_ID not in response.text
    state = client.get(
        f"/sessions/{child['session_id']}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    )
    assert state.status_code == 200
    assert state.json()["keeper_campaign_thread_continuations"] == []
    serialized_state = json.dumps(state.json(), ensure_ascii=False)
    assert SECRET_THREAD not in serialized_state
    assert PRIVATE_OBJECTIVE_ID not in serialized_state


def test_invalid_continuation_attempts_fail_atomically_and_duplicate_is_rejected(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_continuation_scenario("atomic"),
    )
    active = _activate(client, child)
    before = _snapshot(client, child["session_id"])
    attempts = (
        _continue_thread(client, active, confirmed=False),
        _continue_thread(
            client,
            active,
            source_session_id="session-not-the-latest",
        ),
        _continue_thread(client, active, public_note=None),
        _continue_thread(
            client,
            active,
            objective_id=PRIVATE_OBJECTIVE_ID,
            public_note="不应公开的说明",
        ),
        _continue_thread(client, active, operator_id="investigator-1"),
        _continue_thread(
            client,
            active,
            expected_state_version=active["state_version"] - 1,
        ),
    )

    assert [response.status_code for response in attempts] == [400, 400, 400, 400, 403, 409]
    assert _snapshot(client, child["session_id"]) == before

    successful = _continue_thread(client, active)
    assert successful.status_code == 201
    after_success = _snapshot(client, child["session_id"])
    duplicate = _continue_thread(client, after_success)
    assert duplicate.status_code == 400
    assert _snapshot(client, child["session_id"]) == after_success


def test_open_continuation_rearchives_into_latest_handoff_and_only_latest_can_be_used(
    client: TestClient,
) -> None:
    source = _start_seeded_source(client)
    child = _follow_up(
        client,
        source,
        scenario=_continuation_scenario("second-session"),
    )
    active_child = _activate(client, child)
    continued = _continue_thread(client, active_child)
    assert continued.status_code == 201

    resolved_child = _resolve(client, child["session_id"])
    grandchild = _follow_up(
        client,
        resolved_child,
        scenario=_continuation_scenario("third-session"),
    )
    latest_memory = grandchild["campaign_world_memory_history"][-1]
    carried = [
        item
        for item in latest_memory["unresolved_threads"]
        if item["source_objective_id"] == PUBLIC_OBJECTIVE_ID
    ]
    assert latest_memory["source_session_id"] == child["session_id"]
    assert len(carried) == 1
    assert carried[0]["status"] == "active"
    assert carried[0]["public_to_investigators"] is True

    active_grandchild = _activate(client, grandchild)
    stale = _continue_thread(client, active_grandchild, source_session_id=SOURCE_ID)
    assert stale.status_code == 400
    latest = _continue_thread(
        client,
        active_grandchild,
        source_session_id=child["session_id"],
    )
    assert latest.status_code == 201, latest.text


@pytest.mark.parametrize("terminal_status", ["completed", "dismissed"])
def test_terminal_continuation_does_not_reappear_from_older_history(
    client: TestClient,
    terminal_status: str,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_continuation_scenario(f"terminal-{terminal_status}"),
    )
    active = _activate(client, child)
    continued = _continue_thread(client, active)
    assert continued.status_code == 201
    prompt_id = continued.json()["prompt"]["prompt_id"]
    terminal = client.post(
        f"/sessions/{child['session_id']}/keeper-prompts/{prompt_id}/status",
        json={"expected_state_version": client.app.state.session_service.repository.get(child['session_id']).state_version, "operator_id": KEEPER_ID, "status": terminal_status},
    )
    assert terminal.status_code == 200, terminal.text

    resolved = _resolve(client, child["session_id"])
    grandchild = _follow_up(
        client,
        resolved,
        scenario=_continuation_scenario(f"after-{terminal_status}"),
    )
    latest_memory = grandchild["campaign_world_memory_history"][-1]
    assert PUBLIC_OBJECTIVE_ID not in {
        item["source_objective_id"]
        for item in latest_memory["unresolved_threads"]
    }
    keeper_page = client.get(f"/app/sessions/{grandchild['session_id']}/keeper")
    assert keeper_page.status_code == 200
    assert PUBLIC_NOTE not in keeper_page.text
    active_grandchild = _activate(client, grandchild)
    rejected = _continue_thread(
        client,
        active_grandchild,
        source_session_id=child["session_id"],
    )
    assert rejected.status_code == 400


def test_campaign_prompt_exemption_requires_a_matching_continuation_record(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_continuation_scenario("blocker"),
    )
    active = _activate(client, child)
    continued = _continue_thread(client, active)
    assert continued.status_code == 201
    session = client.app.state.session_service.repository.get(child["session_id"])
    assert session is not None
    assert "active_keeper_prompt" not in collect_scenario_resolution_runtime_blockers(
        session
    )

    session.progress_state.queued_kp_prompts.append(
        QueuedKPPrompt(
            prompt_text="伪造类别不能绕过结案 blocker",
            category=CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
            assigned_to=KEEPER_ID,
        )
    )
    assert "active_keeper_prompt" in collect_scenario_resolution_runtime_blockers(
        session
    )


def test_keeper_web_form_continues_public_thread_and_legacy_state_defaults_empty(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_continuation_scenario("web-form"),
    )
    active = _activate(client, child)
    page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert page.status_code == 200
    for expected in (
        'action="/app/sessions/',
        "/keeper/campaign-threads/continue",
        'name="source_session_id"',
        'name="source_objective_id"',
        'name="continuation_confirmed"',
        "不会切换场景、解锁 gate、揭示线索、完成 objective 或修改人物卡",
    ):
        assert expected in page.text

    response = client.post(
        f"/app/sessions/{child['session_id']}/keeper/campaign-threads/continue",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(active["state_version"]),
            "source_session_id": SOURCE_ID,
            "source_objective_id": PUBLIC_OBJECTIVE_ID,
            "public_note": PUBLIC_NOTE,
            "continuation_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert "已将最新前案未解事项续接为本案 Keeper 追踪项" in response.text
    assert "本案正在追踪" in response.text

    payload = _snapshot(client, child["session_id"])
    payload.pop("campaign_thread_continuations")
    restored = SessionState.model_validate(payload)
    assert restored.campaign_thread_continuations == []
