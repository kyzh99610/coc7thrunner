from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from html import unescape
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _render_keeper_first_turn_human_surface
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperCheckPromptRequest, KPDraftRequest
from tests.test_attack_declaration_receipts import _setup as combat_setup
from tests.test_keeper_local_turn_draft import MODEL_TEXT, Provider
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def card(html: str) -> str:
    match = re.search(r'<article id="keeper-demo-turn"[^>]*>(.*?)</article>', html, re.S)
    assert match is not None
    return unescape(match.group(1))


def start(client: TestClient, template: str = "whispering_guesthouse") -> str:
    created = client.post("/app/setup", data={
        "keeper_name": "通用主持指引试玩", "scenario_template": template,
        **{f"investigator_{i}_name": f"调查员{i}" for i in range(1, 5)},
    }, follow_redirects=False)
    assert created.status_code == 303
    sid = created.headers["location"].split("/")[3]
    service = client.app.state.session_service
    state = service.snapshot_session(sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": state["keeper_id"], "target_status": "active",
        "expected_state_version": state["state_version"],
    }, follow_redirects=False)
    assert result.status_code == 303
    return sid


def declare(client: TestClient, sid: str, actor: str) -> str:
    service = client.app.state.session_service
    response = client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
        "action_text": "我请在场的人核对目前可查的公开记录，不推断未核实的结论。",
        "expected_state_version": service.snapshot_session(sid)["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303 and "action-submitted" in response.headers["location"]
    return next(action.action_id for action in inspect_player_turn(service.repository.get(sid)).source_actions
                if action.actor_id == actor)


def prepare(client: TestClient, sid: str, source: str) -> Provider:
    service = client.app.state.session_service
    provider = Provider()
    client.app.state.local_llm_service = LocalLLMService(provider, enabled=True)
    snapshot = service.snapshot_session(sid)
    response = client.post(f"/app/sessions/{sid}/keeper/local-turn-draft", data={
        "operator_id": snapshot["keeper_id"], "source_player_action_id": source,
        "expected_state_version": snapshot["state_version"], "authorize_local_generation": "true",
    }, follow_redirects=False)
    assert response.status_code == 303
    return provider


@pytest.mark.parametrize("template", ["fog_harbor_bells", "whispering_guesthouse", "midnight_archive", "blackout_clinic"])
def test_every_module_prioritizes_real_pending_review_without_another_generation(client: TestClient, template: str) -> None:
    sid = start(client, template)
    source = declare(client, sid, "investigator-1")
    provider = prepare(client, sid, source)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for _ in range(2):
        page = client.get(f"/app/sessions/{sid}/keeper")
        assert page.status_code == 200
        next_step = card(page.text)
        assert "先审查当前草稿" in next_step and 'href="#keeper-draft-review"' in next_step
        assert "experimental-ai-demo" not in next_step and "local-turn-draft" not in next_step
        assert "等待调查员声明行动" not in next_step and "审查 1 条待审草稿" in page.text
        assert MODEL_TEXT in page.text and 'class="keeper-review-form"' in page.text
        assert service.snapshot_session(sid) == before
    assert len(provider.calls) == 1
    with ExitStack() as stack:
        for i in range(1, 5):
            actor = f"investigator-{i}"
            player = stack.enter_context(_network_client(client.app))
            player.get("/app/sessions")
            joined = player.post("/app/join", data={"code": client.app.state.session_role_access.code_for(sid, actor)},
                                 headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert joined.status_code == 303
            own = player.get(f"/app/sessions/{sid}/investigator/{actor}")
            assert own.status_code == 200 and MODEL_TEXT not in own.text
            assert "keeper-demo-turn" not in own.text
            assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403
    assert service.snapshot_session(sid) == before and len(provider.calls) == 1


def test_generic_current_action_link_uses_real_form_not_experimental_fixture(client: TestClient) -> None:
    sid = start(client)
    service = client.app.state.session_service
    empty = card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert "等待调查员声明行动" in empty
    assert "experimental-ai-demo" not in empty and "keeper-local-turn-draft" not in empty
    source = declare(client, sid, "investigator-3")
    before = service.snapshot_session(sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    ready = card(page.text)
    assert 'href="#keeper-manual-narration"' in ready
    assert 'href="#keeper-local-turn-draft"' in ready and "experimental-ai-demo" not in ready
    assert 'id="keeper-local-turn-draft"' in page.text
    assert f'value="{source}"' in page.text and 'name="authorize_local_generation"' in page.text
    assert service.snapshot_session(sid) == before


def test_mixed_review_and_pending_check_guide_each_actor_without_resolving_either(client: TestClient) -> None:
    sid = start(client)
    first = declare(client, sid, "investigator-1")
    second = declare(client, sid, "investigator-2")
    provider = prepare(client, sid, first)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=before["keeper_id"], target_actor_id="investigator-2", source_player_action_id=second,
        check_kind="skill", check_name="侦查", expected_state_version=before["state_version"],
    ))
    before = service.snapshot_session(sid)
    next_step = card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert "先审查当前草稿" in next_step and "另有待执行检定：调查员2" in next_step
    assert service.snapshot_session(sid) == before and len(provider.calls) == 1
    draft = next(item for item in before["draft_actions"] if item["review_status"] == "pending")
    rejected = client.post(f"/app/sessions/{sid}/draft-actions/{draft['draft_id']}/review", data={
        "reviewer_id": before["keeper_id"], "expected_state_version": before["state_version"],
        "decision": "reject", "keep_review_draft": "true", "review_context_confirmed": "true",
    }, follow_redirects=False)
    assert rejected.status_code == 303
    receipt = client.get(rejected.headers["location"])
    assert receipt.status_code == 200 and "刷新不会再次审稿" in receipt.text
    after = service.snapshot_session(sid)
    assert next(item for item in after["draft_actions"] if item["draft_id"] == draft["draft_id"])["review_status"] == "rejected"
    next_step = card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert "先审查当前草稿" not in next_step
    assert "裁定调查员本轮声明" in next_step and "等待指定检定：调查员2" in next_step
    assert 'href="#keeper-local-turn-draft"' in next_step
    assert len(inspect_player_turn(service.repository.get(sid)).source_actions) == 2
    assert service.snapshot_session(sid) == after and len(provider.calls) == 1


def test_pending_review_never_overrides_an_urgent_combat_response(client: TestClient) -> None:
    sid, calls = combat_setup(client, 4, "melee")
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="待人工核对的场景草稿，不能代替当前战斗回应。", expected_state_version=before["state_version"],
    ))
    before = service.snapshot_session(sid)
    next_step = card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert "等待当前调查员选择战斗行动" in next_step
    assert "先审查当前草稿" not in next_step
    assert service.snapshot_session(sid) == before and not calls


@pytest.mark.parametrize("status,expected", [("planned", "本局尚未开始"), ("paused", "本局已暂停"), ("completed", "本局已结束")])
def test_non_active_session_guidance_still_wins_over_old_drafts(status: str, expected: str) -> None:
    snapshot: dict[str, Any] = {"status": status, "participants": [], "scenario": {"scenario_id": "original"}}
    view = {"visible_draft_actions": [{"draft_id": "pending-one", "review_status": "pending"}]}
    before = deepcopy((snapshot, view))
    html = _render_keeper_first_turn_human_surface(session_id="original", snapshot=snapshot, keeper_view=view)
    next_step = card(html)
    assert expected in next_step and 'href="#keeper-draft-review"' not in next_step
    assert (snapshot, view) == before
