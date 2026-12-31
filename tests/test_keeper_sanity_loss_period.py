from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_sanity_loss import render_keeper_sanity_periods
from coc_runner.application.session_continuity import build_follow_up_character_states
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActionEffects, CharacterStatEffect, KeeperSanityPeriodRequest,
    KeeperPromptStatus, ManualActionRequest, UpdateKeeperPromptRequest, ViewerRole, VisibilityScope,
)
from coc_runner.domain.sanity_loss import SanityLossPeriod
from coc_runner.main import create_app
from tests.test_supervised_san_check_workflow import (
    _create_active_session, _perform_prompt, _request_san_check, _session, _snapshot, _use_fixed_san_roll,
)
from tests.helpers import opened_session


def _new_period(client: TestClient, sid: str, keeper: str, actor: str, **overrides: Any) -> Any:
    return client.post(
        f"/app/sessions/{sid}/keeper/sanity-period",
        data={
            "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
            f"rested__{actor}": "true", **overrides,
        }, follow_redirects=False,
    )


def _lose_four(client: TestClient, sid: str, keeper: str, actor: str) -> dict[str, Any]:
    prompt = _request_san_check(client, sid, keeper, actor, failure_loss="4")
    result = _perform_prompt(client, sid, actor, prompt)
    assert result.status_code == 303
    return prompt


def test_three_small_losses_alert_keeper_without_auto_insanity_and_survive_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    rolls = _use_fixed_san_roll(client, monkeypatch, total=88, loss=4)
    for _ in range(3):
        last_prompt = _lose_four(client, sid, keeper, actors[0])
    snapshot = _snapshot(client, sid)
    state = snapshot["character_states"][actors[0]]
    period = SanityLossPeriod.model_validate(state["sanity_loss_period"])
    assert period.loss_total == period.review_threshold == 12
    assert period.indefinite_review_suggested
    assert state["current_sanity"] == 48
    assert state["temporary_conditions"] == state["status_effects"] == []
    assert all(snapshot["character_states"][actor].get("sanity_loss_period") is None for actor in actors[1:])
    queued = snapshot["progress_state"]["queued_kp_prompts"]
    alerts = [p for p in queued if p["category"] == "san_aftermath"]
    assert len(alerts) == 3
    assert alerts[-1]["san_loss_period"] == state["sanity_loss_period"]
    keeper_html = client.get(f"/app/sessions/{sid}/keeper").text
    assert "可能陷入不定性疯狂" in keeper_html
    owner_html = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert "已经失去 12" in owner_html
    for peer in actors[1:]:
        html = client.get(f"/app/sessions/{sid}/investigator/{peer}").text
        assert "已经失去" not in html
        assert "可能陷入不定性疯狂" not in html
    repeated = _perform_prompt(client, sid, actors[0], last_prompt)
    assert repeated.status_code == 409
    assert len(rolls) == 3
    assert _snapshot(client, sid)["character_states"] == snapshot["character_states"]
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, sid)["character_states"] == snapshot["character_states"]


def test_explicit_new_period_is_private_does_not_heal_or_cancel_pending_aftermath(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=4)
    for _ in range(3):
        _lose_four(client, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    response = _new_period(client, sid, keeper, actors[0])
    assert response.status_code == 303
    after = _snapshot(client, sid)
    state = after["character_states"][actors[0]]
    assert state["current_sanity"] == 48
    assert state["sanity_loss_period"]["baseline_sanity"] == 48
    assert state["sanity_loss_period"]["baseline_source"] == "keeper_confirmed"
    assert state["sanity_loss_period"]["loss_total"] == 0
    assert after["progress_state"]["queued_kp_prompts"] == before["progress_state"]["queued_kp_prompts"]
    assert state["temporary_conditions"] == before["character_states"][actors[0]]["temporary_conditions"]
    service = client.app.state.session_service
    peer = service.get_session_view(sid, viewer_id=actors[1], viewer_role=ViewerRole.INVESTIGATOR)
    assert "新的一天" not in peer.model_dump_json()
    reset_record = after["authoritative_actions"][-1]
    assert reset_record["structured_action"]["previous_period"]["loss_total"] == 12
    assert reset_record["visibility_scope"] == "investigator_private"


@pytest.mark.parametrize("overrides", [
    {"rested__investigator-1": ""}, {"rested__somebody-else": "true"}, {"expected_state_version": ""}, {"expected_state_version": 1},
    {"operator_id": "not-the-keeper"},
])
def test_unconfirmed_stale_or_unauthorized_period_is_no_op(client: TestClient, overrides: dict[str, Any]) -> None:
    sid, keeper, actors = _create_active_session(client)
    before = _snapshot(client, sid)
    result = _new_period(client, sid, keeper, actors[0], **overrides)
    assert result.status_code in {400, 403, 409, 422}
    assert _snapshot(client, sid) == before


def test_the_whole_party_can_start_a_new_day_together(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client, 3)
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=4)
    _lose_four(client, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    version = before["state_version"]
    everyone = {f"rested__{actor}": "true" for actor in actors[1:]}
    assert _new_period(client, sid, keeper, actors[0], **everyone).status_code == 303
    after = _snapshot(client, sid)
    assert after["state_version"] == version + 1
    assert [after["character_states"][actor]["sanity_loss_period"]["baseline_sanity"] for actor in actors] == [
        before["character_states"][actor]["current_sanity"] for actor in actors]
    assert after["character_states"][actors[0]]["sanity_loss_period"]["loss_total"] == 0


def test_pending_check_prevents_boundary_change(client: TestClient) -> None:
    sid, keeper, actors = _create_active_session(client)
    _request_san_check(client, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    result = _new_period(client, sid, keeper, actors[0])
    assert result.status_code == 400
    assert "先掷完或取消" in result.text
    assert _snapshot(client, sid) == before


def test_cumulative_state_is_carried_to_next_session_not_reset_with_calendar(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors = _create_active_session(client)
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=4)
    _lose_four(client, sid, keeper, actors[0])
    before = _snapshot(client, sid)["character_states"][actors[0]]["sanity_loss_period"]
    response = client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "game_day": 2, "hour": 23, "minute": 50,
        "reason": "人工设定游戏时间", "time_position_confirmed": True,
    })
    assert response.status_code == 201
    response = client.post(f"/sessions/{sid}/keeper/world-time/advance", json={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "elapsed_minutes": 30, "reason": "调查跨午夜未休息", "elapsed_interval_confirmed": True,
    })
    assert response.status_code == 201
    assert _snapshot(client, sid)["character_states"][actors[0]]["sanity_loss_period"] == before
    service = client.app.state.session_service
    for prompt in _snapshot(client, sid)["progress_state"]["queued_kp_prompts"]:
        if prompt["status"] in {"pending", "acknowledged"}:
            service.update_keeper_prompt_status(sid, prompt["prompt_id"], UpdateKeeperPromptRequest(
                operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
                status=KeeperPromptStatus.DISMISSED,
            ))
    resolved = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "conclusion_id": "conclusion.fog_harbor_resolved", "public_epilogue": "测试归档后的角色连续性。",
        "resolution_confirmed": True, "override_confirmed": True,
        "override_reason": "人工确认仅测试跨场角色状态保留，不声称模组自然完成。",
    })
    assert resolved.status_code == 201, resolved.text
    source = _session(client, sid)
    carried = build_follow_up_character_states(source, current_time=source.updated_at)
    assert carried[actors[0]].sanity_loss_period == source.character_states[actors[0]].sanity_loss_period
    assert carried[actors[0]].sanity_loss_period is not source.character_states[actors[0]].sanity_loss_period


def test_save_conflict_does_not_reset_period(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)

    def fail_save(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("state_conflict")

    monkeypatch.setattr(service.repository, "save", fail_save)
    with pytest.raises(ConflictError):
        service.begin_keeper_sanity_period(sid, KeeperSanityPeriodRequest(
            operator_id=keeper, expected_state_version=before["state_version"], actor_ids=[actors[0]],
        ))
    assert _snapshot(client, sid) == before


def test_period_controls_escape_dynamic_values_and_have_no_execution_script(client: TestClient) -> None:
    sid, _, _ = _create_active_session(client)
    snapshot = _snapshot(client, sid)
    snapshot["participants"][0]["display_name"] = '<img src="http://invalid.example" onerror="alert(1)">'
    html = render_keeper_sanity_periods(session_id=sid, snapshot=snapshot)
    assert "&lt;img" in html
    assert "<img" not in html
    assert "<script" not in html
    assert 'name="rested__investigator-1"' in html
    assert 'name="expected_state_version"' in html


def test_approved_san_losses_and_healing_use_same_counter_without_public_metadata_leak(client: TestClient) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    service = client.app.state.session_service
    for delta in [-4, 4, -4, -4]:
        service.submit_manual_action(sid, ManualActionRequest(
            operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
            action_text="人工确认规则数值变化。", visibility_scope=VisibilityScope.PUBLIC,
            effects=ActionEffects(character_stat_effects=[CharacterStatEffect(actor_id=actors[0], san_delta=delta)]),
        ))
    snapshot = _snapshot(client, sid)
    period = SanityLossPeriod.model_validate(snapshot["character_states"][actors[0]]["sanity_loss_period"])
    assert period.baseline_sanity == 60
    assert period.loss_total == 12
    assert period.entry_count == 3
    assert period.indefinite_review_suggested
    for peer in actors[1:]:
        view = service.get_session_view(sid, viewer_id=peer, viewer_role=ViewerRole.INVESTIGATOR)
        assert "sanity_loss_period" not in view.model_dump_json()
        assert "loss_total" not in view.model_dump_json()
    assert snapshot["character_states"][actors[0]]["current_sanity"] == 52


def test_zero_loss_and_new_period_duplicate_are_not_double_recorded(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    _use_fixed_san_roll(client, monkeypatch, total=10, loss=0)
    prompt = _request_san_check(client, sid, keeper, actors[0])
    assert _perform_prompt(client, sid, actors[0], prompt).status_code == 303
    period = _snapshot(client, sid)["character_states"][actors[0]]["sanity_loss_period"]
    assert period["loss_total"] == 0
    assert period["entry_count"] == 1
    version = _snapshot(client, sid)["state_version"]
    assert _new_period(client, sid, keeper, actors[0], expected_state_version=version).status_code == 303
    before_duplicate = _snapshot(client, sid)
    assert _new_period(client, sid, keeper, actors[0], expected_state_version=version).status_code == 409
    assert _snapshot(client, sid) == before_duplicate


def test_player_cannot_start_new_period_even_with_keeper_id(client: TestClient) -> None:
    from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client, _setup_payload

    with _network_client(client.app) as keeper, _network_client(client.app) as stranger:
        keeper.get("/app/setup")
        created = keeper.post("/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert created.status_code == 303
        sid = opened_session(created)
        before = _snapshot(client, sid)
        stranger.get(f"/app/sessions/{sid}/join")
        denied = stranger.post(f"/app/sessions/{sid}/keeper/sanity-period", data={
            "operator_id": before["keeper_id"], "expected_state_version": before["state_version"],
            "rested__investigator-1": "true",
        }, headers={"origin": LOCAL_ORIGIN})
        assert denied.status_code == 403
        assert _snapshot(client, sid) == before
