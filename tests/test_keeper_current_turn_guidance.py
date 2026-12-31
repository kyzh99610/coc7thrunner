from __future__ import annotations

from contextlib import ExitStack
from html import unescape
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperCheckPromptRequest, KPDraftRequest
from tests.test_attack_declaration_receipts import _setup as combat_setup
from tests.test_keeper_local_turn_draft import MODEL_TEXT, Provider
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client
from tests.helpers import opened_session


def section(html: str, node_id: str) -> str:
    """The named block of the desk, up to the next one."""
    return unescape(re.split(r'<(?:section|article|aside)[^>]* id="', html.split(f'id="{node_id}"', 1)[1], maxsplit=1)[0])


def start(client: TestClient, template: str = "whispering_guesthouse") -> str:
    created = client.post("/app/setup", data={
        "keeper_name": "主持台试玩", "scenario_template": template,
        **{f"investigator_{i}_name": f"调查员{i}" for i in range(1, 5)},
    }, follow_redirects=False)
    assert created.status_code == 303
    sid = opened_session(created)
    lifecycle(client, sid, "active")
    return sid


def lifecycle(client: TestClient, sid: str, target: str) -> None:
    state = client.app.state.session_service.snapshot_session(sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": state["keeper_id"], "target_status": target,
        "expected_state_version": state["state_version"],
    }, follow_redirects=False).status_code == 303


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
        "operator_id": snapshot["keeper_id"], f"resolve_player_action__{source}": "true",
        "expected_state_version": snapshot["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303
    return provider


@pytest.mark.parametrize("template", ["fog_harbor_bells", "whispering_guesthouse", "midnight_archive", "blackout_clinic"])
def test_a_waiting_draft_is_on_the_desk_and_nobody_else_sees_it(client: TestClient, template: str) -> None:
    sid = start(client, template)
    provider = prepare(client, sid, declare(client, sid, "investigator-1"))
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for _ in range(2):
        page = client.get(f"/app/sessions/{sid}/keeper")
        assert page.status_code == 200
        assert MODEL_TEXT in section(page.text, "keeper-draft-review")
        assert 'class="keeper-review-form"' in page.text
        assert service.snapshot_session(sid) == before
    with ExitStack() as stack:
        for i in range(1, 5):
            actor = f"investigator-{i}"
            player = stack.enter_context(_network_client(client.app))
            player.get("/app/sessions")
            assert player.post("/app/join", data={"code": client.app.state.session_role_access.code_for(sid, actor)},
                               headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            own = player.get(f"/app/sessions/{sid}/investigator/{actor}")
            assert own.status_code == 200 and MODEL_TEXT not in own.text
            assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403
    assert service.snapshot_session(sid) == before and len(provider.calls) == 1


def test_a_players_action_waits_in_the_narration_form(client: TestClient) -> None:
    sid = start(client)
    source = declare(client, sid, "investigator-3")
    before = client.app.state.session_service.snapshot_session(sid)
    form = section(client.get(f"/app/sessions/{sid}/keeper").text, "keeper-manual-narration")
    assert f'name="resolve_player_action__{source}"' in form and "调查员3" in form
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_drafts_and_requested_checks_keep_their_own_actions(client: TestClient) -> None:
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
    desk = client.get(f"/app/sessions/{sid}/keeper").text
    assert MODEL_TEXT in section(desk, "keeper-draft-review")
    draft = next(item for item in before["draft_actions"] if item["review_status"] == "pending")
    rejected = client.post(f"/app/sessions/{sid}/draft-actions/{draft['draft_id']}/review", data={
        "reviewer_id": before["keeper_id"], "expected_state_version": before["state_version"],
        "decision": "reject",
    }, follow_redirects=False)
    assert rejected.status_code == 303
    page = client.get(rejected.headers["location"])
    assert "草稿已退回" in section(page.text, rejected.headers["location"].rpartition("#")[2])
    form = section(page.text, "keeper-manual-narration")
    assert f'name="resolve_player_action__{first}"' in form
    assert len(inspect_player_turn(service.repository.get(sid)).source_actions) == 2
    assert len(provider.calls) == 1


def test_combat_comes_before_an_older_draft(client: TestClient) -> None:
    sid, calls = combat_setup(client, 4, "melee")
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="待人工核对的场景草稿，不能代替这场战斗回应。",
        expected_state_version=service.snapshot_session(sid)["state_version"],
    ))
    before = service.snapshot_session(sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert page.index('id="keeper-next-step"') < page.index('id="keeper-draft-review"')
    assert page.index('id="keeper-combat-control"') < page.index('class="desk-dock"')
    assert service.snapshot_session(sid) == before and not calls


@pytest.mark.parametrize("status,title", [("planned", "还没开场"), ("paused", "本局暂停中")])
def test_a_table_that_is_not_running_says_so(client: TestClient, status: str, title: str) -> None:
    sid = start(client)
    if status == "planned":
        created = client.post("/app/setup", data={
            "keeper_name": "主持台试玩", "scenario_template": "midnight_archive", "investigator_1_name": "林舟",
        }, follow_redirects=False)
        sid = opened_session(created)
    else:
        lifecycle(client, sid, "paused")
    assert f"<h2>{title}</h2>" in client.get(f"/app/sessions/{sid}/keeper").text
