from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
import re
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application import session_service as session_service_module
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    BeatCondition, ClueDiscoveryTrigger, InvestigatorSanCheckRequest,
    KeeperSanityConditionRequest, KeeperSanityPeriodRequest, SanIntCheckRequest,
    ScenarioBeat, ScenarioClue, ViewerRole,
)
from coc_runner.main import create_app
from tests.test_supervised_san_check_workflow import (
    _create_active_session, _request_san_check, _session, _snapshot, _use_fixed_san_roll,
)
from tests.test_supervised_san_int_check import _post as _int_post, _queue
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _condition_request(client: TestClient, sid: str, keeper: str, actor: str, **extra: Any) -> KeeperSanityConditionRequest:
    snapshot = _snapshot(client, sid)
    state = snapshot["character_states"][actor]
    return KeeperSanityConditionRequest.model_validate({
        "operator_id": keeper, "expected_state_version": snapshot["state_version"],
        "expected_condition_id": (state.get("sanity_condition") or {}).get("condition_id"),
        "operation": "confirm", "condition_confirmed": True,
        "reason": "主持人核对规则结果后确认私密表现", **extra,
    })


def _transition(client: TestClient, sid: str, keeper: str, actor: str, **extra: Any) -> None:
    client.app.state.session_service.transition_keeper_sanity_condition(
        sid, actor, _condition_request(client, sid, keeper, actor, **extra),
    )


def _setup(client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str = "temporary", count: int = 4) -> tuple:
    sid, keeper, actors = _create_active_session(client, count)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0], loss={"temporary": 5, "indefinite": 12, "permanent": 99}[kind])
    if kind == "temporary":
        _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
        assert _int_post(client, sid, prompt["prompt_id"], actors[0]).status_code == 303
    return sid, keeper, actors, prompt


def _confirm(client: TestClient, sid: str, keeper: str, actor: str, prompt: dict, kind: str = "temporary") -> None:
    _transition(client, sid, keeper, actor, source_prompt_id=prompt["prompt_id"], kind=kind,
                manifestation="只对本人显示的镜面恐惧", temporary_hours=7 if kind == "temporary" else None,
                game_day_confirmed=kind == "indefinite")


def test_the_table_rolls_how_long_a_temporary_madness_lasts_when_nobody_says(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    asked: list[str] = []
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda expression: asked.append(expression) or 9)
    _transition(client, sid, keeper, actors[0], source_prompt_id=prompt["prompt_id"], kind="temporary",
                manifestation="只对本人显示的镜面恐惧")
    after = _snapshot(client, sid)
    assert after["character_states"][actors[0]]["sanity_condition"]["temporary_hours"] == 9 and asked == ["1d10"]
    assert "掷 1D10，持续 9 小时" in after["authoritative_actions"][-1]["text"]


@pytest.mark.parametrize("kind", ["temporary", "indefinite", "permanent"])
def test_private_confirmation_has_bound_source_no_other_changes_and_restart(client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch, kind)
    before = _snapshot(client, sid)
    _confirm(client, sid, keeper, actors[0], prompt, kind)
    after = _snapshot(client, sid)
    condition = after["character_states"][actors[0]]["sanity_condition"]
    assert condition["kind"] == kind and condition["source_action_id"] == prompt["source_action_id"]
    resolved_prompt = next(p for p in after["progress_state"]["queued_kp_prompts"]
                           if p["prompt_id"] == prompt["prompt_id"])
    assert resolved_prompt["status"] == "completed"
    assert resolved_prompt["completed_at"] == condition["confirmed_at"]
    assert resolved_prompt["aftermath_label"] is None
    assert resolved_prompt["duration_rounds"] is None
    action = after["authoritative_actions"][-1]
    assert action["visible_to"] == [actors[0]] and action["visibility_scope"] == "investigator_private"
    assert action["structured_action"]["automatic_retirement"] is False
    expected_progress = deepcopy(before["progress_state"])
    expected_prompt = next(p for p in expected_progress["queued_kp_prompts"]
                           if p["prompt_id"] == prompt["prompt_id"])
    expected_prompt.update(status="completed", completed_at=after["updated_at"],
                           updated_at=after["updated_at"])
    assert after["progress_state"] == expected_progress
    for actor in actors:
        sheet = dict(after["character_states"][actor])
        if actor == actors[0]:
            sheet.pop("sanity_condition")
            sheet["last_updated_at"] = before["character_states"][actor]["last_updated_at"]
        assert sheet == before["character_states"][actor]
    owner = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert "只对本人显示的镜面恐惧" in owner
    assert 'id="investigator-san-int"' not in owner
    for peer in actors[1:]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=peer, viewer_role=ViewerRole.INVESTIGATOR)
        assert condition["condition_id"] not in view.model_dump_json()
        assert "只对本人显示的镜面恐惧" not in client.get(f"/app/sessions/{sid}/investigator/{peer}").text
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, sid) == after
        assert "只对本人显示的镜面恐惧" in restarted.get(f"/app/sessions/{sid}/keeper").text


def test_condition_transitions_never_execute_clue_triggers_or_progress_beats(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    service = client.app.state.session_service
    session = _session(client, sid)
    version = session.state_version
    session.scenario.clues.append(ScenarioClue(
        clue_id="unrelated-keeper-evidence", title="尚未公开的独立证据",
        text="必须经独立调查才可分发的线索。",
        discovery_triggers=[ClueDiscoveryTrigger(action_types=[], reveal_to="party")],
    ))
    session.scenario.beats.append(ScenarioBeat(
        beat_id="unrelated-current-scene-beat", title="独立调查阶段",
        unlock_conditions=BeatCondition.model_validate({
            "current_scene_in": {"scene_ids": [session.current_scene.scene_id]},
        }),
    ))
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_unrelated_triggers")
    for operation in ("confirm", "finish_bout", "recover"):
        before = _snapshot(client, sid)
        if operation == "confirm":
            _confirm(client, sid, keeper, actors[0], prompt)
        else:
            _transition(client, sid, keeper, actors[0], operation=operation,
                        recovery_basis="elapsed_duration" if operation == "recover" else None,
                        elapsed_hours=7)
        after = _snapshot(client, sid)
        for key in ("scenario", "behavior_memory",
                    "draft_actions", "reviewed_actions"):
            assert after[key] == before[key], key
        expected_canonical = deepcopy(before["canonical_state"])
        if operation == "confirm":
            # This existing projection counts active reminders, not story pressure.
            expected_canonical["threat_clock_state"]["pressure_level"] -= 1
        assert after["canonical_state"] == expected_canonical
        expected_progress = deepcopy(before["progress_state"])
        if operation == "confirm":
            target = next(p for p in expected_progress["queued_kp_prompts"]
                          if p["prompt_id"] == prompt["prompt_id"])
            target.update(status="completed", completed_at=after["updated_at"],
                          updated_at=after["updated_at"])
        assert after["progress_state"] == expected_progress
        action = after["authoritative_actions"][-1]
        assert action["applied_effects"] == []
        assert action["applied_beat_transitions"] == []
        assert action["execution_summary"] is None
        assert len(after["timeline"]) == len(before["timeline"]) + 1


@pytest.mark.parametrize("acknowledged", [False, True])
def test_confirmation_completes_only_its_prompt_without_duplicate_aftermath(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, acknowledged: bool,
) -> None:
    from coc_runner.domain.models import KeeperPromptStatus, UpdateKeeperPromptRequest

    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    peer_prompt = _queue(client, monkeypatch, sid, keeper, actors[1], loss=3)
    service = client.app.state.session_service
    if acknowledged:
        service.update_keeper_prompt_status(sid, prompt["prompt_id"], UpdateKeeperPromptRequest(
            operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
            status=KeeperPromptStatus.ACKNOWLEDGED, add_notes=["已核对，等待玩家确认表现"],
        ))
    before = _snapshot(client, sid)
    original = next(p for p in before["progress_state"]["queued_kp_prompts"]
                    if p["prompt_id"] == prompt["prompt_id"])
    _confirm(client, sid, keeper, actors[0], prompt)
    after = _snapshot(client, sid)
    resolved = next(p for p in after["progress_state"]["queued_kp_prompts"]
                    if p["prompt_id"] == prompt["prompt_id"])
    assert resolved == {**original, "status": "completed", "updated_at": after["updated_at"],
                        "completed_at": after["updated_at"]}
    assert [p for p in after["progress_state"]["queued_kp_prompts"] if p != resolved] == [
        p for p in before["progress_state"]["queued_kp_prompts"] if p != original
    ]
    assert after["character_states"][actors[0]]["temporary_conditions"] == []
    html = client.get(f"/app/sessions/{sid}/keeper").text
    aftermath = re.search(r'<section id="keeper-san-aftermath".*?</section>', html, re.DOTALL)
    assert aftermath is not None
    assert f'/{prompt["prompt_id"]}/resolve"' not in aftermath.group()
    assert f'/{peer_prompt["prompt_id"]}/resolve"' in aftermath.group()
    conditions = re.search(r'<section id="keeper-sanity-conditions".*?</section>', html, re.DOTALL)
    assert conditions is not None and "只对本人显示的镜面恐惧" in conditions.group()
    assert _snapshot(client, sid) == after

    # Neither an old suggestion nor fresh, forged duration can create another state.
    for version in (before["state_version"], after["state_version"]):
        response = client.post(f"/app/sessions/{sid}/keeper/san-aftermath/{prompt['prompt_id']}/resolve",
            data={"operator_id": keeper, "expected_state_version": version,
                  "aftermath_label": "不应重复添加的表现", "duration_rounds": 3}, follow_redirects=False)
        assert response.status_code in {400, 403, 409}
        assert _snapshot(client, sid) == after
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, sid) == after


def test_confirming_after_a_short_manifestation_preserves_its_original_receipt(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_supervised_san_aftermath_workflow import _resolve

    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    response = _resolve(client, sid, keeper, prompt["prompt_id"])
    assert "done=san-aftermath-resolved" in response.headers["location"]
    before = _snapshot(client, sid)
    _confirm(client, sid, keeper, actors[0], prompt)
    after = _snapshot(client, sid)
    assert after["progress_state"] == before["progress_state"]
    assert after["character_states"][actors[0]]["temporary_conditions"] == (
        before["character_states"][actors[0]]["temporary_conditions"]
    )
    assert after["authoritative_actions"][:-1] == before["authoritative_actions"]


def test_npc_conversation_remains_available_with_sanity_condition_support(client: TestClient) -> None:
    from tests.test_keeper_supervised_npc_conversations import _setup as setup_npc, _record

    npc_id = setup_npc(client, 1)
    response = _record(client, npc_id)
    assert response.status_code == 200
    assert "理智冲击与疯狂" in response.text


@pytest.mark.parametrize("variant", ["wrong_keeper", "stale", "unconfirmed", "wrong_actor", "missing_source", "failed_int", "wrong_kind", "pending_san", "day_ack", "wrong_condition"])
def test_invalid_confirmation_is_atomic_without_dice(client: TestClient, monkeypatch: pytest.MonkeyPatch, variant: str) -> None:
    kind = "indefinite" if variant == "day_ack" else "temporary"
    sid, keeper, actors, prompt = _setup(client, monkeypatch, kind)
    if variant == "failed_int":
        session = _session(client, sid)
        version = session.state_version
        receipt = session.authoritative_actions[-1]
        receipt.structured_action["roll_total"] = 99
        receipt.structured_action["int_success"] = True  # Recompute truth, do not trust this flag.
        session.state_version += 1
        client.app.state.session_service.repository.save(session, expected_version=version, reason="test_invalid_int")
    if variant == "pending_san":
        _request_san_check(client, sid, keeper, actors[0])
    extra: dict[str, Any] = {"kind": kind, "source_prompt_id": prompt["prompt_id"],
                            "manifestation": "只对本人显示的镜面恐惧", "temporary_hours": 7 if kind == "temporary" else None,
                            "game_day_confirmed": kind == "indefinite"}
    if variant == "wrong_keeper": extra["operator_id"] = actors[1]
    if variant == "stale": extra["expected_state_version"] = 1
    if variant == "unconfirmed": extra["condition_confirmed"] = False
    if variant == "wrong_kind": extra["kind"] = "permanent"
    if variant == "missing_source": extra["source_prompt_id"] = "unknown"
    if variant == "day_ack": extra["game_day_confirmed"] = False
    if variant == "wrong_condition": extra["expected_condition_id"] = "other"
    target = actors[1] if variant == "wrong_actor" else actors[0]
    before = _snapshot(client, sid)
    calls = _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
    with pytest.raises((ValueError, ConflictError, PermissionError, LookupError)):
        _transition(client, sid, keeper, target, **extra)
    assert _snapshot(client, sid) == before and calls == []


def test_bout_blocks_both_prompt_and_direct_san_then_relapse_without_int(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    _confirm(client, sid, keeper, actors[0], prompt)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    calls = _use_fixed_san_roll(client, monkeypatch, total=88, loss=1)
    with pytest.raises(ValueError):
        from coc_runner.domain.models import KeeperSanCheckPromptRequest
        service.request_investigator_san_check(sid, KeeperSanCheckPromptRequest(
            operator_id=keeper, target_actor_id=actors[0], expected_state_version=before["state_version"],
            source_label="再次看见镜中倒影", success_loss="0", failure_loss="1",
        ))
    with pytest.raises(ValueError):
        service.perform_investigator_san_check(sid, InvestigatorSanCheckRequest(
            actor_id=actors[0], expected_state_version=before["state_version"],
            source_label="再次看见镜中倒影", success_loss="0", failure_loss="1",
        ))
    assert calls == [] and _snapshot(client, sid) == before
    original = before["character_states"][actors[0]]["sanity_condition"]
    _transition(client, sid, keeper, actors[0], operation="finish_bout")
    assert _snapshot(client, sid)["character_states"][actors[0]]["sanity_condition"]["phase"] == "underlying"
    relapse_prompt = _queue(client, monkeypatch, sid, keeper, actors[0], loss=1)
    view = service.get_session_view(sid, viewer_id=actors[0], viewer_role=ViewerRole.INVESTIGATOR)
    assert not view.own_san_int_opportunities
    with pytest.raises(ValueError):
        service.perform_san_int_check(sid, relapse_prompt["prompt_id"], SanIntCheckRequest(
            actor_id=actors[0], expected_state_version=_snapshot(client, sid)["state_version"]))
    _transition(client, sid, keeper, actors[0], source_prompt_id=relapse_prompt["prompt_id"],
                kind="temporary", manifestation="再次回避镜面")
    relapse = _snapshot(client, sid)["character_states"][actors[0]]["sanity_condition"]
    assert relapse["condition_id"] == original["condition_id"]
    assert relapse["temporary_hours"] == 7 and relapse["confirmed_at"] == original["confirmed_at"]
    assert relapse["phase"] == "bout" and relapse["latest_trigger_action_id"] == relapse_prompt["source_action_id"]


@pytest.mark.parametrize("kind,basis", [("temporary", "elapsed_duration"), ("temporary", "safe_night_rest"), ("indefinite", "keeper_ruling")])
def test_recovery_and_new_day_are_separate_do_not_heal_or_reuse_old_shock(client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str, basis: str) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch, kind)
    _confirm(client, sid, keeper, actors[0], prompt, kind)
    _transition(client, sid, keeper, actors[0], operation="finish_bout")
    service = client.app.state.session_service
    service.begin_keeper_sanity_period(sid, KeeperSanityPeriodRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"], actor_ids=[actors[0]],
    ))
    before = _snapshot(client, sid)
    assert before["character_states"][actors[0]]["sanity_condition"]["phase"] == "underlying"
    _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis=basis, elapsed_hours=7, safe_rest_confirmed=True)
    after = _snapshot(client, sid)
    state = after["character_states"][actors[0]]
    assert state["sanity_condition"]["phase"] == "recovered"
    assert state["current_sanity"] == before["character_states"][actors[0]]["current_sanity"]
    assert state["sanity_loss_period"] == before["character_states"][actors[0]]["sanity_loss_period"]
    with pytest.raises(ConflictError):
        _confirm(client, sid, keeper, actors[0], prompt, kind)
    assert _snapshot(client, sid) == after


def test_save_conflict_and_double_submit_leave_single_receipt(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    original = service.repository.save
    barrier = Barrier(2, timeout=10)
    def synchronized(*args: Any, **kwargs: Any) -> Any:
        barrier.wait()
        return original(*args, **kwargs)
    monkeypatch.setattr(service.repository, "save", synchronized)
    request = _condition_request(client, sid, keeper, actors[0], kind="temporary", temporary_hours=7,
                                 manifestation="私密的镜面恐惧", source_prompt_id=prompt["prompt_id"])
    def attempt() -> str:
        try:
            service.transition_keeper_sanity_condition(sid, actors[0], request)
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == ["conflict", "saved"]
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
    monkeypatch.setattr(service.repository, "save", original)
    with pytest.raises(ConflictError):
        service.transition_keeper_sanity_condition(sid, actors[0], request)
    assert _snapshot(client, sid) == after


def test_browser_form_escaping_missing_version_and_real_network_role_gate(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    path = f"/app/sessions/{sid}/keeper/investigators/{actors[0]}/sanity-condition"
    before = _snapshot(client, sid)
    data = {"operator_id": keeper, "expected_state_version": before["state_version"], "operation": "confirm",
            "expected_condition_id": "", "recovery_basis": "",
            "source_prompt_id": prompt["prompt_id"], "kind": "temporary", "temporary_hours": 7,
            "manifestation": '<script>alert("secret")</script>', "reason": "人工核对并确认表现文本边界", "condition_confirmed": "true"}
    with closing(_network_client(client.app)) as peer:
        assert peer.get(f"/app/sessions/{sid}/join").status_code == 200
        entry = peer.post(f"/app/sessions/{sid}/join", data={
            "code": client.app.state.session_role_access.code_for(sid, actors[1])}, headers={"Origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert entry.status_code == 303
        assert peer.post(path, data=data, headers={"Origin": LOCAL_ORIGIN}).status_code == 403
    assert _snapshot(client, sid) == before
    assert client.post(path, data={**data, "expected_state_version": ""}).status_code in {400, 409, 422}
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "&lt;script&gt;" in page and '<script>alert("secret")</script>' not in page
    assert "发作结束（疯狂还没过去）" in page


@pytest.mark.parametrize("variant", ["legacy", "wrong_loss", "wrong_scope", "duplicate_source", "wrong_int_target"])
def test_source_ambiguity_and_forged_receipts_fail_closed(client: TestClient, monkeypatch: pytest.MonkeyPatch, variant: str) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    service = client.app.state.session_service
    session = _session(client, sid)
    version = session.state_version
    source = next(a for a in session.authoritative_actions if a.action_id == prompt["source_action_id"])
    if variant == "legacy": session.progress_state.queued_kp_prompts[-1].source_action_id = None
    if variant == "wrong_loss": source.structured_action["applied_sanity_loss"] = 12
    if variant == "wrong_scope": source.visible_to = [actors[1]]
    if variant == "duplicate_source": session.authoritative_actions.append(source.model_copy(deep=True))
    if variant == "wrong_int_target": session.authoritative_actions[-1].structured_action["intelligence"] = 99
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_corrupt_san_source")
    before = _snapshot(client, sid)
    with pytest.raises((ValueError, ConflictError)):
        _confirm(client, sid, keeper, actors[0], prompt)
    assert _snapshot(client, sid) == before


def test_permanent_requires_manual_handoff_not_ordinary_recovery(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch, "permanent")
    _confirm(client, sid, keeper, actors[0], prompt, "permanent")
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        _transition(client, sid, keeper, actors[0], operation="recover", recovery_basis="keeper_ruling")
    assert _snapshot(client, sid) == before
    owner = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert "这位调查员不会再好起来了" in owner
    assert "潜在疯狂再损失 SAN" not in owner


def test_failed_save_never_leaves_partially_applied_condition(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors, prompt = _setup(client, monkeypatch)
    before = _snapshot(client, sid)
    def reject(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("injected save conflict")
    monkeypatch.setattr(client.app.state.session_service.repository, "save", reject)
    with pytest.raises(ConflictError):
        _confirm(client, sid, keeper, actors[0], prompt)
    assert _snapshot(client, sid) == before


def test_condition_survives_module_completion_follow_up_and_new_app(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_keeper_supervised_follow_up_session import _create_source, _follow_up_payload, _resolve_source, KEEPER_ID
    from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
    sid = _create_source(client, include_ai=False)
    keeper, actor = KEEPER_ID, "investigator-1"
    prompt = _queue(client, monkeypatch, sid, keeper, actor, loss=12)
    _confirm(client, sid, keeper, actor, prompt, "indefinite")
    _transition(client, sid, keeper, actor, operation="finish_bout")
    service = client.app.state.session_service
    assert next(p for p in _snapshot(client, sid)["progress_state"]["queued_kp_prompts"]
                if p["prompt_id"] == prompt["prompt_id"])["status"] == "completed"
    condition = _snapshot(client, sid)["character_states"][actor]["sanity_condition"]
    source = _resolve_source(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/follow-up", json=_follow_up_payload(source))
    assert response.status_code == 201, response.text
    child_id = response.json()["session_id"]
    child = _snapshot(client, child_id)
    assert child["character_states"][actor]["sanity_condition"] == condition
    assert "character_state.sanity_condition_and_loss_period" in child["continuity"]["carried_fields"]
    service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
        operator_id=keeper, target_status=SessionStatus.ACTIVE, expected_state_version=child["state_version"]))
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, child_id)["character_states"][actor]["sanity_condition"] == condition
        _transition(restarted, child_id, keeper, actor, operation="recover", recovery_basis="keeper_ruling",
                    reason="下一调查阶段人工确认已经康复")
        assert _snapshot(restarted, child_id)["character_states"][actor]["sanity_condition"]["phase"] == "recovered"
        assert _snapshot(restarted, sid)["character_states"][actor]["sanity_condition"] == condition
