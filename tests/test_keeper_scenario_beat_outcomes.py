from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import (
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    KeeperClueRevealRequest,
    KPDraftRequest,
    PlayerActionRequest,
    ReviewDraftRequest,
    UpdateNPCAttitudeConsequence,
    VisibilityScope,
)
from coc_runner.domain.scenario_beat_outcome import (
    KEEPER_CONFIRMED_BEAT_KEY,
    action_confirms_beat,
    keeper_confirmed_beat_ids,
)
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_keeper_supervised_scenario_resolution import _create_session, _start_session


RESCUE = "beat.fog_harbor_rescue"
CLUES = (
    "footprints", "unsent_message", "missing_ledger_page", "tide_mechanism",
    "cave_signal", "smuggling_manifest",
)


def _setup(client: TestClient, count: int = 5) -> tuple[str, str, str]:
    sid, keeper, investigator = _create_session(client)
    _start_session(client, sid, keeper)
    service = client.app.state.session_service
    for clue in CLUES[:count]:
        service.reveal_keeper_clue(sid, f"clue.fog_harbor_{clue}", KeeperClueRevealRequest(
            operator_id=keeper, expected_state_version=service.repository.get(sid).state_version,
            reveal_confirmed=True,
        ))
    return sid, keeper, investigator


def _confirm(client: TestClient, sid: str, keeper: str, **changes: object) -> Response:
    body = {
        "operator_id": keeper,
        "expected_state_version": client.app.state.session_service.repository.get(sid).state_version,
        "narration_text": "调查员放下安全绳并接应林守潮越过水线；Keeper 确认救援已完成。",
        "visibility_scope": "public", "narration_confirmed": True,
        "confirmed_beat_id": RESCUE, "beat_outcome_confirmed": True,
        **changes,
    }
    return client.post(f"/sessions/{sid}/keeper/narration", json=body)


def test_signal_and_ordinary_narration_do_not_rescue_or_teleport_npc(client: TestClient) -> None:
    sid, keeper, _ = _setup(client, count=6)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    npc = before.canonical_state.npc_runtime["npc.fog_harbor.lin"].model_dump()
    assert RESCUE not in before.progress_state.completed_beats
    assert "beat.fog_harbor_smuggling_evidence" not in before.progress_state.completed_beats
    assert npc["stance"] != "rescued_and_cooperative"
    response = _confirm(client, sid, keeper, confirmed_beat_id=None, beat_outcome_confirmed=False)
    assert response.status_code == 201
    after = service.repository.get(sid)
    assert RESCUE not in after.progress_state.completed_beats
    assert after.canonical_state.npc_runtime["npc.fog_harbor.lin"].model_dump() == npc


def test_explicit_keeper_outcome_completes_once_and_restores_after_restart(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client, count=6)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    npc = before.canonical_state.npc_runtime["npc.fog_harbor.lin"].model_dump()
    result = _confirm(client, sid, keeper)
    assert result.status_code == 201, result.text
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert RESCUE in after.progress_state.completed_beats
    assert "beat.fog_harbor_smuggling_evidence" in after.progress_state.completed_beats
    assert keeper_confirmed_beat_ids(after) == {RESCUE}
    assert after.canonical_state.npc_runtime["npc.fog_harbor.lin"].model_dump() == npc
    assert _confirm(client, sid, keeper).status_code == 409
    assert service.snapshot_session(sid) == after.model_dump(mode="json")
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        restored = resumed.app.state.session_service.repository.get(sid)
        assert keeper_confirmed_beat_ids(restored) == {RESCUE}
        view = resumed.get(f"/sessions/{sid}/state", params={
            "viewer_id": investigator, "viewer_role": "investigator",
        })
        assert result.json()["authoritative_action"]["text"] in view.text
        assert KEEPER_CONFIRMED_BEAT_KEY not in view.text
        assert RESCUE not in view.json()["canonical_projection"]["completed_beat_ids"]
        confirmed_action = view.json()["visible_authoritative_actions"][-1]
        assert RESCUE not in json.dumps(confirmed_action)


@pytest.mark.parametrize("changes,status", [
    ({"beat_outcome_confirmed": False}, 422),
    ({"confirmed_beat_id": None}, 422),
    ({"narration_confirmed": False}, 400),
    ({"narration_text": "   "}, 422),
    ({"confirmed_beat_id": "beat.missing"}, 404),
    ({"confirmed_beat_id": "beat.fog_harbor_arrival"}, 400),
    ({"operator_id": "intruder"}, 403),
    ({"expected_state_version": 1}, 409),
])
def test_invalid_confirmation_never_mutates(client: TestClient, changes: dict, status: int) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    response = _confirm(client, sid, keeper, **changes)
    assert response.status_code == status, response.text
    assert service.snapshot_session(sid) == before


def test_unmet_evidence_and_unresolved_turn_block_confirmation(client: TestClient) -> None:
    sid, keeper, investigator = _setup(client, count=4)
    service = client.app.state.session_service
    baseline = service.snapshot_session(sid)
    assert _confirm(client, sid, keeper).status_code == 400
    assert service.snapshot_session(sid) == baseline
    service.reveal_keeper_clue(sid, "clue.fog_harbor_cave_signal", KeeperClueRevealRequest(
        operator_id=keeper, expected_state_version=baseline["state_version"], reveal_confirmed=True,
    ))
    declared = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=investigator, action_text="我用绳索接应林守潮。",
        expected_state_version=service.repository.get(sid).state_version,
    ))
    before = service.snapshot_session(sid)
    assert _confirm(client, sid, keeper).status_code == 409
    assert service.snapshot_session(sid) == before
    confirmed = _confirm(client, sid, keeper, source_player_action_ids=[declared.authoritative_action.action_id])
    assert confirmed.status_code == 201, confirmed.text


@pytest.mark.parametrize("scope", ["kp_only", "investigator_private", "public"])
def test_outcome_text_follows_audience_and_never_exposes_internal_beats(client: TestClient, scope: str) -> None:
    sid, keeper, investigator = _setup(client)
    text = "仅按选定范围告知的救援经过 <img src=x onerror=alert(1)>。"
    changes = {"visibility_scope": scope, "narration_text": text}
    if scope == "investigator_private":
        changes["recipient_actor_id"] = investigator
    response = _confirm(client, sid, keeper, **changes)
    assert response.status_code == 201, response.text
    view = client.get(f"/sessions/{sid}/state", params={
        "viewer_id": investigator, "viewer_role": "investigator",
    }).json()
    public = json.dumps(view, ensure_ascii=False)
    assert (text in public) is (scope != "kp_only")
    assert RESCUE not in view["canonical_projection"]["completed_beat_ids"]
    assert KEEPER_CONFIRMED_BEAT_KEY not in public
    page = client.get(f"/app/sessions/{sid}/investigator/{investigator}").text
    assert "<img src=x" not in page
    if scope != "kp_only":
        assert "&lt;img src=x" in page


def test_raw_manual_action_cannot_forge_keeper_outcome(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    baseline = service.snapshot_session(sid)
    response = client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": keeper, "actor_id": keeper, "actor_type": "keeper",
        "expected_state_version": baseline["state_version"], "action_text": "伪造已确认结果",
        "structured_action": {"type": "keeper_narration", KEEPER_CONFIRMED_BEAT_KEY: RESCUE,
                              "beat_outcome_confirmed": True},
    })
    assert response.status_code == 400, response.text
    assert service.snapshot_session(sid) == baseline


def test_approved_draft_cannot_impersonate_separate_keeper_outcome(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="候选结果：已经救出林守潮。",
        structured_action={"type": "keeper_narration", KEEPER_CONFIRMED_BEAT_KEY: RESCUE,
                           "beat_outcome_confirmed": True},
        expected_state_version=service.repository.get(sid).state_version,
    ))
    state = service.repository.get(sid)
    service.review_draft_action(sid, state.draft_actions[-1].draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision="approve", expected_state_version=state.state_version,
    ))
    after = service.repository.get(sid)
    assert RESCUE not in after.progress_state.completed_beats
    assert not keeper_confirmed_beat_ids(after)


def test_web_form_requires_separate_confirmation_and_escapes_text(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert 'id="keeper-beat-outcomes"' in page.text
    assert 'name="confirmed_beat_id"' in page.text
    assert 'name="beat_outcome_confirmed"' in page.text
    before = service.snapshot_session(sid)
    form = {
        "operator_id": keeper, "expected_state_version": str(before["state_version"]),
        "narration_text": "已确认实际救援 <script>not executable</script>",
        "visibility_scope": "public", "narration_confirmed": "true", "confirmed_beat_id": RESCUE,
    }
    unconfirmed = client.post(f"/app/sessions/{sid}/keeper/narration", data=form)
    assert unconfirmed.status_code == 400
    assert service.snapshot_session(sid) == before
    confirmed = client.post(f"/app/sessions/{sid}/keeper/narration", data={
        **form, "beat_outcome_confirmed": "true",
    })
    assert confirmed.status_code == 200
    assert "已确认所选重大剧情结果" in confirmed.text
    assert "在涨潮前找到林守潮：已由 Keeper 确认实际结果" in confirmed.text
    assert "已按 Keeper 确认完成剧情节点" in confirmed.text
    assert "&lt;script&gt;not executable&lt;/script&gt;" in confirmed.text
    assert "<script>not executable</script>" not in confirmed.text


@pytest.mark.parametrize("changes", [
    {"source_type": AuthoritativeActionSource.REVIEWED_DRAFT},
    {"source_type": AuthoritativeActionSource.HUMAN_PLAYER},
    {"actor_type": ActorType.INVESTIGATOR},
    {"actor_id": "another-keeper"},
    {"invalidated_by_rollback_version": 20},
    {"structured_action": {"type": "keeper_narration", KEEPER_CONFIRMED_BEAT_KEY: RESCUE}},
])
def test_ai_player_or_invalidated_receipts_cannot_confirm(client: TestClient, changes: dict) -> None:
    sid, keeper, _ = _setup(client)
    session = client.app.state.session_service.repository.get(sid)
    action = AuthoritativeAction(
        source_type=AuthoritativeActionSource.MANUAL_OPERATOR, actor_id=keeper,
        actor_type=ActorType.KEEPER, visibility_scope=VisibilityScope.PUBLIC,
        text="确认实际救援", structured_action={
            "type": "keeper_narration", KEEPER_CONFIRMED_BEAT_KEY: RESCUE, "beat_outcome_confirmed": True,
        },
    ).model_copy(update=changes)
    assert not action_confirms_beat(session, action, RESCUE)


def test_legacy_completed_rescue_needs_attestation_without_rewriting_history(client: TestClient) -> None:
    sid, keeper, _ = _setup(client, count=6)
    service = client.app.state.session_service
    legacy = service.repository.get(sid)
    legacy.scenario.pressure_clock = None
    for conclusion in legacy.scenario.conclusions:
        conclusion.required_clock_outcome = None
    for beat in legacy.scenario.beats:
        beat.keeper_confirmation_required = False
    legacy.progress_state.completed_beats += [RESCUE, "beat.fog_harbor_smuggling_evidence"]
    legacy.current_scene.scene_id = "scene.fog_harbor_tide_cave"
    expected = legacy.state_version
    legacy.state_version += 1
    service.repository.save(legacy, reason="synthetic_legacy_fixture", expected_version=expected)
    before = service.snapshot_session(sid)
    conclusion = legacy.scenario.conclusions[0]
    assessment = assess_scenario_conclusion(legacy, conclusion)
    assert assessment.missing_keeper_confirmed_beat_ids == (RESCUE,)
    assert not assessment.eligible
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "旧记录待人工复核" in page.text
    assert "重大结果尚未经 Keeper 确认" in page.text
    assert service.snapshot_session(sid) == before
    confirmed = _confirm(client, sid, keeper)
    assert confirmed.status_code == 201, confirmed.text
    after = service.repository.get(sid)
    assert after.progress_state.completed_beats == legacy.progress_state.completed_beats
    assert after.authoritative_actions[:-1] == legacy.authoritative_actions
    assert assess_scenario_conclusion(after, conclusion).eligible


def test_legacy_stance_consequence_cannot_disclose_or_move_an_npc(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    legacy = service.repository.get(sid)
    rescue = next(beat for beat in legacy.scenario.beats if beat.beat_id == RESCUE)
    rescue.consequences[0].npc_attitude_updates = [UpdateNPCAttitudeConsequence(
        npc_id="npc.fog_harbor.lin", attitude="rescued_and_cooperative",
    )]
    expected = legacy.state_version
    legacy.state_version += 1
    service.repository.save(legacy, reason="synthetic_legacy_fixture", expected_version=expected)
    before = service.repository.get(sid).canonical_state.npc_runtime["npc.fog_harbor.lin"]
    response = _confirm(client, sid, keeper, visibility_scope="kp_only")
    assert response.status_code == 201, response.text
    after = service.repository.get(sid).canonical_state.npc_runtime["npc.fog_harbor.lin"]
    assert after.stance == "rescued_and_cooperative"
    for field in ("active_scene_id", "present_in_scene", "known_to_investigators", "visibility_scope", "visible_to"):
        assert getattr(after, field) == getattr(before, field)


def test_rollback_revokes_outcome_attestation(client: TestClient) -> None:
    sid, keeper, _ = _setup(client)
    service = client.app.state.session_service
    target_version = service.repository.get(sid).state_version
    assert _confirm(client, sid, keeper).status_code == 201
    rollback = client.post(f"/sessions/{sid}/rollback", json={"target_version": target_version})
    assert rollback.status_code == 200, rollback.text
    restored = service.repository.get(sid)
    assert not keeper_confirmed_beat_ids(restored)
    assert RESCUE not in restored.progress_state.completed_beats
    assert _confirm(client, sid, keeper).status_code == 201
