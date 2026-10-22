from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import AuthoritativeAction, VisibilityScope
from coc_runner.domain.player_declaration import declaration_withdrawal_block_reason, withdrawn_player_action_ids
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import SOURCE_ID, _start_source
from tests.test_player_declaration_withdrawal import (
    _actor_cookie, _declare, _request, _state, _web_withdraw,
)


def _saved_future_source(
    client: TestClient, scope: VisibilityScope,
) -> tuple[AuthoritativeAction, AuthoritativeAction]:
    _start_source(client)
    source = _declare(client, visibility_scope=scope,
                      visible_to=["investigator-1"] if scope == VisibilityScope.INVESTIGATOR_PRIVATE else [])
    peer = _declare(client, "investigator-2")
    state = _state(client)
    future = datetime.now(timezone.utc) + timedelta(days=1)
    next(action for action in state.authoritative_actions if action.action_id == source.action_id).created_at = future
    next(event for event in state.timeline
         if event.structured_payload.get("authoritative_action_id") == source.action_id).created_at = future
    version = state.state_version
    state.state_version += 1
    client.app.state.session_service.repository.save(state, reason="synthetic_clock_skew", expected_version=version)
    return next(action for action in _state(client).authoritative_actions if action.action_id == source.action_id), peer


@pytest.mark.parametrize("scope", [VisibilityScope.PUBLIC, VisibilityScope.INVESTIGATOR_PRIVATE])
def test_future_dated_saved_declaration_cannot_report_success_or_change_history(
    client: TestClient, scope: VisibilityScope,
) -> None:
    source, peer = _saved_future_source(client, scope)
    before = _state(client).model_dump_json()
    with pytest.raises(ConflictError, match="时钟"):
        client.app.state.session_service.withdraw_player_declaration(SOURCE_ID, _request(client, source))
    assert _state(client).model_dump_json() == before
    with _actor_cookie(client, source.actor_id):
        html = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{source.actor_id}").text
    assert "时钟" in html and 'id="investigator-action-withdrawal"' not in html
    response = _web_withdraw(client, source)
    assert response.status_code == 409
    assert "时钟" in response.text and "撤回未完成" in response.text
    assert _state(client).model_dump_json() == before
    assert inspect_player_turn(_state(client)).source_action_ids == (source.action_id, peer.action_id)
    assert not withdrawn_player_action_ids(_state(client))
    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert _state(resumed).model_dump_json() == before


def test_clock_rolls_back_after_form_loaded_is_rejected_before_save(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _start_source(client)
    source = _declare(client)
    with _actor_cookie(client, source.actor_id):
        html = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{source.actor_id}").text
    assert 'id="investigator-action-withdrawal"' in html
    before = _state(client).model_dump_json()

    class EarlierClock(datetime):
        @classmethod
        def now(cls, tz: timezone | None = None) -> datetime:
            return source.created_at - timedelta(seconds=1)

    monkeypatch.setattr("coc_runner.application.session_service.datetime", EarlierClock)
    response = _web_withdraw(client, source)
    assert response.status_code == 409 and "时钟" in response.text
    assert _state(client).model_dump_json() == before


@pytest.mark.parametrize("ahead_microseconds,offset_hours,naive_source,naive_clock,blocked", [
    (-1, 0, False, False, False), (0, 0, False, False, False),
    (1, 0, False, False, True), (0, -7, False, False, False),
    (0, 8, False, False, False), (1, 8, False, False, True),
    (0, 0, True, False, True), (0, 0, False, True, True),
    (0, 0, True, True, True),
])
def test_withdrawal_clock_policy_is_deterministic_and_compares_instants(
    client: TestClient, ahead_microseconds: int, offset_hours: int,
    naive_source: bool, naive_clock: bool, blocked: bool,
) -> None:
    _start_source(client)
    source = _declare(client)
    now = datetime(2030, 1, 2, 12, tzinfo=timezone.utc)
    created = (now + timedelta(microseconds=ahead_microseconds)).astimezone(timezone(timedelta(hours=offset_hours)))
    source = source.model_copy(update={"created_at": created.replace(tzinfo=None) if naive_source else created})
    reason = declaration_withdrawal_block_reason(
        _state(client), source, pending_action_ids=(source.action_id,),
        has_rule_evidence=False, under_review=False, check_requested=False,
        current_time=now.replace(tzinfo=None) if naive_clock else now,
    )
    assert (reason is not None) == blocked
    if blocked:
        assert "时钟" in reason


def test_clock_skew_does_not_freeze_peer_and_retry_after_clock_catches_up_is_once_only(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source, peer = _saved_future_source(client, VisibilityScope.INVESTIGATOR_PRIVATE)
    assert _web_withdraw(client, source).status_code == 409
    assert _web_withdraw(client, peer).status_code == 303
    assert inspect_player_turn(_state(client)).source_action_ids == (source.action_id,)

    class CaughtUpClock(datetime):
        @classmethod
        def now(cls, tz: timezone | None = None) -> datetime:
            return source.created_at

    monkeypatch.setattr("coc_runner.application.session_service.datetime", CaughtUpClock)
    monkeypatch.setattr("coc_runner.application.player_declaration_withdrawal.datetime", CaughtUpClock)
    before = _state(client)
    assert _web_withdraw(client, source).status_code == 303
    after = _state(client)
    assert after.authoritative_actions[:-1] == before.authoritative_actions
    assert after.timeline[:-1] == before.timeline
    assert not inspect_player_turn(after).source_action_ids
    assert withdrawn_player_action_ids(after) == {source.action_id, peer.action_id}
    replay = _web_withdraw(client, source)
    assert replay.status_code == 409 and _state(client) == after
