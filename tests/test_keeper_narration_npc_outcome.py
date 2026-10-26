from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.ai_provider_contracts import AiModelTurnRequest, AiTableRole
from coc_runner.application.ai_provider_envelope import AiProviderRequestEnvelopeBuilder
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.ai_visible_summary_builder import AiVisibleSummaryBuilder, AiVisibleSummaryBuildRequest
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActionEffects, KeeperClueRevealRequest, KeeperNarrationRequest,
    KeeperInvestigatorSceneRequest, KeeperSceneFocusRequest,
    KPDraftRequest, NpcStateEffect, PlayerActionRequest, ReviewDraftRequest, SessionState,
)
from coc_runner.domain.narration_npc_outcome import NARRATION_NPC_OUTCOME_KEY, is_initial_local_npc_introduction
from coc_runner.main import create_app
from tests.test_keeper_scenario_beat_outcomes import CLUES, RESCUE
from tests.test_keeper_supervised_scenario_resolution import _start_session


NPC = "npc.fog_harbor.lin"
RESULT = "已脱险，疲惫但愿意配合_结果见证"


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _setup(client: TestClient, evidence: bool = False) -> str:
    response = client.post("/app/setup", data={
        "keeper_name": "NPC 结果 KP", "scenario_template": "fog_harbor_bells",
        **{f"investigator_{i}_name": name for i, name in enumerate(("林舟", "周岚", "许墨", "唐霁"), 1)},
    }, follow_redirects=False)
    assert response.status_code == 303
    sid = response.headers["location"].removeprefix("/app/sessions/")
    _start_session(client, sid, _state(client, sid).keeper_id)
    if evidence:
        for clue in CLUES[:5]:
            state = _state(client, sid)
            client.app.state.session_service.reveal_keeper_clue(sid, f"clue.fog_harbor_{clue}", KeeperClueRevealRequest(
                operator_id=state.keeper_id, expected_state_version=state.state_version, reveal_confirmed=True,
            ))
    return sid


def _narrate(client: TestClient, sid: str, **changes: object) -> Response:
    state = _state(client, sid)
    return client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "narration_text": "调查员用绳索接应林守潮，Keeper 确认他已离开困境。",
        "visibility_scope": "public", "narration_confirmed": True,
        "npc_outcome": {"npc_id": NPC, "stance": RESULT, "present_in_current_scene": True, "update_confirmed": True},
        **changes,
    })


def _player_view(client: TestClient, sid: str, actor: str) -> dict:
    result = client.get(f"/sessions/{sid}/state", params={"viewer_id": actor, "viewer_role": "investigator"})
    assert result.status_code == 200
    return result.json()


def test_rescue_and_npc_result_are_one_saved_action_and_survive_restart(client: TestClient) -> None:
    sid = _setup(client, evidence=True)
    before = _state(client, sid)
    response = _narrate(client, sid, confirmed_beat_id=RESCUE, beat_outcome_confirmed=True)
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert RESCUE in after.progress_state.completed_beats
    runtime = after.canonical_state.npc_runtime[NPC]
    assert runtime.stance == RESULT and runtime.present_in_scene and runtime.known_to_investigators
    assert runtime.active_scene_id == after.current_scene.scene_id
    assert after.progress_state.npc_attitudes[NPC] == RESULT
    assert after.character_states == before.character_states
    assert after.npc_conversations == before.npc_conversations
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    for participant in after.participants:
        view = _player_view(client, sid, participant.actor_id)
        assert RESULT in json.dumps(view, ensure_ascii=False)
        assert NARRATION_NPC_OUTCOME_KEY not in json.dumps(view)
    saved = after.model_dump(mode="json")
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _state(restarted, sid).model_dump(mode="json") == saved
        assert _state(restarted, sid).canonical_state.npc_runtime[NPC].stance == RESULT


@pytest.mark.parametrize("scope,recipients", [
    ("public", ["investigator-1", "investigator-2", "investigator-3", "investigator-4"]),
    ("shared_subset", ["investigator-1", "investigator-2"]),
    ("investigator_private", ["investigator-1"]),
    ("kp_only", []),
])
def test_npc_introduction_follows_narration_audience(client: TestClient, scope: str, recipients: list[str]) -> None:
    sid = _setup(client)
    args = {"visibility_scope": scope}
    if scope == "shared_subset":
        args["recipient_actor_ids"] = recipients
    if scope == "investigator_private":
        args["recipient_actor_id"] = recipients[0]
    response = _narrate(client, sid, **args)
    assert response.status_code == 201, response.text
    state = _state(client, sid)
    assert state.canonical_state.npc_runtime[NPC].stance == RESULT
    for actor in state.participants:
        view = _player_view(client, sid, actor.actor_id)
        projection = next((npc for npc in view["canonical_projection"]["npcs"] if npc["npc_id"] == NPC), None)
        assert bool(projection) is (actor.actor_id in recipients)
        assert (RESULT in json.dumps(view, ensure_ascii=False)) is (actor.actor_id in recipients)


def test_private_update_cannot_silently_rewrite_publicly_known_npc(client: TestClient) -> None:
    sid = _setup(client)
    assert _narrate(client, sid).status_code == 201
    before = _state(client, sid).model_dump(mode="json")
    private = _narrate(client, sid, visibility_scope="investigator_private", recipient_actor_id="investigator-1")
    assert private.status_code == 400
    assert _state(client, sid).model_dump(mode="json") == before
    assert _narrate(client, sid, visibility_scope="kp_only").status_code == 400
    assert _state(client, sid).model_dump(mode="json") == before


@pytest.mark.parametrize("changes,status", [
    ({"operator_id": "intruder"}, 403),
    ({"expected_state_version": 1}, 409),
    ({"narration_confirmed": False}, 400),
    ({"npc_outcome": {"npc_id": NPC, "stance": RESULT, "present_in_current_scene": True, "update_confirmed": False}}, 400),
    ({"npc_outcome": {"npc_id": "npc.missing", "stance": RESULT, "present_in_current_scene": True, "update_confirmed": True}}, 404),
    ({"npc_outcome": {"npc_id": NPC, "stance": "  ", "present_in_current_scene": True, "update_confirmed": True}}, 422),
    ({"npc_outcome": {"npc_id": NPC, "stance": RESULT, "present_in_current_scene": True, "update_confirmed": True, "current_hit_points": 99}}, 422),
    ({"confirmed_beat_id": RESCUE, "beat_outcome_confirmed": True}, 400),
])
def test_invalid_submission_changes_neither_narration_nor_npc(client: TestClient, changes: dict, status: int) -> None:
    sid = _setup(client)
    before = _state(client, sid).model_dump(mode="json")
    response = _narrate(client, sid, **changes)
    assert response.status_code == status, response.text
    assert _state(client, sid).model_dump(mode="json") == before


def test_ordinary_text_still_cannot_infer_npc_state(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    response = _narrate(client, sid, npc_outcome=None)
    assert response.status_code == 201
    assert _state(client, sid).canonical_state.npc_runtime == before.canonical_state.npc_runtime


def test_manual_api_cannot_forge_narration_npc_receipt(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    response = client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": before.keeper_id, "actor_id": before.keeper_id,
        "expected_state_version": before.state_version, "action_text": "伪造结果",
        "structured_action": {"type": "keeper_narration", NARRATION_NPC_OUTCOME_KEY: True},
    })
    assert response.status_code == 400
    assert _state(client, sid) == before


def test_rollback_revokes_introduction_state_and_context(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    assert _narrate(client, sid).status_code == 201
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = _state(client, sid)
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert restored.progress_state.npc_attitudes == before.progress_state.npc_attitudes
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(sid, role=AiTableRole.PLAYER, actor_id="investigator-1")
    assert RESULT not in context.to_stable_json()


def test_scoped_current_npc_state_reaches_context_summary_and_envelope(client: TestClient) -> None:
    sid = _setup(client)
    assert _narrate(client, sid, visibility_scope="shared_subset", recipient_actor_ids=["investigator-1", "investigator-2"]).status_code == 201
    builder = AiTurnContextBuilder(client.app.state.session_service)
    for actor in _state(client, sid).participants:
        context = builder.build_context(sid, role=AiTableRole.PLAYER, actor_id=actor.actor_id)
        allowed = actor.actor_id in {"investigator-1", "investigator-2"}
        assert (RESULT in context.to_stable_json()) is allowed
        summary = AiVisibleSummaryBuilder().build(AiVisibleSummaryBuildRequest(context=context))
        assert summary.is_valid, summary.errors
        assert (RESULT in summary.summary.summary_text) is allowed
        envelope = AiProviderRequestEnvelopeBuilder().build(
            context=context, request=AiModelTurnRequest.from_context(context), provider_family="local_http",
        )
        assert (RESULT in json.dumps(envelope.to_payload(), ensure_ascii=False)) is allowed


def test_web_form_requires_confirmation_and_redirect_refresh_is_read_only(client: TestClient) -> None:
    sid = _setup(client)
    state = _state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "随叙事同步 NPC 结果" in page and 'name="npc_outcome_confirmed"' in page
    form = {"operator_id": state.keeper_id, "expected_state_version": state.state_version,
            "narration_text": "救援完成。", "visibility_scope": "public", "narration_confirmed": "true",
            "npc_outcome_id": NPC, "npc_outcome_stance": RESULT, "npc_outcome_present": "true"}
    assert client.post(f"/app/sessions/{sid}/keeper/narration", data=form).status_code == 400
    assert _state(client, sid) == state
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data={**form, "npc_outcome_confirmed": "true"}, follow_redirects=False)
    assert response.status_code == 303
    saved = _state(client, sid).model_dump(mode="json")
    assert RESULT in client.get(response.headers["location"]).text
    assert _state(client, sid).model_dump(mode="json") == saved
    assert client.post(f"/app/sessions/{sid}/keeper/narration", data={**form, "npc_outcome_confirmed": "true"}).status_code == 409
    assert _state(client, sid).model_dump(mode="json") == saved


def test_failed_save_rolls_back_narration_beat_and_npc_together(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client, evidence=True)
    before = _state(client, sid).model_dump(mode="json")

    def reject(*args: object, **kwargs: object) -> None:
        raise ConflictError("injected save conflict")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", reject)
    assert _narrate(client, sid, confirmed_beat_id=RESCUE, beat_outcome_confirmed=True).status_code == 409
    assert _state(client, sid).model_dump(mode="json") == before


def test_two_tabs_can_save_narration_and_npc_only_once(client: TestClient) -> None:
    sid = _setup(client)
    before = _state(client, sid)
    request = KeeperNarrationRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        narration_text="两名调查员接应林守潮离开水线。", visibility_scope="public", narration_confirmed=True,
        npc_outcome={"npc_id": NPC, "stance": RESULT, "present_in_current_scene": True, "update_confirmed": True},
    )

    def save(_: int) -> str:
        try:
            client.app.state.session_service.record_keeper_narration(sid, request)
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == ["conflict", "saved"]
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert after.canonical_state.npc_runtime[NPC].stance == RESULT


def test_ai_draft_cannot_forge_keeper_npc_sync_even_when_approved(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="候选：林守潮已脱险。", expected_state_version=_state(client, sid).state_version,
        structured_action={"type": "keeper_narration", NARRATION_NPC_OUTCOME_KEY: True},
        effects=ActionEffects(npc_state_effects=[NpcStateEffect(
            npc_id=NPC, stance=RESULT, known_to_investigators=True, present_in_current_scene=True,
        )]),
    ))
    before = _state(client, sid)
    with pytest.raises(ValueError, match="npc_state_mutation_requires_keeper_supervised_control"):
        service.review_draft_action(sid, before.draft_actions[-1].draft_id, ReviewDraftRequest(
            reviewer_id=before.keeper_id, expected_state_version=before.state_version, decision="approve",
        ))
    assert _state(client, sid) == before


def test_npc_sync_resolves_selected_player_action_but_does_not_bypass_another(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    sources = [service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, expected_state_version=_state(client, sid).state_version, action_text="我协助接应林守潮。",
    )).authoritative_action.action_id for actor in ("investigator-1", "investigator-2")]
    before = _state(client, sid)
    assert _narrate(client, sid, source_player_action_ids=sources[:1]).status_code == 409
    assert _state(client, sid) == before
    assert _narrate(client, sid, source_player_action_ids=sources).status_code == 201
    assert not inspect_player_turn(_state(client, sid)).source_actions
    assert _state(client, sid).canonical_state.npc_runtime[NPC].stance == RESULT


def test_initial_introduction_preserves_local_and_remote_pending_actions(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = _state(client, sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version,
        actor_ids=["investigator-1", "investigator-2"], target_scene_id="scene.fog_harbor_inn",
        reason="两人到旅店核对邮递记录，其他人分头调查。", transition_confirmed=True,
    ))
    state = _state(client, sid)
    service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version,
        actor_id="investigator-1", focus_confirmed=True,
    ))
    for actor in ("investigator-1", "investigator-2", "investigator-4"):
        service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actor, expected_state_version=_state(client, sid).state_version,
            action_text="我在自己的地点继续调查，等待 Keeper 裁定。",
        ))
    before = _state(client, sid)
    pending = [a.action_id for a in inspect_player_turn(before).source_actions]
    text = "柜员阿岚迎向旅店的两人，仍保持戒备，等待说明来意。_本组介绍"
    response = _narrate(client, sid, narration_text=text,
        visibility_scope="shared_subset", recipient_actor_ids=["investigator-1", "investigator-2"],
        npc_outcome={"npc_id": "npc.fog_harbor.alan", "stance": "guarded",
                     "present_in_current_scene": True, "update_confirmed": True})
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert [a.action_id for a in inspect_player_turn(after).source_actions] == pending
    assert after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes
    assert after.current_scene == before.current_scene
    assert after.scenario == before.scenario
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    npc = after.canonical_state.npc_runtime["npc.fog_harbor.alan"]
    assert npc.active_scene_id == "scene.fog_harbor_inn" and npc.stance == "guarded"
    assert npc.visible_to == ["investigator-1", "investigator-2"]
    for actor in after.participants:
        projection = _player_view(client, sid, actor.actor_id)
        assert (text in json.dumps(projection, ensure_ascii=False)) is (actor.actor_id in npc.visible_to)
    saved = after.model_dump(mode="json")
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _state(restarted, sid).model_dump(mode="json") == saved


@pytest.mark.parametrize("stance,present", [("已脱险", True), ("trapped_but_alert", False)])
def test_pending_actions_still_block_substantive_npc_results(
    client: TestClient, stance: str, present: bool,
) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", expected_state_version=_state(client, sid).state_version,
        action_text="我向被困者确认情况，尚未完成救援。",
    ))
    before = _state(client, sid)
    response = _narrate(client, sid, npc_outcome={
        "npc_id": NPC, "stance": stance, "present_in_current_scene": present, "update_confirmed": True,
    })
    assert response.status_code == 409
    assert _state(client, sid) == before


def test_initial_introduction_does_not_bypass_pending_review(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        expected_state_version=_state(client, sid).state_version,
        draft_text="待审的柜员回答，不应被介绍操作当作已批准结果。",
    ))
    before = _state(client, sid)
    response = _narrate(client, sid, npc_outcome={
        "npc_id": NPC, "stance": "trapped_but_alert",
        "present_in_current_scene": True, "update_confirmed": True,
    })
    assert response.status_code == 409 and "pending_draft" in response.text
    assert _state(client, sid) == before


def test_initial_introduction_exception_cannot_move_or_rewrite_an_npc(client: TestClient) -> None:
    from coc_runner.domain.models import KeeperNarrationNpcOutcome, VisibilityScope

    sid = _setup(client)
    state = _state(client, sid)
    outcome = KeeperNarrationNpcOutcome(
        npc_id=NPC, stance="trapped_but_alert", present_in_current_scene=True, update_confirmed=True,
    )
    assert is_initial_local_npc_introduction(state, outcome, VisibilityScope.PUBLIC, [])
    for changes in ({"update_confirmed": False}, {"stance": "已脱险"}, {"present_in_current_scene": False}):
        assert not is_initial_local_npc_introduction(
            state, outcome.model_copy(update=changes), VisibilityScope.PUBLIC, [],
        )
    assert not is_initial_local_npc_introduction(state, outcome, VisibilityScope.KP_ONLY, [])
    assert not is_initial_local_npc_introduction(state, outcome, VisibilityScope.SHARED_SUBSET, [])
    for changes in (
        {"known_to_investigators": True}, {"active_scene_id": "scene.fog_harbor_inn"},
        {"visible_to": ["investigator-1"]},
    ):
        changed = state.model_copy(deep=True)
        npc = changed.canonical_state.npc_runtime[NPC]
        changed.canonical_state.npc_runtime[NPC] = npc.model_copy(update=changes)
        assert not is_initial_local_npc_introduction(changed, outcome, VisibilityScope.PUBLIC, [])
    remote = state.model_copy(deep=True)
    remote.investigator_scenes["investigator-4"] = state.current_scene.model_copy(
        update={"scene_id": "scene.fog_harbor_inn"},
    )
    assert not is_initial_local_npc_introduction(remote, outcome, VisibilityScope.PUBLIC, [])
    assert not is_initial_local_npc_introduction(
        remote, outcome, VisibilityScope.SHARED_SUBSET, ["investigator-4"],
    )
    assert is_initial_local_npc_introduction(
        remote, outcome, VisibilityScope.SHARED_SUBSET, ["investigator-1", "investigator-2"],
    )


def test_late_rescue_sync_keeps_time_and_override_private(client: TestClient) -> None:
    from tests.test_keeper_scenario_pressure import _advance, _initialize, _start, scenario_pressure

    sid = _setup(client, evidence=True)
    keeper = _state(client, sid).keeper_id
    _initialize(client, sid, keeper)
    assert _start(client, sid, keeper).status_code == 201
    _advance(client, sid, keeper, 181)
    before = _state(client, sid)
    args = {"confirmed_beat_id": RESCUE, "beat_outcome_confirmed": True}
    assert _narrate(client, sid, **args).status_code == 409
    assert _state(client, sid) == before
    assert _narrate(client, sid, **args, beat_outcome_override_confirmed=True,
                    beat_outcome_override_reason="PRIVATE_LATE_RESCUE_改走备用水路").status_code == 201
    after = _state(client, sid)
    assert scenario_pressure(after).outcome_timing == "late"
    assert after.canonical_state.npc_runtime[NPC].stance == RESULT
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    for participant in after.participants:
        text = json.dumps(_player_view(client, sid, participant.actor_id), ensure_ascii=False)
        assert RESULT in text and "PRIVATE_LATE_RESCUE" not in text
