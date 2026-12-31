from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.domain.models import ReviewDraftRequest, ViewerRole
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from tests.helpers import FOG_HARBOR_STEPS
from tests.test_fog_harbor_multi_investigator_round import _clue, _create_session, _prepare, _start, _submit
from tests.test_keeper_supervised_scenario_resolution import _play_round


def test_ledger_evidence_unlocks_tower_without_moving_party(client: TestClient) -> None:
    session_id, keeper_id, (investigator_id,) = _create_session(client, "林舟")
    _start(client, session_id, keeper_id)
    for action in (
        "我检查码头脚印。",
        "我去旅店询问阿岚并核对未寄出的短信。",
    ):
        _play_round(
            client,
            session_id=session_id,
            keeper_id=keeper_id,
            investigator_id=investigator_id,
            action_text=action,
        )
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    assert before["current_scene"]["scene_id"] == "scene.fog_harbor_inn"
    _submit(client, session_id, investigator_id, "我留在旅店核对账册缺页和复写纸压痕。")
    for decision in ("reject", "approve"):
        draft = _prepare(client, session_id)
        assert draft["effects"]["scene_transitions"] == []
        assert service.snapshot_session(session_id)["current_scene"] == before["current_scene"]
        service.review_draft_action(session_id, draft["draft_id"], ReviewDraftRequest(
            reviewer_id=keeper_id, decision=decision,
            expected_state_version=service.snapshot_session(session_id)["state_version"]))
        snapshot = service.snapshot_session(session_id)
        assert snapshot["current_scene"] == before["current_scene"]
        for field in ("active_scene_id", "current_location_ref"):
            assert snapshot["canonical_state"][field] == before["canonical_state"][field]
        for scene_id, runtime in before["canonical_state"]["scene_runtime"].items():
            for field in ("entry_count", "last_entered_at", "last_exited_at"):
                assert snapshot["canonical_state"]["scene_runtime"][scene_id][field] == runtime[field]
        assert snapshot["canonical_state"]["world_time_state"]["scene_transition_count"] == (
            before["canonical_state"]["world_time_state"]["scene_transition_count"]
        )
        assert _clue(snapshot, "clue.fog_harbor_missing_ledger_page")["discovered_by"] == (
            [] if decision == "reject" else [investigator_id]
        )
        revealed = snapshot["progress_state"]["revealed_scene_refs"]
        assert ("scene.fog_harbor_tower_mechanism" in revealed) == (decision == "approve")
    view = service.get_session_view(
        session_id, viewer_id=investigator_id, viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert view.current_scene.scene_id == "scene.fog_harbor_inn"
    _play_round(
        client, session_id=session_id, keeper_id=keeper_id,
        investigator_id=investigator_id,
        action_text="我离开旅店前往钟楼，检查钟锤下的新铜销与钢索。",
    )
    assert service.snapshot_session(session_id)["current_scene"]["scene_id"] == (
        "scene.fog_harbor_tower_mechanism"
    )


def test_fog_harbor_scenario_is_structured_for_fail_forward_play() -> None:
    scenario = build_fog_harbor_bells_scenario()

    assert scenario.scenario_id == "scenario.fog_harbor_bells"
    assert scenario.title == "雾港钟声"
    assert scenario.start_scene_id == "scene.fog_harbor_dock"
    assert len(scenario.scenes) == 5
    assert len(scenario.npcs) == 5
    combat_npc = next(
        npc for npc in scenario.npcs if npc.npc_id == "npc.fog_harbor.he"
    )
    assert combat_npc.name == "贺凛"
    assert combat_npc.combat_profile is not None
    assert combat_npc.combat_profile.max_hit_points == 12
    assert {clue.clue_id for clue in scenario.clues} == set(
        FOG_HARBOR_STEPS
    )
    assert [beat.beat_id for beat in scenario.beats] == [
        "beat.fog_harbor_arrival",
        "beat.fog_harbor_witness",
        "beat.fog_harbor_contradiction",
        "beat.fog_harbor_tower_mechanism",
        "beat.fog_harbor_rescue",
        "beat.fog_harbor_smuggling_evidence",
    ]
    assert len(scenario.conclusions) == 4
    assert all(clue.core_clue_flag for clue in scenario.clues)
    assert all(clue.alternate_paths and clue.fail_forward_text for clue in scenario.clues)
    assert all(clue.visibility_scope.value == "kp_only" for clue in scenario.clues)
