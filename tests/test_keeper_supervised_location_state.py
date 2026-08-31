from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.location_state import (
    COC7_KEEPER_LOCATION_RULE_REFERENCE,
    COC7_KEEPER_LOCATION_SHEET_REFERENCE,
    LocationAccessState,
    LocationStateEffect,
)
from coc_runner.domain.models import (
    ActionEffects,
    ActorType,
    AuthoritativeActionSource,
    EffectContractOrigin,
    EventType,
    LanguagePreference,
    SessionState,
    SessionStatus,
    UpdateSessionLifecycleRequest,
    ViewerRole,
    VisibilityScope,
)
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID,
    SECRET_LOCATION_NOTE,
    SOURCE_ID,
    _follow_up,
    _resolve,
    _seed_resolved_world_state,
    _start_source,
)
from tests.test_keeper_supervised_returning_npc_reentry import (
    _returning_scenario,
)


OPEN_SCENE_ID = "scene.location.open"
HIDDEN_SCENE_ID = "scene.location.hidden"
OPEN_SCENE_TITLE = "潮湿票据室"
KEEPER_CONDITION = "东侧门锁被从内部换过，天花板夹层仍有新鲜擦痕。"
PUBLIC_SUMMARY = "票据室东门暂时受限，门框上能看见近期更换锁具的痕迹。"
ARCHIVED_SCENE_ID = "scene.fog_harbor_dock"
ARCHIVED_SCENE_TITLE = "雾港码头"
ARCHIVED_KEEPER_CONDITION = "码头西端栈桥已经塌陷，巡夜人仍封锁着旧吊机区域。"
ARCHIVED_PUBLIC_SUMMARY = "码头西端栈桥损坏，旧吊机周边暂时不能进入。"


def _scenario() -> dict:
    return make_scenario(
        start_scene_id=OPEN_SCENE_ID,
        scenes=[
            {
                "scene_id": OPEN_SCENE_ID,
                "title": OPEN_SCENE_TITLE,
                "summary": "潮气沿票据柜底部向外漫开。",
                "phase": "investigation",
                "revealed": True,
            },
            {
                "scene_id": HIDDEN_SCENE_ID,
                "title": "未公开机房",
                "summary": "这段描述不能被地点状态更新绕过 reveal。",
                "phase": "investigation",
                "visibility_scope": "kp_only",
                "revealed": False,
            },
        ],
    )


def _start_session(client: TestClient, *, participant_count: int = 2) -> dict:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_id": KEEPER_ID,
            "keeper_name": "地点连续性 Keeper",
            "scenario": _scenario(),
            "participants": [
                make_participant(f"investigator-{index}", f"调查员{index}")
                for index in range(1, participant_count + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=snapshot["state_version"],
        ),
    )
    return service.snapshot_session(session_id)


def _update(
    client: TestClient,
    snapshot: dict,
    *,
    scene_id: str = OPEN_SCENE_ID,
    access_state: str = LocationAccessState.RESTRICTED.value,
    keeper_condition: str = KEEPER_CONDITION,
    known: bool = False,
    public_summary: str | None = None,
    confirmed: bool = True,
    operator_id: str = KEEPER_ID,
    expected_state_version: int | None = None,
    campaign_source_session_id: str | None = None,
    campaign_confirmed: bool = False,
):
    payload = {
        "operator_id": operator_id,
        "expected_state_version": (
            expected_state_version
            if expected_state_version is not None
            else snapshot["state_version"]
        ),
        "access_state": access_state,
        "keeper_condition": keeper_condition,
        "known_to_investigators": known,
        "update_confirmed": confirmed,
        "campaign_reentry_confirmed": campaign_confirmed,
    }
    if public_summary is not None:
        payload["public_summary"] = public_summary
    if campaign_source_session_id is not None:
        payload["campaign_memory_source_session_id"] = campaign_source_session_id
    return client.post(
        f"/sessions/{snapshot['session_id']}/keeper/locations/{scene_id}/state",
        json=payload,
    )


def _state(client: TestClient, session_id: str) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _gameplay_invariants(snapshot: dict) -> dict:
    canonical = snapshot["canonical_state"]
    return {
        "current_scene": snapshot["current_scene"],
        "scenario_scenes": snapshot["scenario"]["scenes"],
        "scenario_clues": snapshot["scenario"]["clues"],
        "active_scene_id": canonical["active_scene_id"],
        "scene_runtime": canonical["scene_runtime"],
        "objective_runtime": canonical["objective_runtime"],
        "clue_runtime": canonical["clue_runtime"],
        "world_time_state": canonical["world_time_state"],
        "character_states": snapshot["character_states"],
    }


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_location_state_is_private_until_explicitly_published(
    client: TestClient,
    participant_count: int,
) -> None:
    started = _start_session(client, participant_count=participant_count)
    invariants = _gameplay_invariants(started)

    hidden_response = _update(client, started)

    assert hidden_response.status_code == 201, hidden_response.text
    hidden_result = hidden_response.json()
    assert hidden_result["location_state"]["keeper_condition"] == KEEPER_CONDITION
    assert hidden_result["location_state"]["rules_reference"] == (
        COC7_KEEPER_LOCATION_RULE_REFERENCE
    )
    assert hidden_result["location_state"]["character_sheet_reference"] == (
        COC7_KEEPER_LOCATION_SHEET_REFERENCE
    )
    assert hidden_result["authoritative_event"]["visibility_scope"] == "kp_only"
    hidden_snapshot = _state(client, started["session_id"])
    assert _gameplay_invariants(hidden_snapshot) == invariants

    keeper_view = client.get(
        f"/sessions/{started['session_id']}/state",
        params={"viewer_role": "keeper", "viewer_id": KEEPER_ID},
    ).json()
    assert keeper_view["keeper_location_states"][OPEN_SCENE_ID][
        "keeper_condition"
    ] == KEEPER_CONDITION
    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        investigator_view = client.get(
            f"/sessions/{started['session_id']}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        ).json()
        serialized = json.dumps(investigator_view, ensure_ascii=False)
        assert investigator_view["keeper_location_states"] == {}
        assert investigator_view["visible_location_states"] == []
        assert KEEPER_CONDITION not in serialized

    public_response = _update(
        client,
        hidden_snapshot,
        known=True,
        public_summary=PUBLIC_SUMMARY,
    )

    assert public_response.status_code == 201, public_response.text
    public_result = public_response.json()
    assert public_result["authoritative_event"]["visibility_scope"] == "public"
    public_payload = public_result["authoritative_event"]["structured_payload"]
    assert public_payload == {
        "control_type": "update_location_state",
        "scene_id": OPEN_SCENE_ID,
        "scene_title": OPEN_SCENE_TITLE,
        "access_state": "restricted",
        "known_to_investigators": True,
        "public_summary": PUBLIC_SUMMARY,
    }
    assert KEEPER_CONDITION not in json.dumps(public_payload, ensure_ascii=False)
    published = _state(client, started["session_id"])
    assert _gameplay_invariants(published) == invariants
    action = next(
        item
        for item in published["authoritative_actions"]
        if item["structured_action"].get("type")
        == "keeper_supervised_location_state_update"
        and item["structured_action"].get("known_to_investigators") is True
    )
    assert action["source_type"] == "manual_operator"
    assert action["visibility_scope"] == "kp_only"
    assert action["effect_contract_origin"] == "explicit"
    assert action["effects"]["location_state_effects"][0][
        "keeper_condition"
    ] == KEEPER_CONDITION

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        investigator_view = client.get(
            f"/sessions/{started['session_id']}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        ).json()
        assert investigator_view["visible_location_states"] == [
            {
                "scene_id": OPEN_SCENE_ID,
                "scene_title": OPEN_SCENE_TITLE,
                "access_state": "restricted",
                "public_summary": PUBLIC_SUMMARY,
                "updated_at": published["location_states"][OPEN_SCENE_ID]["updated_at"],
            }
        ]
        serialized = json.dumps(investigator_view, ensure_ascii=False)
        assert KEEPER_CONDITION not in serialized
        assert "campaign_source_session_id" not in serialized


def test_location_state_rejects_invalid_or_ambiguous_updates_atomically(
    client: TestClient,
) -> None:
    started = _start_session(client)
    before = json.dumps(started, ensure_ascii=False, sort_keys=True)
    attempts = (
        _update(client, started, operator_id="intruder"),
        _update(client, started, confirmed=False),
        _update(
            client,
            started,
            expected_state_version=started["state_version"] - 1,
        ),
        _update(client, started, scene_id="scene.missing"),
        _update(
            client,
            started,
            scene_id=HIDDEN_SCENE_ID,
            known=True,
            public_summary="不应绕过 reveal。",
        ),
    )
    assert [response.status_code for response in attempts] == [403, 400, 409, 404, 400]

    invalid_public = _update(
        client,
        started,
        known=False,
        public_summary="私密状态不能携带公开摘要。",
    )
    missing_public = _update(client, started, known=True)
    unmatched_campaign_confirmation = _update(
        client,
        started,
        campaign_confirmed=True,
    )
    assert [
        invalid_public.status_code,
        missing_public.status_code,
        unmatched_campaign_confirmation.status_code,
    ] == [422, 422, 422]
    assert json.dumps(
        _state(client, started["session_id"]),
        ensure_ascii=False,
        sort_keys=True,
    ) == before

    published = _update(
        client,
        started,
        known=True,
        public_summary=PUBLIC_SUMMARY,
    )
    assert published.status_code == 201
    after_public = _state(client, started["session_id"])
    after_public_serialized = json.dumps(
        after_public,
        ensure_ascii=False,
        sort_keys=True,
    )
    revoke = _update(
        client,
        after_public,
        known=False,
        public_summary=None,
    )
    unchanged = _update(
        client,
        after_public,
        known=True,
        public_summary=PUBLIC_SUMMARY,
    )
    assert [revoke.status_code, unchanged.status_code] == [400, 400]
    assert json.dumps(
        _state(client, started["session_id"]),
        ensure_ascii=False,
        sort_keys=True,
    ) == after_public_serialized


def test_location_state_html_is_keeper_operable_and_public_projection_is_xss_safe(
    client: TestClient,
) -> None:
    started = _start_session(client)
    keeper_page = client.get(f"/app/sessions/{started['session_id']}/keeper")

    assert keeper_page.status_code == 200
    for expected in (
        "地点状况与连续性",
        "确认地点状况",
        "COC7th核心规则书v1.2.1.pdf",
        "第 10 章",
        "COC七版规则空白卡.xlsx",
        "HP、SAN、MP、Luck、技能、状态、资产或随身物品",
        f"/keeper/locations/{OPEN_SCENE_ID}/state",
    ):
        assert expected in keeper_page.text

    malicious_condition = '<img src=x onerror="keeperSecret()">'
    malicious_public = '<script>alert("public")</script> 门口已有封条。'
    response = client.post(
        f"/app/sessions/{started['session_id']}/keeper/locations/{OPEN_SCENE_ID}/state",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(started["state_version"]),
            "access_state": "closed",
            "keeper_condition": malicious_condition,
            "known_to_investigators": "true",
            "public_summary": malicious_public,
            "update_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert "地点状况已由 Keeper 更新" in response.text
    assert malicious_condition not in response.text
    assert "&lt;img src=x onerror=" in response.text

    player_page = client.get(
        f"/app/sessions/{started['session_id']}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "已知地点状况" in player_page.text
    assert OPEN_SCENE_TITLE in player_page.text
    assert malicious_public not in player_page.text
    assert "&lt;script&gt;alert" in player_page.text
    assert malicious_condition not in player_page.text
    assert "keeperSecret" not in player_page.text
    assert "campaign_source_session_id" not in player_page.text
    assert "/keeper/locations/" not in player_page.text


def test_location_state_feeds_keeper_context_and_restore_rejects_title_tampering(
    client: TestClient,
) -> None:
    started = _start_session(client)
    recorded = _update(client, started)
    assert recorded.status_code == 201
    service = client.app.state.session_service
    session, keeper_view, _, _ = service.get_keeper_workspace(started["session_id"])
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=service.get_keeper_runtime_assistance(
            keeper_view=keeper_view
        ),
    )
    serialized_context = json.dumps(context_pack.model_dump(mode="json"), ensure_ascii=False)
    assert "当前地点状况" in serialized_context
    assert OPEN_SCENE_TITLE in serialized_context
    assert KEEPER_CONDITION in serialized_context

    tampered = _state(client, started["session_id"])
    tampered["location_states"][OPEN_SCENE_ID]["scene_title"] = "同 ID 的伪造地点"
    with pytest.raises(ValueError, match="location state titles must match"):
        SessionState.model_validate(tampered)


def test_latest_structured_location_memory_can_be_adopted_across_three_sessions(
    client: TestClient,
) -> None:
    source_id = _start_source(client)
    source_before = _state(client, source_id)
    recorded = _update(
        client,
        source_before,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
    )
    assert recorded.status_code == 201, recorded.text
    resolved = _resolve(client, source_id)
    source = _seed_resolved_world_state(client, resolved["session_id"])

    child = _follow_up(client, source, scenario=_returning_scenario(suffix="location-two"))
    memory = child["campaign_world_memory_history"][-1]
    archived = next(
        item
        for item in memory["location_memories"]
        if item["source_scene_id"] == ARCHIVED_SCENE_ID
    )
    assert archived["access_state"] == "closed"
    assert archived["keeper_condition"] == ARCHIVED_KEEPER_CONDITION
    assert archived["known_to_investigators"] is True
    assert archived["public_summary"] == ARCHIVED_PUBLIC_SUMMARY

    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(
        child["session_id"],
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=child["state_version"],
        ),
    )
    active_child = _state(client, child["session_id"])
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert keeper_page.status_code == 200
    assert "采用最新前案地点状况" in keeper_page.text
    assert ARCHIVED_KEEPER_CONDITION in keeper_page.text
    assert SECRET_LOCATION_NOTE in keeper_page.text

    invariants = _gameplay_invariants(active_child)
    before_tamper = json.dumps(active_child, ensure_ascii=False, sort_keys=True)
    tampered = _update(
        client,
        active_child,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition="篡改后的前案状况",
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
        campaign_source_session_id=SOURCE_ID,
        campaign_confirmed=True,
    )
    assert tampered.status_code == 400
    assert json.dumps(
        _state(client, child["session_id"]),
        ensure_ascii=False,
        sort_keys=True,
    ) == before_tamper
    adopted = _update(
        client,
        active_child,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
        campaign_source_session_id=SOURCE_ID,
        campaign_confirmed=True,
    )
    assert adopted.status_code == 201, adopted.text
    adopted_payload = adopted.json()
    assert adopted_payload["location_state"]["source"] == "campaign_memory"
    assert adopted_payload["location_state"]["campaign_source_session_id"] == SOURCE_ID
    assert adopted_payload["authoritative_event"]["structured_payload"] == {
        "control_type": "adopt_campaign_location_memory",
        "scene_id": ARCHIVED_SCENE_ID,
        "scene_title": ARCHIVED_SCENE_TITLE,
        "access_state": "closed",
        "known_to_investigators": True,
        "public_summary": ARCHIVED_PUBLIC_SUMMARY,
    }
    adopted_child = _state(client, child["session_id"])
    assert _gameplay_invariants(adopted_child) == invariants
    adopted_state = adopted_child["location_states"][ARCHIVED_SCENE_ID]
    serialized_state = json.dumps(adopted_state, ensure_ascii=False)
    assert SECRET_LOCATION_NOTE not in serialized_state
    assert "witness_interview_complete" not in serialized_state
    assert "entry_count" not in serialized_state
    assert "final_status" not in serialized_state

    resolved_child = _resolve(client, child["session_id"])
    child_source = _seed_resolved_world_state(client, resolved_child["session_id"])
    third = _follow_up(
        client,
        child_source,
        scenario=_returning_scenario(suffix="location-three"),
    )
    service.update_keeper_session_lifecycle(
        third["session_id"],
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=third["state_version"],
        ),
    )
    active_third = _state(client, third["session_id"])
    stale_source = _update(
        client,
        active_third,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
        campaign_source_session_id=SOURCE_ID,
        campaign_confirmed=True,
    )
    assert stale_source.status_code == 400
    assert _state(client, third["session_id"])["location_states"] == {}

    latest_source = _update(
        client,
        active_third,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
        campaign_source_session_id=child["session_id"],
        campaign_confirmed=True,
    )
    assert latest_source.status_code == 201, latest_source.text
    assert latest_source.json()["location_state"][
        "campaign_source_session_id"
    ] == child["session_id"]


def test_campaign_location_adoption_rejects_scene_title_collision(
    client: TestClient,
) -> None:
    source_id = _start_source(client)
    source_before = _state(client, source_id)
    recorded = _update(
        client,
        source_before,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
    )
    assert recorded.status_code == 201
    source = _seed_resolved_world_state(
        client,
        _resolve(client, source_id)["session_id"],
    )
    mismatched_scenario = _returning_scenario(suffix="location-collision")
    scene = next(
        item
        for item in mismatched_scenario["scenes"]
        if item["scene_id"] == ARCHIVED_SCENE_ID
    )
    scene["title"] = "同 ID 的另一处码头"
    child = _follow_up(client, source, scenario=mismatched_scenario)
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(
        child["session_id"],
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=child["state_version"],
        ),
    )
    active = _state(client, child["session_id"])
    before = json.dumps(active, ensure_ascii=False, sort_keys=True)

    response = _update(
        client,
        active,
        scene_id=ARCHIVED_SCENE_ID,
        access_state="closed",
        keeper_condition=ARCHIVED_KEEPER_CONDITION,
        known=True,
        public_summary=ARCHIVED_PUBLIC_SUMMARY,
        campaign_source_session_id=SOURCE_ID,
        campaign_confirmed=True,
    )

    assert response.status_code == 400
    assert json.dumps(
        _state(client, child["session_id"]),
        ensure_ascii=False,
        sort_keys=True,
    ) == before
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert "采用最新前案地点状况" not in keeper_page.text


def test_legacy_session_without_location_states_restores_empty(
    client: TestClient,
) -> None:
    payload = _start_session(client)
    payload.pop("location_states")

    restored = SessionState.model_validate(payload)

    assert restored.location_states == {}


def test_reviewed_draft_cannot_apply_location_state_effect(
    client: TestClient,
) -> None:
    started = _start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(started["session_id"])
    assert session is not None
    before = session.model_dump_json()
    current_time = datetime.now(timezone.utc)
    effect = LocationStateEffect(
        scene_id=OPEN_SCENE_ID,
        scene_title=OPEN_SCENE_TITLE,
        access_state=LocationAccessState.OPEN,
        keeper_condition="AI 不得直接写入这段世界状态。",
        known_to_investigators=False,
        updated_by_operator_id=KEEPER_ID,
    )
    action = service._build_authoritative_action(
        source_type=AuthoritativeActionSource.REVIEWED_DRAFT,
        actor_id=KEEPER_ID,
        actor_type=ActorType.KEEPER,
        visibility_scope=VisibilityScope.KP_ONLY,
        visible_to=[],
        text="不应应用",
        structured_action={"type": "keeper_supervised_location_state_update"},
        effects=ActionEffects(location_state_effects=[effect]),
        effect_contract_origin=EffectContractOrigin.EXPLICIT,
        rules_grounding=None,
        language_preference=LanguagePreference.ZH_CN,
        created_at=current_time,
    )

    with pytest.raises(
        ValueError,
        match="location_state_mutation_requires_keeper_supervised_control",
    ):
        service._apply_authoritative_action(
            session=session,
            authoritative_action=action,
            event_type=EventType.REVIEWED_ACTION,
            language=LanguagePreference.ZH_CN,
            current_time=current_time,
        )

    assert session.model_dump_json() == before
