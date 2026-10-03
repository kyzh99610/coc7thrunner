from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.models import KeeperNarrationRequest
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import form_payload
from tests.test_keeper_supervised_scenario_resolution import _start_session as _activate
from tests.test_keeper_supervised_player_turn import KEEPER_ID, _start_session


def _snapshot(client: TestClient, sid: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(sid)


def _declare(client: TestClient, sid: str, actor: str = "investigator-1", **overrides: str) -> Response:
    session = client.app.state.session_service.repository.get(sid)
    data = {
        "expected_state_version": str(session.state_version),
        "expected_player_turn_token": build_player_turn_token(session),
        "action_text": "我检查值班登记，向柜员核对邮车的去向。",
    }
    data.update(overrides)
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data=data, follow_redirects=False)


def _receipt(location: str) -> str:
    return parse_qs(urlsplit(location).query)["receipt_action_id"][0]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_action_redirect_refresh_and_restart_only_read_saved_result(client: TestClient, count: int) -> None:
    sid = _start_session(client, participant_count=count)
    before = _snapshot(client, sid)
    response = _declare(client, sid)
    assert response.status_code == 303
    location = response.headers["location"]
    assert urlsplit(location).path == f"/app/sessions/{sid}/investigator/investigator-1"
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert _receipt(location) == after["authoritative_actions"][-1]["action_id"]
    assert "邮车" not in location
    for _ in range(3):
        page = client.get(location)
        assert page.status_code == 200
        assert "行动已提交给 Keeper" in page.text
        assert "你的声明：我检查值班登记" in page.text
        assert _snapshot(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert "你的声明：我检查值班登记" in resumed.get(location).text
        assert _snapshot(resumed, sid) == after


@pytest.mark.parametrize("scope,recipients", [
    ("public", []), ("kp_only", []),
    ("investigator_private", ["investigator-1"]),
    ("shared_subset", ["investigator-1", "investigator-2"]),
])
def test_keeper_redirect_preserves_saved_receipt_and_scope_on_refresh_and_restart(
    client: TestClient, scope: str, recipients: list[str],
) -> None:
    sid = _start_session(client, participant_count=4)
    before = _snapshot(client, sid)
    text = "合成回执：湿漉漉的邮车痕迹指向河岸。"
    data = {
        "operator_id": KEEPER_ID, "expected_state_version": str(before["state_version"]),
        "narration_text": text, "visibility_scope": scope, "narration_confirmed": "true",
    }
    if scope == "investigator_private":
        data["recipient_actor_id"] = recipients[0]
    if scope == "shared_subset":
        data.update({f"narration_recipient__{actor}": "true" for actor in recipients})
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=data, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert urlsplit(location).path == f"/app/sessions/{sid}/keeper"
    after = _snapshot(client, sid)
    assert _receipt(location) == after["authoritative_actions"][-1]["action_id"]
    assert text not in location and scope not in location
    for _ in range(3):
        page = client.get(location)
        assert page.status_code == 200
        assert "Keeper 正式叙事已记录" in page.text and f"可见范围：{scope}" in page.text
        assert _snapshot(client, sid) == after
    for index in range(1, 5):
        actor = f"investigator-{index}"
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}", params={
            "demo_result": "action-submitted", "receipt_action_id": _receipt(location),
        })
        assert (text in page.text) == (scope == "public" or actor in recipients)
        assert "你的声明：" not in page.text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert "Keeper 正式叙事已记录" in resumed.get(location).text
        assert _snapshot(resumed, sid) == after


def test_batch_resolution_receipt_is_specific_not_latest_and_does_not_reexecute(client: TestClient) -> None:
    sid = _start_session(client)
    for index in range(1, 5):
        assert _declare(client, sid, f"investigator-{index}").status_code == 303
    service = client.app.state.session_service
    batch = inspect_player_turn(service.repository.get(sid))
    form = {
        "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client, sid)["state_version"]),
        "narration_text": "四人的公开调查确认邮车驶向河岸。", "visibility_scope": "public",
        "narration_confirmed": "true",
        **{f"resolve_player_action__{action_id}": "true" for action_id in batch.source_action_ids},
    }
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=form, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    saved = _snapshot(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/narration", data=form).status_code == 409
    assert _snapshot(client, sid) == saved
    service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=KEEPER_ID, expected_state_version=saved["state_version"], narration_confirmed=True,
        narration_text="后来 Keeper 记录了一条仅自己可见的备注。", visibility_scope="kp_only",
    ))
    latest = _snapshot(client, sid)
    page = client.get(location)
    assert "裁定 4 条调查员声明" in page.text and "可见范围：public" in page.text
    assert _snapshot(client, sid) == latest
    assert not inspect_player_turn(service.repository.get(sid)).source_actions


def test_stale_player_submit_preserves_text_and_cannot_repeat_write(client: TestClient) -> None:
    sid = _start_session(client)
    session = client.app.state.session_service.repository.get(sid)
    original_version, token = session.state_version, build_player_turn_token(session)
    response = _declare(client, sid)
    assert response.status_code == 303
    saved = _snapshot(client, sid)
    duplicate = _declare(client, sid, expected_state_version=str(original_version),
                         expected_player_turn_token=token, action_text="另一标签页尚未发送的原文。")
    assert duplicate.status_code == 409
    assert "另一标签页尚未发送的原文。" in duplicate.text
    assert _snapshot(client, sid) == saved


@pytest.mark.parametrize("receipt_source", ["missing", "other_session", "other_actor", "wrong_kind"])
def test_forged_receipt_ids_cannot_display_another_action_as_own_result(
    client: TestClient, receipt_source: str,
) -> None:
    sid = _start_session(client)
    own = _declare(client, sid)
    assert own.status_code == 303
    receipt = "unknown-action"
    if receipt_source == "other_session":
        other = _start_session(client)
        receipt = _receipt(_declare(client, other).headers["location"])
    elif receipt_source == "other_actor":
        receipt = _receipt(_declare(client, sid, "investigator-2").headers["location"])
    elif receipt_source == "wrong_kind":
        response = client.post(f"/app/sessions/{sid}/keeper/narration", data={
            "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client, sid)["state_version"]),
            "narration_text": "不可冒充玩家声明的 Keeper 私密回执。", "visibility_scope": "kp_only",
            "narration_confirmed": "true",
        }, follow_redirects=False)
        receipt = _receipt(response.headers["location"])
    before = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1", params={
        "demo_result": "action-submitted", "receipt_action_id": receipt,
    })
    assert page.status_code == 200
    assert "你的声明：" not in page.text
    assert "不可冒充玩家声明的 Keeper 私密回执。" not in page.text
    assert _snapshot(client, sid) == before


def test_rolled_back_receipt_is_not_presented_as_confirmed_result(client: TestClient) -> None:
    sid = _start_session(client)
    version = _snapshot(client, sid)["state_version"]
    response = _declare(client, sid)
    assert response.status_code == 303
    location = response.headers["location"]
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": version}).status_code == 200
    saved = _snapshot(client, sid)
    page = client.get(location)
    assert page.status_code == 200 and "你的声明：" not in page.text
    assert _snapshot(client, sid) == saved


def test_receipt_links_keep_role_authentication_and_do_not_accept_cross_origin_writes(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'campaign.sqlite').as_posix()}", local_llm_enabled=False))
    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000))
    with network() as keeper, network() as player, network() as stranger:
        assert keeper.get("/app/scenarios/new").status_code == 200
        created = keeper.post("/app/scenarios/create", data=form_payload(), headers={"origin": origin}, follow_redirects=False)
        assert created.status_code == 303
        sid = created.headers["location"].split("/")[3]
        keeper_id = _snapshot(keeper, sid)["keeper_id"]
        _activate(keeper, sid, keeper_id)
        code = app.state.session_role_access.code_for(sid, "investigator-1")
        assert player.get(f"/app/sessions/{sid}/join").status_code == 200
        assert player.post(f"/app/sessions/{sid}/join", data={"code": code}, headers={"origin": origin}).status_code == 200
        before = _snapshot(keeper, sid)
        data = {"expected_state_version": str(before["state_version"]), "action_text": "我检查值班登记。"}
        path = f"/app/sessions/{sid}/investigator/investigator-1/action"
        assert player.post(path, data=data, headers={"origin": "http://evil.test"}).status_code == 403
        assert _snapshot(keeper, sid) == before
        response = player.post(path, data=data, headers={"origin": origin}, follow_redirects=False)
        assert response.status_code == 303
        location = response.headers["location"]
        assert stranger.get(location).status_code == 403
        assert player.get(location).status_code == 200
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
        version = _snapshot(keeper, sid)["state_version"]
        response = keeper.post(f"/app/sessions/{sid}/keeper/narration", headers={"origin": origin}, data={
            "operator_id": keeper_id, "expected_state_version": str(version),
            "narration_text": "合成 Keeper 私密标记，不得进入玩家回执。", "visibility_scope": "kp_only",
            "narration_confirmed": "true",
        }, follow_redirects=False)
        assert response.status_code == 303, response.text
        keeper_receipt = response.headers["location"]
        saved = _snapshot(keeper, sid)
        assert player.get(keeper_receipt).status_code == 403
        assert stranger.get(keeper_receipt).status_code == 403
        page = player.get(f"/app/sessions/{sid}/investigator/investigator-1", params={
            "demo_result": "action-submitted", "receipt_action_id": _receipt(keeper_receipt),
        })
        assert "合成 Keeper 私密标记" not in page.text
        assert _snapshot(keeper, sid) == saved


def test_receipt_text_is_escaped_and_never_copied_into_location(client: TestClient) -> None:
    sid = _start_session(client)
    text = '<img src="https://invalid.test/x" onerror="alert(1)"> 我检查柜台。'
    response = _declare(client, sid, action_text=text)
    assert response.status_code == 303
    location = response.headers["location"]
    assert "invalid.test" not in location
    saved = _snapshot(client, sid)
    page = client.get(location)
    assert text not in page.text and "&lt;img" in page.text
    assert _snapshot(client, sid) == saved
