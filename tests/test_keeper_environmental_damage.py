from __future__ import annotations

from html import escape
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

from fastapi.testclient import TestClient
import pytest

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import (
    ViewerRole, KeeperCheckPromptRequest, InvestigatorSkillCheckRequest, KeeperWoundTreatmentRequest,
    PendingDamageContext, InvestigatorDamageResolutionRequest,
    ParticipantAttendanceState, SessionStatus,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.application.player_declaration_withdrawal import withdrawal_block_reason
from coc_runner.application.player_turn_resolution import require_rule_check_adjustment_open
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_clock_resource_refresh import table, Table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from coc_runner.main import create_app
from coc_runner.config import Settings
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.ai_provider_contracts import AiTableRole
from tests.test_keeper_objective_workflow import _active
from tests.test_original_scenario_follow_up import _counts


LABEL = "踏板松脱造成腿部擦伤"
REASON = "私密伤害依据：Keeper 已核对实际事故，不因检定失败自动处罚。"


def _path(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/environmental-damage"


def _form(client: TestClient, sid: str, **change: str) -> dict[str, str]:
    state = client.app.state.session_service.repository.get(sid)
    return {"operator_id": state.keeper_id, "expected_state_version": str(state.state_version),
            "target_actor_id": "investigator-1", "source_player_action_id": "", "damage_label": LABEL,
            "damage_expression": "1d3", "dice_source": "table", "damage_total": "2",
            "armor_mode": "ignore", "reason": REASON, "damage_confirmed": "true", **change}


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_environmental_damage_has_scoped_receipt_and_does_not_resolve_action(client: TestClient, count: int) -> None:
    sid, _ = _active(client, count)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    assert client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "expected_state_version": state.state_version, "action_text": "我在松动踏板旁查看低处的标记。",
    }, follow_redirects=False).status_code == 303
    before, counts = service.repository.get(sid), _counts(client)
    source, = inspect_player_turn(before).source_action_ids
    response = client.post(_path(sid), data=_form(client, sid, source_player_action_id=source), follow_redirects=False)
    assert response.status_code == 303
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert _counts(client) == (counts[0], counts[1] + 1)
    assert after.character_states["investigator-1"].current_hit_points == before.character_states["investigator-1"].current_hit_points - 2
    assert not after.character_states["investigator-1"].heavy_wound_active
    assert inspect_player_turn(after).source_action_ids == (source,)
    assert after.current_scene == before.current_scene and after.scenario == before.scenario
    assert after.combat_context == before.combat_context and after.chase_context == before.chase_context
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    for role in list(before.character_states)[1:]:
        assert after.character_states[role] == before.character_states[role]
    player = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
    assert LABEL in player and REASON not in player
    for number in range(2, count + 1):
        view = service.get_session_view(sid, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert LABEL not in view and REASON not in view
    receipt = client.get(response.headers["location"])
    assert "环境伤害已结算" in receipt.text and "2" in receipt.text
    assert REASON in receipt.text
    assert client.get(response.headers["location"]).status_code == 200
    assert service.repository.get(sid) == after
    repeated = client.post(_path(sid), data=_form(client, sid, source_player_action_id=source))
    assert repeated.status_code == 409 and service.repository.get(sid) == after


@pytest.mark.parametrize("change", [
    {"damage_confirmed": ""}, {"damage_confirmed": "yes"}, {"reason": "短"},
    {"damage_expression": "100000000d6"}, {"damage_expression": "1d3+db"}, {"damage_expression": "1d0"},
    {"damage_total": "4"}, {"damage_total": "-1"}, {"damage_total": "true"}, {"damage_total": ""},
    {"dice_source": "server", "damage_total": "2"}, {"armor_mode": ""},
    {"expected_state_version": "1"}, {"expected_state_version": "true"}, {"operator_id": "wrong"},
    {"target_actor_id": "unknown"}, {"source_player_action_id": "unknown"}, {"override": "true"},
])
def test_invalid_damage_never_writes_or_rolls(client: TestClient, change: dict[str, str]) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    before, counts = service.repository.get(sid), _counts(client)
    result = client.post(_path(sid), data=_form(client, sid, **change))
    assert result.status_code in {400, 403, 404, 409}
    assert service.repository.get(sid) == before and _counts(client) == counts
    assert "input_value=" not in result.text


def test_invalid_confirmation_preserves_escaped_work_but_not_confirmation(client: TestClient) -> None:
    sid, _ = _active(client)
    text = '<script>privateDamage()</script>尚未核对'
    result = client.post(_path(sid), data=_form(client, sid, reason=text, damage_confirmed=""))
    assert result.status_code == 400
    assert escape(text) in result.text and text not in result.text
    assert 'id="keeper-tools-wounds"' in result.text
    assert 'name="damage_confirmed" value="true" required' in result.text
    assert 'name="damage_confirmed" value="true" checked' not in result.text


def test_major_wound_consciousness_and_emergency_first_aid_use_existing_workflow(client: TestClient) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    maximum = state.participants[0].character.max_hit_points
    heavy = (maximum + 1) // 2
    assert client.post(_path(sid), data=_form(client, sid, damage_expression=str(heavy), damage_total=str(heavy)), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    injured = state.character_states["investigator-1"]
    assert injured.heavy_wound_active and not injured.is_unconscious
    prompt, = [p for p in state.progress_state.queued_kp_prompts if p.wound_consciousness_pending]
    service.dice_execution_backend = RecordingDiceBackend(20)
    response = client.post(f"/app/sessions/{sid}/keeper/wounds/investigator-1/consciousness", data={
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "prompt_id": prompt.prompt_id, "check_confirmed": "true",
    }, follow_redirects=False)
    assert response.status_code == 303
    state = service.repository.get(sid)
    assert not state.character_states["investigator-1"].is_unconscious
    remaining = state.character_states["investigator-1"].current_hit_points
    assert client.post(_path(sid), data=_form(client, sid, damage_expression=str(remaining), damage_total=str(remaining)), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    injured = state.character_states["investigator-1"]
    assert injured.current_hit_points == 0 and injured.is_unconscious and injured.is_dying
    assert injured.rescue_window_open and not injured.death_confirmed
    assert not any(p.wound_consciousness_pending for p in state.progress_state.queued_kp_prompts)
    service.record_keeper_wound_treatment(sid, "investigator-1", KeeperWoundTreatmentRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version, method="first_aid",
        caregiver_actor_id="investigator-2", injury_age_minutes=0, timing_confirmed=True,
        treatment_confirmed=True, treatment_minutes=0, same_day=True, dice_source="table", roll_total=1,
        reason="同伴检查呼吸并为撞伤进行紧急止血处理。",
    ))
    state = service.repository.get(sid)
    assert state.character_states["investigator-1"].current_hit_points == 1
    assert state.character_states["investigator-1"].wound_treatment.temporary_hit_point
    assert not state.character_states["investigator-1"].death_confirmed


@pytest.mark.parametrize("armor_mode,damage", [("apply", 0), ("ignore", 2)])
def test_explicit_armor_preserves_existing_major_wound_and_unconsciousness(client: TestClient, armor_mode: str, damage: int) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.participants[0].character.armor_value = 3
    state.character_states["investigator-1"].heavy_wound_active = True
    state.character_states["investigator-1"].is_unconscious = True
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="test_prior_injury_and_armor")
    hp = state.character_states["investigator-1"].current_hit_points
    assert client.post(_path(sid), data=_form(client, sid, armor_mode=armor_mode), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    assert state.character_states["investigator-1"].current_hit_points == hp - damage
    assert state.character_states["investigator-1"].heavy_wound_active
    assert state.character_states["investigator-1"].is_unconscious


def test_server_roll_is_single_shot_even_with_concurrent_duplicate(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import coc_runner.application.environmental_damage as damage_module
    sid, _ = _active(client)
    calls: list[str] = []
    monkeypatch.setattr(damage_module, "roll_damage_expression", lambda expression: calls.append(expression) or 2)
    values = _form(client, sid, dice_source="server", damage_total="")
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: client.post(_path(sid), data=values, follow_redirects=False), range(2)))
    assert sorted(r.status_code for r in replies) == [303, 409]
    assert calls == ["1d3"]
    assert client.post(_path(sid), data=values).status_code == 409 and calls == ["1d3"]


def test_damage_waits_for_check_then_freezes_luck_push_and_withdrawal(client: TestClient) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "expected_state_version": state.state_version, "action_text": "我跨过摇晃踏板查看标记。",
    })
    state = service.repository.get(sid)
    source, = inspect_player_turn(state).source_actions
    prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=state.keeper_id, target_actor_id="investigator-1", source_player_action_id=source.action_id,
        check_kind="skill", check_name="侦查", expected_state_version=state.state_version,
    ))
    before = service.repository.get(sid)
    assert client.post(_path(sid), data=_form(client, sid, source_player_action_id=source.action_id)).status_code == 409
    assert service.repository.get(sid) == before
    service.dice_execution_backend = RecordingDiceBackend(90)
    result = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source.action_id,
        check_prompt_action_id=prompt.action_id, expected_state_version=before.state_version,
    ))
    assert client.post(_path(sid), data=_form(client, sid, source_player_action_id=source.action_id), follow_redirects=False).status_code == 303
    state = service.repository.get(sid)
    assert inspect_player_turn(state).source_action_ids == (source.action_id,)
    assert "环境伤害" in withdrawal_block_reason(state, source)
    with pytest.raises(ConflictError, match="finalized"):
        require_rule_check_adjustment_open(state, result.authoritative_action.action_id)


@pytest.mark.parametrize("transport", ["json", "duplicate", "oversize", "encoding"])
def test_damage_transport_rejects_before_mutation(client: TestClient, transport: str) -> None:
    sid, _ = _active(client)
    before = client.app.state.session_service.repository.get(sid)
    if transport == "json":
        response = client.post(_path(sid), json=_form(client, sid))
    else:
        body = {"duplicate": urlencode(_form(client, sid)) + "&damage_confirmed=false",
                "oversize": "reason=" + "x" * 8193, "encoding": "reason=%ff"}[transport]
        response = client.post(_path(sid), content=body, headers={"content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400
    assert client.app.state.session_service.repository.get(sid) == before


def test_network_role_and_origin_guards_cover_damage(table: Table) -> None:
    app, keeper, players, sid, db = table
    before = app.state.session_service.repository.get(sid)
    values = _form(keeper, sid)
    assert players[0].post(_path(sid), data=values, headers={"origin": LOCAL_ORIGIN}).status_code == 403
    assert keeper.post(_path(sid), data=values, headers={"origin": "https://outside.invalid"}).status_code == 403
    assert app.state.session_service.repository.get(sid) == before
    result = keeper.post(_path(sid), data=values, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert result.status_code == 303
    assert players[0].get(result.headers["location"]).status_code == 403
    own = players[0].get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert LABEL in own and REASON not in own
    for number, player in enumerate(players[1:], 2):
        view = player.get(f"/app/sessions/{sid}/investigator/investigator-{number}").text
        assert LABEL not in view and REASON not in view
    state = app.state.session_service.repository.get(sid)
    for number in range(1, 5):
        context = AiTurnContextBuilder(app.state.session_service).build_context(
            sid, role=AiTableRole.PLAYER, actor_id=f"investigator-{number}",
        ).to_stable_json()
        assert REASON not in context
        if number > 1:
            assert LABEL not in context
    with TestClient(create_app(Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False))) as restarted:
        loaded = restarted.app.state.session_service.repository.get(sid)
        assert loaded == state


@pytest.mark.parametrize("condition", ["planned", "completed", "absent", "dead", "zero", "pending-hit"])
def test_ineligible_state_cannot_bypass_injury_or_pending_attack(client: TestClient, condition: str) -> None:
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    if condition in {"planned", "completed"}:
        state.status = SessionStatus(condition)
    elif condition == "absent":
        state.participant_attendance["investigator-1"] = ParticipantAttendanceState(
            actor_id="investigator-1", status="absent", updated_by_operator_id=state.keeper_id,
            absence_reason="本次离席，不参与当前事故场景。",
        )
    elif condition == "dead":
        state.character_states["investigator-1"].death_confirmed = True
    elif condition == "zero":
        state.character_states["investigator-1"].current_hit_points = 0
    else:
        state.character_states["investigator-2"].pending_damage_context = PendingDamageContext(
            source_actor_id="investigator-2", target_actor_id="investigator-1", target_display_name="伤者",
            attack_mode="melee", attack_label="已命中但尚未结算的攻击",
        )
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="test_ineligible_damage_state")
    before, counts = service.repository.get(sid), _counts(client)
    response = client.post(_path(sid), data=_form(client, sid))
    assert response.status_code == 400
    assert service.repository.get(sid) == before and _counts(client) == counts


def test_invalid_server_output_fails_closed_without_save(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import coc_runner.application.environmental_damage as damage_module
    sid, _ = _active(client)
    before = client.app.state.session_service.repository.get(sid)
    monkeypatch.setattr(damage_module, "roll_damage_expression", lambda expression: 2000)
    result = client.post(_path(sid), data=_form(client, sid, dice_source="server", damage_total=""))
    assert result.status_code == 400
    assert client.app.state.session_service.repository.get(sid) == before


@pytest.mark.parametrize("authorized", [False, True])
def test_unfinished_push_workflow_blocks_environmental_consequence(client: TestClient, authorized: bool) -> None:
    from tests.test_supervised_pushed_check_workflow import _request_push, _decide_push
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "expected_state_version": state.state_version, "action_text": "我试着从另一侧查看松动踏板。",
    })
    state = service.repository.get(sid)
    source, = inspect_player_turn(state).source_action_ids
    service.dice_execution_backend = RecordingDiceBackend(90)
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source,
        expected_state_version=state.state_version,
    )).authoritative_action
    push = _request_push(client, sid, "investigator-1", receipt.model_dump(mode="json"))
    if authorized:
        assert _decide_push(client, sid, state.keeper_id, push).status_code == 303
    before = service.repository.get(sid)
    result = client.post(_path(sid), data=_form(client, sid, source_player_action_id=source))
    assert result.status_code == 409
    assert service.repository.get(sid) == before


def test_unrelated_pending_hit_does_not_freeze_another_investigator(client: TestClient) -> None:
    sid, _ = _active(client, 4)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states["investigator-3"].pending_damage_context = PendingDamageContext(
        source_actor_id="investigator-3", target_actor_id="investigator-4", target_display_name="另一名伤者",
        attack_mode="melee", attack_label="另一组未结算的命中",
    )
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="test_unrelated_group_pending_hit")
    before = service.repository.get(sid)
    result = client.post(_path(sid), data=_form(client, sid), follow_redirects=False)
    assert result.status_code == 303
    after = service.repository.get(sid)
    for role in ("investigator-2", "investigator-3", "investigator-4"):
        assert after.character_states[role] == before.character_states[role]


@pytest.mark.parametrize("condition", ["major-unconscious", "stable-zero", "dead"])
def test_legacy_damage_cannot_erase_existing_injury(client: TestClient, monkeypatch: pytest.MonkeyPatch, condition: str) -> None:
    import coc_runner.application.session_service as service_module
    sid, _ = _active(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    victim = state.character_states["investigator-2"]
    victim.current_hit_points = 3 if condition == "major-unconscious" else 0
    victim.heavy_wound_active = True
    victim.is_unconscious = True
    victim.is_stable = condition == "stable-zero"
    victim.death_confirmed = condition == "dead"
    state.character_states["investigator-1"].pending_damage_context = PendingDamageContext(
        source_actor_id="investigator-1", target_actor_id="investigator-2", target_display_name="测试伤者",
        attack_mode="melee", attack_label="测试已有命中",
    )
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="test_prior_wound_pending_hit")
    rolls: list[int] = []
    monkeypatch.setattr(service_module, "roll_damage_expression", lambda *a, **kw: rolls.append(1) or (1 if condition == "major-unconscious" else 0))
    request = InvestigatorDamageResolutionRequest(
        actor_id="investigator-1", target_actor_id="investigator-2", damage_expression="1", skip_hit_location=True,
    )
    if condition == "dead":
        before = service.repository.get(sid)
        with pytest.raises(ValueError):
            service.resolve_investigator_damage(sid, request)
        assert service.repository.get(sid) == before and not rolls
    else:
        result = service.resolve_investigator_damage(sid, request)
        assert result.hp_after == (2 if condition == "major-unconscious" else 0)
        assert result.heavy_wound and result.is_unconscious
        if condition == "stable-zero":
            assert result.is_stable and not result.is_dying and not result.rescue_window_open
