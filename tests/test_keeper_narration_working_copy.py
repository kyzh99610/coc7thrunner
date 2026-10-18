from __future__ import annotations

import json
import shutil
import subprocess
from html import escape
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_keeper_narration_copy import (
    KEEPER_NARRATION_COPY_SCRIPT, KeeperNarrationWorkingCopy, render_keeper_narration_working_copy,
)
from coc_runner.domain.models import KeeperNarrationRequest
from coc_runner.main import create_app
from tests.test_keeper_narration_audience_expansion import _local_source, _view
from tests.test_session_import import KEEPER_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TEXT = "\n  裁定副本：只有档案室调查员听到这段尚未提交的说明。\n请核对原件，不能把推测当作事实。  "


def _data(client: TestClient, sid: str, source: str, **values: str) -> dict[str, str]:
    return {
        "operator_id": KEEPER_ID,
        "expected_state_version": str(client.app.state.session_service.repository.get(sid).state_version),
        "narration_text": TEXT,
        "visibility_scope": "public",
        f"resolve_player_action__{source}": "true",
        "narration_confirmed": "true",
        **values,
    }


def _copy_section(html: str) -> str:
    return html.split('id="keeper-narration-working-copy"', 1)[1].split("</section>", 1)[0]


def _visible_text(client: TestClient, sid: str, actor: str) -> str:
    return "\n".join(action["text"] for action in json.loads(_view(client, sid, actor))["visible_authoritative_actions"])


def test_refused_expansion_keeps_text_only_then_private_retry_writes_once_and_restores(client: TestClient) -> None:
    sid, source, private = _local_source(client)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    data = _data(client, sid, source)
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=data, follow_redirects=False)
    assert response.status_code == 400
    assert "<h2>裁定未提交</h2>" in response.text
    assert "未提交的裁定文字已保留" in response.text
    copy = _copy_section(response.text)
    assert f'field="narration_text">\n{escape(TEXT)}</textarea>' in copy
    assert "data-narration-copy-restore" in copy
    assert 'name="narration_text" maxlength="2000"' in response.text
    assert 'name="narration_confirmed" value="true" required' in response.text
    assert 'name="narration_confirmed" value="true" checked' not in response.text
    assert '<option value="">请选择叙事可见范围</option>' in response.text
    assert service.snapshot_session(sid) == before
    assert TEXT.strip() not in _visible_text(client, sid, "investigator-1")
    assert TEXT.strip() not in _visible_text(client, sid, "investigator-2")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "same-origin"
    data.update(visibility_scope="investigator_private", recipient_actor_id="investigator-1")
    assert client.post(f"/app/sessions/{sid}/keeper/narration", data=data, follow_redirects=False).status_code == 303
    after = service.snapshot_session(sid)
    assert after["state_version"] == before["state_version"] + 1
    assert after["authoritative_actions"][-1]["text"] == TEXT.strip()
    duplicate = client.post(f"/app/sessions/{sid}/keeper/narration", data=data, follow_redirects=False)
    assert duplicate.status_code == 409
    assert "data-narration-copy-restore" not in _copy_section(duplicate.text)
    assert service.snapshot_session(sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert restarted.app.state.session_service.snapshot_session(sid) == after
        assert TEXT.strip() in _visible_text(restarted, sid, "investigator-1")
        assert TEXT.strip() not in _visible_text(restarted, sid, "investigator-2")
        assert private not in _view(restarted, sid, "investigator-2")
        assert "keeper-narration-working-copy" not in restarted.get(f"/app/sessions/{sid}/keeper").text


@pytest.mark.parametrize("values", [
    {"expected_state_version": ""}, {"expected_state_version": "bad"},
    {"expected_state_version": "1"}, {"narration_confirmed": "false"},
    {"visibility_scope": ""}, {"visibility_scope": "unknown"},
    {"narration_text": "长" * 2001},
    {"visibility_scope": "shared_subset", "narration_recipient__investigator-1": "true"},
    {"visibility_scope": "investigator_private"},
    {"visibility_scope": "public", "recipient_actor_id": "investigator-1"},
    {"visibility_scope": "kp_only"},
    {"beat_outcome_override_reason": "不应丢失的说明", "npc_outcome_stance": "尚未确认的状态"},
])
def test_invalid_normal_form_retains_prose_without_changing_state(client: TestClient, values: dict[str, str]) -> None:
    sid, source, _ = _local_source(client)
    before = client.app.state.session_service.snapshot_session(sid)
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=_data(client, sid, source, **values))
    assert response.status_code in {400, 409, 422}
    assert escape(values.get("narration_text", TEXT)) in _copy_section(response.text)
    assert "input_value=" not in response.text
    assert "KeeperNarrationRequest" not in response.text
    assert "errors.pydantic.dev" not in response.text
    if len(values.get("narration_text", "")) > 2000:
        assert "裁定正文不能超过 2000 字" in response.text
    if values.get("visibility_scope") == "shared_subset":
        assert "至少" in response.text
    if values.get("visibility_scope") == "investigator_private":
        assert "单人私语必须选择" in response.text
    if values.get("visibility_scope") == "kp_only":
        assert "仅 Keeper 记录不能关闭调查员声明" in response.text
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_source_already_resolved_cannot_be_retargeted(client: TestClient) -> None:
    sid, source, _ = _local_source(client)
    service = client.app.state.session_service
    data = _data(client, sid, source)
    service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=KEEPER_ID, expected_state_version=int(data["expected_state_version"]),
        narration_text="另一个 Keeper 窗口已经裁定这条行动。", narration_confirmed=True,
        visibility_scope="investigator_private", recipient_actor_id="investigator-1",
        source_player_action_ids=[source],
    ))
    before = service.snapshot_session(sid)
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=data)
    assert response.status_code == 409
    assert "data-narration-copy-restore" not in _copy_section(response.text)
    assert service.snapshot_session(sid) == before


def test_copy_renderer_checks_every_source_and_session_status() -> None:
    copy = KeeperNarrationWorkingCopy(TEXT, "代价说明", "NPC 状态", ("a1", "a2"))
    snapshot = {
        "status": "active", "participants": [{"actor_id": "i1", "display_name": "调查员甲"}],
        "player_turn_status": {"pending_actions": [
            {"action_id": "a1", "actor_id": "i1", "text": "声明甲"},
            {"action_id": "a2", "actor_id": "i1", "text": "声明乙"},
        ]},
    }
    assert "data-narration-copy-restore" in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    snapshot["player_turn_status"]["pending_draft_source_ids"] = ["a2"]
    assert "data-narration-copy-restore" not in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    snapshot["player_turn_status"]["pending_draft_source_ids"] = []
    snapshot["player_turn_status"]["pending_actions"].pop()
    assert "data-narration-copy-restore" not in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    copy = KeeperNarrationWorkingCopy(TEXT, "", "", ())
    assert "data-narration-copy-restore" in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    assert "未关联声明的独立叙事" in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    snapshot["status"] = "completed"
    assert "data-narration-copy-restore" not in render_keeper_narration_working_copy(copy, snapshot=snapshot)
    assert render_keeper_narration_working_copy(None, snapshot=snapshot) == ""


def test_no_script_injection_or_hidden_approval_in_retained_copy(client: TestClient) -> None:
    sid, source, _ = _local_source(client)
    attack = '\n</textarea><img src=x onerror="alert(1)"><script>alert(1)</script>'
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=_data(
        client, sid, source, narration_text=attack, npc_outcome_stance=attack,
        beat_outcome_override_reason=attack, npc_outcome_confirmed="true",
        beat_outcome_confirmed="true", beat_outcome_override_confirmed="true",
    ))
    copy = _copy_section(response.text)
    assert copy.count(escape(attack)) == 3
    assert "<img src=x" not in response.text and "<script>alert(1)</script>" not in response.text
    assert 'type="hidden"' not in copy and 'name="' not in copy
    assert all(token not in KEEPER_NARRATION_COPY_SCRIPT for token in ("localStorage", "sessionStorage", "fetch(", "requestSubmit", ".submit("))


@pytest.mark.parametrize("kind", ["duplicate", "oversize", "too_many", "unknown", "encoding", "content_type"])
def test_ambiguous_or_unbounded_form_fails_before_service(client: TestClient, kind: str) -> None:
    sid, source, _ = _local_source(client)
    before = client.app.state.session_service.snapshot_session(sid)
    data = _data(client, sid, source)
    content: str | bytes = urlencode(data)
    content_type = "application/x-www-form-urlencoded"
    if kind == "duplicate":
        content += "&visibility_scope=investigator_private"
    elif kind == "oversize":
        content = "narration_text=" + "x" * 65537
    elif kind == "too_many":
        content += "&" + "&".join(f"resolve_player_action__a{i}=true" for i in range(49))
    elif kind == "unknown":
        content += "&unknown_authority=true"
    elif kind == "encoding":
        content += "&npc_outcome_stance=%FF"
    else:
        content_type = "application/json"
    response = client.post(f"/app/sessions/{sid}/keeper/narration", content=content,
                           headers={"content-type": content_type})
    assert response.status_code == 400
    assert "<h2>裁定未提交</h2>" in response.text
    assert 'id="keeper-narration-working-copy"' not in response.text
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_network_role_and_origin_gate_precedes_keeper_copy(client: TestClient) -> None:
    sid, source, _ = _local_source(client)
    before = client.app.state.session_service.snapshot_session(sid)
    access = client.app.state.session_role_access
    for role in ["investigator-1", "investigator-2", "keeper"]:
        with _network_client(client.app) as user:
            user.get(f"/app/sessions/{sid}/join")
            assert user.post(f"/app/sessions/{sid}/join", data={"code": access.code_for(sid, role)},
                             headers={"origin": LOCAL_ORIGIN}).status_code == 200
            for origin in [LOCAL_ORIGIN, "https://evil.example", "null"]:
                response = user.post(f"/app/sessions/{sid}/keeper/narration", data=_data(client, sid, source),
                                     headers={"origin": origin}, follow_redirects=False)
                if role == "keeper" and origin == LOCAL_ORIGIN:
                    assert response.status_code == 400
                    assert "未提交的裁定文字已保留" in response.text
                else:
                    assert response.status_code == 403
                    assert TEXT.strip() not in response.text
    assert client.app.state.session_service.snapshot_session(sid) == before


@pytest.mark.parametrize("scenario", ["restore", "overwrite", "unresolved", "adopted", "discard", "navigation", "canceled", "no_form", "missing_field"])
def test_shipped_copy_script(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable for JavaScript behavior tests")
    result = subprocess.run([node, str(Path(__file__).parent / "js" / "keeper_narration_copy.test.cjs")],
                            input=json.dumps({"script": KEEPER_NARRATION_COPY_SCRIPT, "scenario": scenario}),
                            capture_output=True, text=True, encoding="utf-8", timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
