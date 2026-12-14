from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_narration_tracks import keeper_track_receipt
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNarrationRequest, SessionState, ViewerRole
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_keeper_narration_working_copy import _copy_section
from tests.test_shared_case_tracks import ACTORS, HIDDEN, _join, _network_client, _record, _start, state


A, B = ACTORS[:2]
NOTE = "仅主持人：凭据 <夜班签名> 不要发送"
HUSH = {"scope": "keeper", "track_key": 1, "expected_value": 67, "delta": -33, "confirmed": True}
DECK = {"scope": "public", "track_key": 2, "expected_value": 6, "delta": -1, "confirmed": True}
OWN = {"scope": "personal", "actor_id": A, "track_key": 1, "expected_value": 2, "delta": 1, "confirmed": True}


def _pending(client: TestClient) -> tuple[SessionState, str]:
    sid = _start(client)
    source = submit_choice(client, sid, A, "我请值班员私下核对那张时间表。")
    return state(client, sid), source


def _payload(game: SessionState, source: str, *changes: dict[str, Any]) -> dict[str, Any]:
    return {
        "operator_id": game.keeper_id, "expected_state_version": game.state_version,
        "narration_text": "钟声停了。", "narration_confirmed": True, "visibility_scope": "investigator_private",
        "recipient_actor_id": A, "source_player_action_ids": [source],
        "track_settlement": {"changes": list(changes), "keeper_reason": NOTE},
    }


def _form(game: SessionState, source: str) -> dict[str, str]:
    return {
        "operator_id": game.keeper_id, "expected_state_version": str(game.state_version),
        "narration_text": "值班员把时间表又核了一遍。", "narration_confirmed": "true",
        "visibility_scope": "investigator_private", "recipient_actor_id": A,
        f"resolve_player_action__{source}": "true", "track_reason": NOTE,
        "track_delta__keeper:1:67:": "-33", "track_confirm__keeper:1:67:": "true",
        f"track_delta__personal:1:2:{A}": "1", f"track_confirm__personal:1:2:{A}": "true",
        "track_delta__public:2:6:": "",
    }


def test_keeper_form_links_private_and_shared_changes_without_expanding_the_action(client: TestClient) -> None:
    game, source = _pending(client)
    sid = game.session_id
    url = f"/app/sessions/{sid}/keeper"
    panel = client.get(url).text.split('id="keeper-narration-tracks"', 1)[1].split("</details>", 1)[0]
    assert "全桌计量" in panel and "个人计量" in panel and "向全桌公布变化" in panel
    assert f"personal:1:2:{A}" in panel and f"personal:1:2:{B}" not in panel
    form = _form(game, source)
    with _network_client(client.app) as player:
        _join(player, A, sid)
        assert player.post(url + "/narration", data=form).status_code == 403
    saved = client.post(url + "/narration", data=form, follow_redirects=False)
    assert saved.status_code == 303
    after = state(client, sid)
    assert after.state_version == game.state_version + 1
    assert after.shared_track_values == {1: 34} and after.investigator_track_values == {A: {1: 3}}
    assert after.timed_plot == game.timed_plot and after.character_states == game.character_states
    assert not inspect_player_turn(after).source_actions
    action = after.authoritative_actions[-1]
    assert NOTE not in action.model_dump_json() and "track_settlement" not in action.structured_action
    logs = [entry.details for entry in after.audit_log if entry.details.get("narration_action_id") == action.action_id]
    assert len(logs) == 2 and all(item["source_player_action_ids"] == [source] for item in logs)
    assert after.timed_plot[0].shared_reading(after) == 34
    assert after.timed_plot[0].track_branch.current_value(after, A) == 3
    receipt = client.get(saved.headers["location"]).text
    assert "本次计量 · 仅主持人" in receipt and "67 → 34" in receipt and escape(NOTE) in receipt
    assert "（个人）：「潮引」：2 → 3" in receipt and "keeper-narration-tracks" not in receipt
    for actor in (A, B):
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert view.own_investigator_tracks[0].value == (3 if actor == A else 2)
        body = view.model_dump_json()
        assert all(secret not in body for secret in [NOTE, HIDDEN["title"], "keeper_reason", "track_event_id", "67 → 34"])
        assert ("「潮引」：2 → 3" in body) == (actor == A)
    assert client.post(url + "/narration", data=form).status_code == 409
    assert state(client, sid) == after
    assert _record(client, after, 0) == 303
    assert "67 → 34" in " ".join(keeper_track_receipt(state(client, sid), action.action_id))
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": game.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.shared_track_values == restored.investigator_track_values == {}
    assert inspect_player_turn(restored).source_action_ids == (source,)
    assert "本次计量 ·" not in client.get(saved.headers["location"]).text


def test_group_sources_can_set_independent_values_and_publish_a_separate_counter(client: TestClient) -> None:
    game, first = _pending(client)
    sid = game.session_id
    second = submit_choice(client, sid, B, "我在门外等候，准备帮忙。")
    before = state(client, sid)
    payload = _payload(before, first, OWN, OWN | {"actor_id": B, "delta": -2}, DECK)
    payload.update(visibility_scope="public", recipient_actor_id=None, source_player_action_ids=[first, second])
    path = f"/sessions/{sid}/keeper/narration"
    assert client.post(path, json=payload).status_code == 400
    assert state(client, sid) == before
    payload["audience_expansion_confirmed"] = True
    response = client.post(path, json=payload)
    assert response.status_code == 201 and NOTE not in response.text
    saved = state(client, sid)
    assert saved.investigator_track_values == {A: {1: 3}, B: {1: 0}}
    assert saved.shared_track_values == {2: 5}
    for actor in (A, B):
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert view.public_shared_tracks[0].value == 5
        visible = view.model_dump_json()
        assert NOTE not in visible and "秘密名单" not in visible and "6 → 5" in visible
        assert ("2 → 0" in visible) == (actor == B)
        assert ("2 → 3" in visible) == (actor == A)


def test_refuse_invalid_target_scope_version_and_partial_save(client: TestClient) -> None:
    game, source = _pending(client)
    sid = game.session_id
    path = f"/sessions/{sid}/keeper/narration"
    for bad, status in [
        (OWN | {"actor_id": B}, 400), (OWN | {"actor_id": None}, 422), (OWN | {"confirmed": False}, 422),
        (OWN | {"delta": True}, 422), (OWN | {"delta": 0}, 422), (OWN | {"delta": -3}, 400),
        (OWN | {"delta": 11}, 400), (OWN | {"expected_value": 0}, 409), (OWN | {"track_key": 7}, 400),
        (DECK, 400), (DECK | {"scope": "keeper"}, 400), (HUSH, 422),
    ]:
        assert client.post(path, json=_payload(game, source, HUSH, bad)).status_code == status
    data = _payload(game, source, OWN)
    assert client.post(path, json=data | {"source_player_action_ids": []}).status_code == 422
    assert client.post(f"/sessions/{sid}/manual-action", json={
        "operator_id": game.keeper_id, "expected_state_version": game.state_version, "action_text": "伪造计量",
        "structured_action": {"type": "keeper_narration", "track_settlement": data["track_settlement"]},
    }).status_code == 400
    assert state(client, sid) == game


def test_invalid_form_retains_only_safe_prose_and_never_rechecks_changes(client: TestClient) -> None:
    game, source = _pending(client)
    path = f"/app/sessions/{game.session_id}/keeper/narration"
    form = _form(game, source)
    for field, value in [
        ("track_confirm__keeper:1:67:", "false"), ("track_delta__keeper:1:67:", ""),
        ("track_delta__keeper:1:67:", "2.5"), ("track_reason", " "), ("track_delta__public:2:6:", "-1"),
    ]:
        response = client.post(path, data=form | {field: value})
        assert response.status_code == 400
        copy = _copy_section(response.text)
        assert form["narration_text"] in copy and "track_delta__" not in copy and "track_confirm__" not in copy
        if field != "track_reason":
            assert escape(NOTE) in copy and NOTE not in copy
    assert state(client, game.session_id) == game


def test_write_conflict_and_concurrent_tabs_never_double_apply(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    game, source = _pending(client)
    sid = game.session_id
    service = client.app.state.session_service
    payload = _payload(game, source, HUSH, OWN)

    def reject(*args: object, **kwargs: object) -> None:
        raise ConflictError("injected save conflict")

    with monkeypatch.context() as guard:
        guard.setattr(service.repository, "save", reject)
        assert client.post(f"/sessions/{sid}/keeper/narration", json=payload).status_code == 409
    assert state(client, sid) == game

    def attempt(_: int) -> str:
        try:
            service.record_keeper_narration(sid, KeeperNarrationRequest.model_validate(payload))
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["conflict", "saved"]
    after = state(client, sid)
    assert after.shared_track_values == {1: 34} and after.investigator_track_values == {A: {1: 3}}
    assert after.state_version == game.state_version + 1
