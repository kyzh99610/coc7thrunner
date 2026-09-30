from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import (
    CampaignNpcMemory,
    KeeperInvestigatorSceneRequest,
    KeeperNpcStateRequest,
)
from coc_runner.domain.scenario_runtime import campaign_npc_known_actor_ids
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID, SOURCE_ID, _start_source, _resolve, _follow_up,
)
from tests.test_keeper_supervised_npc_registration import _register
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


NPC_NAME = "旧电台值班员"
MOTIVE = "他想找回失踪同事留下的录音。"
FEAR = "担心调查员发现他毁掉了值班簿。"


def _snapshot(client: TestClient, session_id: str) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _source(client: TestClient, count: int = 2, *, hidden: bool = False) -> tuple[dict, str]:
    _start_source(client, participant_count=count)
    service = client.app.state.session_service
    initial = _snapshot(client, SOURCE_ID)
    if count > 1:
        service.move_keeper_investigators(
            SOURCE_ID,
            KeeperInvestigatorSceneRequest(
                operator_id=KEEPER_ID, expected_state_version=initial["state_version"],
                actor_ids=["investigator-1"], target_scene_id="scene.fog_harbor_inn",
                reason="一人先去旅店核对值班记录", transition_confirmed=True,
                keeper_override_confirmed=True,
            ),
        )
    split = _snapshot(client, SOURCE_ID)
    result = _register(
        client, SOURCE_ID, expected_state_version=split["state_version"],
        operator_id=KEEPER_ID, introduce_now=not hidden, introduction_confirmed=not hidden,
    )
    assert result.status_code == 200, result.text
    registered = _snapshot(client, SOURCE_ID)
    npc_id = next(npc["npc_id"] for npc in registered["scenario"]["npcs"] if npc["name"] == NPC_NAME)
    return _resolve(client, SOURCE_ID), npc_id


def _recall(client: TestClient, snapshot: dict, npc_id: str, **overrides):
    data = {
        "operator_id": KEEPER_ID,
        "expected_state_version": str(snapshot["state_version"]),
        "source_session_id": SOURCE_ID, "recall_confirmed": "true",
    }
    data.update(overrides)
    return client.post(
        f"/app/sessions/{snapshot['session_id']}/keeper/npcs/{npc_id}/recall", data=data,
    )


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_keeper_brings_improvised_npc_back_without_auto_placement_or_broadening_knowledge(
    client: TestClient, count: int,
) -> None:
    source, npc_id = _source(client, count)
    child = _follow_up(client, source)
    memory = next(
        npc for npc in child["campaign_world_memory_history"][-1]["npc_memories"]
        if npc["source_npc_id"] == npc_id
    )
    known_ids = [f"investigator-{index}" for index in range(2 if count > 1 else 1, count + 1)]
    assert memory["known_to_actor_ids"] == known_ids
    assert memory["keeper_npc_definition"]["keeper_notes"] == [f"动机：{MOTIVE}", f"顾虑：{FEAR}"]
    assert npc_id not in child["canonical_state"]["npc_runtime"]
    assert 'type="submit">带回前案人物' not in client.get(f"/app/sessions/{child['session_id']}/keeper").text
    child = _activate(client, child)
    keeper = client.get(f"/app/sessions/{child['session_id']}/keeper")
    assert "带回前案人物" in keeper.text
    assert "原知情调查员" in keeper.text
    for actor_id in known_ids:
        participant = next(actor for actor in child["participants"] if actor["actor_id"] == actor_id)
        assert participant["display_name"] in keeper.text.split("原知情调查员：", 1)[1].split("</li>", 1)[0]
    assert "不自动登场" in keeper.text
    before_source = _snapshot(client, SOURCE_ID)
    result = _recall(client, child, npc_id)
    assert result.status_code == 200, result.text
    after = _snapshot(client, child["session_id"])
    assert _snapshot(client, SOURCE_ID) == before_source
    assert after["state_version"] == child["state_version"] + 1
    assert after["current_scene"] == child["current_scene"]
    runtime = after["canonical_state"]["npc_runtime"][npc_id]
    assert runtime["present_in_scene"] is False
    assert runtime["active_scene_id"] is None
    assert runtime["stance"] == "戒备"
    assert runtime["visibility_scope"] == ("public" if count == 1 else "shared_subset")
    if count > 1:
        assert runtime["visible_to"] == known_ids
    definition = next(npc for npc in after["scenario"]["npcs"] if npc["npc_id"] == npc_id)
    assert definition["keeper_notes"] == memory["keeper_npc_definition"]["keeper_notes"]
    assert after["timeline"][-1]["visibility_scope"] == "kp_only"
    for index in range(1, count + 1):
        payload = _investigator_state(client, child["session_id"], f"investigator-{index}")
        serialized = json.dumps(payload, ensure_ascii=False)
        assert (NPC_NAME in serialized) is (f"investigator-{index}" in known_ids)
        assert MOTIVE not in serialized
        assert FEAR not in serialized
        assert "keeper_npc_definition" not in serialized
        assert payload["keeper_campaign_world_memory_history"] == []
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, child["session_id"])["canonical_state"]["npc_runtime"][npc_id] == runtime
        if count > 1:
            assert NPC_NAME not in json.dumps(_investigator_state(restarted, child["session_id"], "investigator-1"), ensure_ascii=False)
    stale = _recall(client, child, npc_id)
    duplicate = _recall(client, after, npc_id)
    assert stale.status_code == 409
    assert duplicate.status_code == 400
    assert _snapshot(client, child["session_id"]) == after


def test_hidden_recalled_npc_stays_private_until_keeper_introduces_it(client: TestClient) -> None:
    source, npc_id = _source(client, hidden=True)
    child = _activate(client, _follow_up(client, source, scenario=_returning_scenario(suffix="hidden-second")))
    result = _recall(client, child, npc_id)
    assert result.status_code == 200, result.text
    after = _snapshot(client, child["session_id"])
    assert after["canonical_state"]["npc_runtime"][npc_id]["known_to_investigators"] is False
    for actor_id in ("investigator-1", "investigator-2"):
        assert NPC_NAME not in json.dumps(_investigator_state(client, child["session_id"], actor_id), ensure_ascii=False)
    response = client.app.state.session_service.update_keeper_npc_state(
        child["session_id"], npc_id,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID, expected_state_version=after["state_version"],
            stance="谨慎合作", known_to_investigators=True, present_in_current_scene=True,
            public_note="值班员在本案再次与调查员碰面。", update_confirmed=True,
        ),
    )
    assert response.npc_state.present_in_scene is True
    for actor_id in ("investigator-1", "investigator-2"):
        assert NPC_NAME in json.dumps(_investigator_state(client, child["session_id"], actor_id), ensure_ascii=False)
    second_source = _resolve(client, child["session_id"])
    third = _activate(client, _follow_up(client, second_source, scenario=_returning_scenario(suffix="third")))
    before = _snapshot(client, third["session_id"])
    stale_memory = _recall(client, third, npc_id)
    assert stale_memory.status_code == 400
    assert "最新一场前案交接" in stale_memory.text
    assert _snapshot(client, third["session_id"]) == before
    latest = _recall(client, third, npc_id, source_session_id=child["session_id"])
    assert latest.status_code == 200, latest.text
    assert _snapshot(client, third["session_id"])["canonical_state"]["npc_runtime"][npc_id]["stance"] == "谨慎合作"


@pytest.mark.parametrize("overrides", [
    {"recall_confirmed": "false"}, {"operator_id": "investigator-1"},
    {"source_session_id": "session-unrelated"},
])
def test_recall_refuses_unconfirmed_unauthorized_or_unrelated_source_without_mutation(
    client: TestClient, overrides: dict,
) -> None:
    source, npc_id = _source(client)
    child = _activate(client, _follow_up(client, source))
    response = _recall(client, child, npc_id, **overrides)
    assert response.status_code in {400, 403}
    assert _snapshot(client, child["session_id"]) == child


def test_recall_refuses_wounded_npc_instead_of_restoring_full_health(client: TestClient) -> None:
    source, npc_id = _source(client)
    service = client.app.state.session_service
    session = service.repository.get(SOURCE_ID)
    assert session is not None and session.canonical_state is not None
    version = session.state_version
    runtime = session.canonical_state.npc_runtime[npc_id]
    runtime.combat_capable = True
    runtime.max_hit_points = 10
    runtime.current_hit_points = 3
    runtime.combat_status = NpcCombatStatus.WOUNDED
    session.state_version += 1
    service.repository.save(session, reason="test_archived_injury", expected_version=version)
    child = _activate(client, _follow_up(client, _snapshot(client, SOURCE_ID)))
    response = _recall(client, child, npc_id)
    assert response.status_code == 400
    assert "战斗遗留" in response.text
    assert _snapshot(client, child["session_id"]) == child


def test_archived_knowledge_maps_only_by_actor_id_not_matching_name() -> None:
    memory = CampaignNpcMemory(
        source_npc_id="npc.keeper-original", name=NPC_NAME, final_stance="戒备",
        known_to_investigators=True, known_to_actor_ids=["original-investigator"],
    )
    assert campaign_npc_known_actor_ids(memory, ["different-investigator"]) == []
    assert campaign_npc_known_actor_ids(memory, ["original-investigator", "new-investigator"]) == ["original-investigator"]
    old = CampaignNpcMemory(source_npc_id="npc.old", name="旧归档", final_stance="中立")
    assert "known_to_actor_ids" not in old.model_dump(mode="json")
    assert "keeper_npc_definition" not in old.model_dump(mode="json")
    with pytest.raises(ValidationError):
        CampaignNpcMemory(source_npc_id="npc.invalid", name="坏归档", final_stance="中立", known_to_investigators=True, known_to_actor_ids=[])


def test_existing_returning_npc_adoption_preserves_archived_subset(client: TestClient) -> None:
    _start_source(client, participant_count=2)
    service = client.app.state.session_service
    source = service.repository.get(SOURCE_ID)
    assert source is not None and source.canonical_state is not None
    version = source.state_version
    npc_id = "npc.fog_harbor.alan"
    runtime = source.canonical_state.npc_runtime[npc_id]
    runtime.known_to_investigators = True
    runtime.visibility_scope = CanonicalVisibilityScope.SHARED_SUBSET
    runtime.visible_to = ["investigator-2"]
    runtime.stance = "谨慎合作"
    source.progress_state.npc_attitudes[npc_id] = "谨慎合作"
    source.state_version += 1
    service.repository.save(source, reason="test_subset_baseline", expected_version=version)
    resolved = _resolve(client, SOURCE_ID)
    child = _activate(client, _follow_up(client, resolved, scenario=_returning_scenario()))
    result = service.update_keeper_npc_state(
        child["session_id"], npc_id,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID, expected_state_version=child["state_version"],
            stance="谨慎合作", known_to_investigators=True, present_in_current_scene=False,
            public_note="仍由认识阿岚的调查员掌握前案关系。", update_confirmed=True,
            campaign_memory_source_session_id=SOURCE_ID, campaign_reentry_confirmed=True,
        ),
    )
    assert result.npc_state.visible_to == ["investigator-2"]
    assert "阿岚" not in json.dumps(_investigator_state(client, child["session_id"], "investigator-1"), ensure_ascii=False)
    assert "阿岚" in json.dumps(_investigator_state(client, child["session_id"], "investigator-2"), ensure_ascii=False)


def test_recall_rejects_name_collision_without_overwriting_current_npc(client: TestClient) -> None:
    source, npc_id = _source(client)
    child = _activate(client, _follow_up(client, source))
    registered = _register(
        client, child["session_id"], expected_state_version=child["state_version"],
        operator_id=KEEPER_ID,
    )
    assert registered.status_code == 200, registered.text
    before = _snapshot(client, child["session_id"])
    rejected = _recall(client, before, npc_id)
    assert rejected.status_code == 400
    assert "同 ID 或同名" in rejected.text
    assert _snapshot(client, child["session_id"]) == before


def test_private_offstage_definition_survives_another_handoff(client: TestClient) -> None:
    source, npc_id = _source(client, hidden=True)
    second = _activate(client, _follow_up(client, source, scenario=_returning_scenario(suffix="quiet")))
    assert _recall(client, second, npc_id).status_code == 200
    third = _activate(client, _follow_up(client, _resolve(client, second["session_id"])))
    latest = next(npc for npc in third["campaign_world_memory_history"][-1]["npc_memories"] if npc["source_npc_id"] == npc_id)
    assert latest["known_to_actor_ids"] == []
    assert latest["keeper_npc_definition"]["keeper_notes"] == [f"动机：{MOTIVE}", f"顾虑：{FEAR}"]
    assert _recall(client, third, npc_id, source_session_id=second["session_id"]).status_code == 200
    for actor_id in ("investigator-1", "investigator-2"):
        assert NPC_NAME not in json.dumps(_investigator_state(client, third["session_id"], actor_id), ensure_ascii=False)


def test_network_roles_cannot_recall_npc_or_read_archived_secrets(client: TestClient) -> None:
    source, npc_id = _source(client)
    child = _activate(client, _follow_up(client, source))
    access = client.app.state.session_role_access
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{child['session_id']}/join")
        joined = player.post(
            f"/app/sessions/{child['session_id']}/join",
            data={"code": access.code_for(child["session_id"], "investigator-1")},
            headers={"origin": LOCAL_ORIGIN}, follow_redirects=False,
        )
        assert joined.status_code == 303
        denied = _recall(player, child, npc_id)
        assert denied.status_code == 403
        assert _snapshot(client, child["session_id"]) == child
        assert player.get(f"/app/sessions/{child['session_id']}/keeper").status_code == 403
        assert _recall(client, child, npc_id).status_code == 200
        payload = player.get(f"/app/sessions/{child['session_id']}/investigator/investigator-1")
        assert payload.status_code == 200
        assert NPC_NAME not in payload.text
        assert MOTIVE not in payload.text
        assert FEAR not in payload.text


def test_missing_archive_definition_fails_closed_without_guessing(client: TestClient) -> None:
    source, npc_id = _source(client)
    child = _activate(client, _follow_up(client, source))
    service = client.app.state.session_service
    session = service.repository.get(child["session_id"])
    assert session is not None
    version = session.state_version
    memory = next(npc for npc in session.campaign_world_memory_history[-1].npc_memories if npc.source_npc_id == npc_id)
    memory.keeper_npc_definition = None
    memory.known_to_actor_ids = None
    session.state_version += 1
    service.repository.save(session, reason="test_legacy_archive", expected_version=version)
    before = _snapshot(client, child["session_id"])
    response = _recall(client, before, npc_id)
    assert response.status_code == 400
    assert "缺少完整" in response.text
    assert _snapshot(client, child["session_id"]) == before


def test_latest_incomplete_memory_does_not_offer_an_older_importable_definition() -> None:
    from coc_runner.api.routes.web_app import _render_keeper_campaign_npc_reentry

    npc_id = "npc.keeper-radio"
    older = CampaignNpcMemory(
        source_npc_id=npc_id, name=NPC_NAME, final_stance="谨慎合作",
        known_to_actor_ids=[],
        keeper_npc_definition={"npc_id": npc_id, "name": NPC_NAME},
    )
    latest = older.model_copy(deep=True)
    latest.keeper_npc_definition = None
    snapshot = {
        "session_id": "session-third", "status": "active", "state_version": 1,
        "participants": [], "scenario": {"npcs": []},
        "campaign_world_memory_history": [
            {"source_session_id": "session-first", "npc_memories": [older.model_dump(mode="json")]},
            {"source_session_id": "session-second", "npc_memories": [latest.model_dump(mode="json")]},
        ],
    }
    assert _render_keeper_campaign_npc_reentry(snapshot) == ""
