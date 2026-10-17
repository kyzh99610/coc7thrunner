from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from threading import Barrier
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.keeper_collaboration_queue import collaboration_queue_items
from coc_runner.api.web_keeper_prompt_queue import KeeperPromptQueueQuery, render_keeper_prompt_queue
from coc_runner.domain.models import InvestigatorClueShareRequest, InvestigatorNpcConversationShareRequest, UpdateSessionLifecycleRequest
from coc_runner.domain.notebook_communication import NotebookShareWithdrawal
from coc_runner.main import create_app
from tests.test_investigator_notebook_communication import seed, request as note_request, state, view, join, PRIVATE, FINAL
from tests.test_keeper_supervised_npc_conversation_sharing import _prepare
from tests.test_keeper_supervised_campaign_world_memory import SOURCE_ID, KEEPER_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


ROOT = f"/app/sessions/{SOURCE_ID}/keeper/prompts"


def mixed_requests(client: TestClient) -> dict[str, str]:
    record_id = _prepare(client)
    service = client.app.state.session_service
    service.request_npc_conversation_share(SOURCE_ID, record_id, InvestigatorNpcConversationShareRequest(
        actor_id="investigator-2", target_actor_ids=["investigator-1"], share_confirmed=True,
        expected_state_version=state(client).state_version))
    seed(client, SOURCE_ID)
    note_request(client, target_actor_ids=["investigator-2"])
    current = state(client)
    clue = current.scenario.clues[0]
    result = client.post(f"/sessions/{SOURCE_ID}/manual-action", json={
        "operator_id": KEEPER_ID, "action_text": "Keeper 确认林舟已独自核对这条线索。",
        "expected_state_version": current.state_version, "visibility_scope": "investigator_private", "visible_to": ["investigator-1"],
        "effects": {"clue_state_effects": [{"clue_id": clue.clue_id, "status": "private_to_actor",
            "visibility_scope": "investigator_private", "visible_to": ["investigator-1"], "discovered_by": ["investigator-1"],
            "owner_actor_ids": ["investigator-1"], "discovered_via": "keeper-reviewed-fixture"}]}})
    assert result.status_code == 202, result.text
    service.request_investigator_clue_share(SOURCE_ID, InvestigatorClueShareRequest(
        actor_id="investigator-1", clue_id=clue.clue_id, target_actor_ids=["investigator-2"],
        expected_state_version=state(client).state_version, share_note="请与柜员的钟声说法交叉核对。"))
    return {item["collaboration_kind"]: item["prompt_id"] for item in collaboration_queue_items(state(client).model_dump(mode="json"))}


def selected(client: TestClient, item: str, **query: str):
    return client.get(ROOT, params={"source": "collaboration", "prompt": item, **query})


def form_action(page: str, css: str = "collaboration-approval") -> str:
    found = re.search(rf'<form class="form-stack {css}" method="post" action="([^"]+)"', page)
    assert found, page[-2000:]
    return unescape(found.group(1))


def decide(client: TestClient, item: str, decision: str = "approve", **extra: str):
    page = selected(client, item)
    action = form_action(page.text, "collaboration-approval" if decision == "approve" else "collaboration-rejection")
    fields = {"operator_id": KEEPER_ID, "expected_state_version": str(state(client).state_version),
        "decision": decision, "decision_confirmed": "true"}
    if item.startswith("notebook_share:"):
        fields |= {"title": "已审阅的时间差", "text": FINAL} if decision == "approve" else {"reason": "本次摘要暂不宜公开。"}
    return client.post(action, data={**fields, **extra}, follow_redirects=False)


def test_all_three_real_request_kinds_are_discoverable_and_searchable_without_any_write(client: TestClient) -> None:
    ids = mixed_requests(client)
    before = state(client)
    page = client.get(ROOT, params={"source": "collaboration"})
    assert page.status_code == 200 and "共 3 条" in page.text
    for item in ids.values(): assert f'data-keeper-prompt-id="{item}"' in page.text
    assert "审阅玩家交流（3）" in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    for kind, item in ids.items():
        filtered = client.get(ROOT, params={"category": kind, "source": "collaboration"})
        assert "共 1 条" in filtered.text and item in filtered.text
        detail = selected(client, item)
        assert detail.status_code == 200 and "批准本次交流" in detail.text
        assert "/resolve?" not in detail.text
    assert "共 0 条" in client.get(ROOT, params={"source": "collaboration", "search": "不存在的证言"}).text
    assert state(client) == before


@pytest.mark.parametrize("kind", ["clue_share", "npc_share", "notebook_share"])
@pytest.mark.parametrize("choice", ["approve", "reject"])
def test_queue_decisions_use_original_workflows_and_return_to_saved_selected_record(client: TestClient, kind: str, choice: str) -> None:
    ids = mixed_requests(client)
    before = state(client)
    response = decide(client, ids[kind], choice)
    assert response.status_code == 303, response.text[:1200]
    assert "keeper/prompts?" in response.headers["location"] and "%3A" in response.headers["location"]
    after = state(client)
    assert after.state_version == before.state_version + 1
    for untouched in ids.keys() - {kind}:
        original = next(i for i in collaboration_queue_items(before.model_dump(mode="json")) if i["prompt_id"] == ids[untouched])
        saved = next(i for i in collaboration_queue_items(after.model_dump(mode="json")) if i["prompt_id"] == ids[untouched])
        assert original == saved
    for _ in range(3):
        page = client.get(response.headers["location"])
        assert page.status_code == 200 and "当前不能再次交付" in page.text
        assert "collaboration-approval" not in page.text
    assert state(client) == after
    assert PRIVATE not in str(view(client, "investigator-2"))
    if kind == "notebook_share":
        assert (FINAL in str(view(client, "investigator-2"))) == (choice == "approve")
    assert FINAL not in str(view(client, "investigator-4"))


@pytest.mark.parametrize("kind", ["clue_share", "npc_share", "notebook_share"])
def test_missing_consent_and_stale_version_fail_closed_with_unsaved_text_retained_only_locally(client: TestClient, kind: str) -> None:
    ids = mixed_requests(client)
    before = state(client)
    response = decide(client, ids[kind], decision_confirmed="false")
    assert response.status_code == 400 and state(client) == before
    stale = decide(client, ids[kind], expected_state_version=str(before.state_version - 1))
    assert stale.status_code == 409, stale.text[:500]
    assert state(client) == before
    if kind == "notebook_share":
        assert "未保存的审阅文本" in stale.text
        assert f'<textarea name="text" aria-label="最终交流文本" maxlength="600" rows="4" required>{FINAL}</textarea>' not in stale.text


@pytest.mark.parametrize("kind", ["clue_share", "npc_share", "notebook_share"])
def test_duplicate_fields_missing_version_or_bad_return_filters_cannot_make_a_decision(client: TestClient, kind: str) -> None:
    ids = mixed_requests(client)
    action = form_action(selected(client, ids[kind]).text)
    before = state(client)
    body = urlencode([("operator_id", KEEPER_ID), ("expected_state_version", str(before.state_version)),
        ("decision_confirmed", "true"), ("decision", "approve"), ("decision", "reject")])
    assert client.post(action, content=body, headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
    assert decide(client, ids[kind], expected_state_version="").status_code == 400
    assert client.post(action + "&page=0", data={"decision": "approve", "decision_confirmed": "true"}, follow_redirects=False).status_code == 400
    assert state(client) == before


def test_withdrawn_notebook_request_is_archived_without_a_processing_form(client: TestClient) -> None:
    ids = mixed_requests(client)
    share_id = ids["notebook_share"].split(":", 1)[1]
    client.app.state.session_service.withdraw_notebook_share(SOURCE_ID, share_id, NotebookShareWithdrawal(
        actor_id="investigator-1", expected_state_version=state(client).state_version, withdrawal_confirmed=True))
    page = selected(client, ids["notebook_share"])
    assert "本人已撤回" in page.text and "collaboration-approval" not in page.text
    assert "共 2 条" in client.get(ROOT, params={"source": "collaboration"}).text


def test_long_inbox_pagination_retains_every_request_including_oldest_and_withdrawals(client: TestClient) -> None:
    ids = mixed_requests(client)
    service = client.app.state.session_service
    first = ids["notebook_share"]
    for index in range(12):
        pending = state(client).notebook_share_requests[-1]
        service.withdraw_notebook_share(SOURCE_ID, pending.share_id, NotebookShareWithdrawal(
            actor_id="investigator-1", expected_state_version=state(client).state_version, withdrawal_confirmed=True))
        note_request(client, text=f"独立交流申请 {index:02d}：待核对的时间差。", target_actor_ids=["investigator-2"])
    before = state(client)
    found = []
    for page in range(1, 3):
        html = client.get(ROOT, params={"source": "collaboration", "status": "all", "page": page}).text
        found.extend(re.findall(r'data-keeper-prompt-id="([^"]+)"', html))
    assert len(found) == len(set(found)) == 15 and first in found
    old = selected(client, first, status="all", page="2")
    assert "本人已撤回" in old.text and "第 2 / 2 页" in old.text
    assert state(client) == before


def test_projection_collision_is_not_allowed_to_select_or_execute_the_wrong_request(client: TestClient) -> None:
    ids = mixed_requests(client)
    snapshot = state(client).model_dump(mode="json")
    fake = {"prompt_id": ids["notebook_share"], "prompt_text": "导入的同名提醒", "status": "pending", "priority": "medium"}
    keeper_view = {"progress_state": {"queued_kp_prompts": [fake]}, "scenario": snapshot["scenario"]}
    page = render_keeper_prompt_queue(session_id=SOURCE_ID, snapshot=snapshot, keeper_view=keeper_view,
        query=KeeperPromptQueueQuery(prompt=ids["notebook_share"]))
    assert "选择一条待办" in page and "collaboration-approval" not in page
    for source, expected in [("prompt", "人工处理"), ("collaboration", "批准本次交流")]:
        page = render_keeper_prompt_queue(session_id=SOURCE_ID, snapshot=snapshot, keeper_view=keeper_view,
            query=KeeperPromptQueueQuery(source=source, prompt=ids["notebook_share"]))
        assert expected in page


def test_paused_session_preserves_each_original_workflows_execution_policy(client: TestClient) -> None:
    ids = mixed_requests(client)
    service = client.app.state.session_service
    before = state(client)
    service.update_keeper_session_lifecycle(SOURCE_ID, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status="paused", expected_state_version=before.state_version))
    paused = state(client)
    assert "collaboration-approval" not in selected(client, ids["clue_share"]).text
    assert "collaboration-approval" in selected(client, ids["npc_share"]).text
    assert "collaboration-approval" in selected(client, ids["notebook_share"]).text
    assert state(client) == paused
    assert decide(client, ids["notebook_share"]).status_code == 303


@pytest.mark.parametrize("kind", ["clue_share", "npc_share", "notebook_share"])
def test_queue_snapshot_failure_does_not_partially_deliver_or_consume_request(client: TestClient, kind: str) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    ids = mixed_requests(client)
    before = state(client)
    def fail(*args): raise RuntimeError("queue delivery snapshot failure")
    event.listen(SessionSnapshotRecord, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="queue delivery snapshot"):
            decide(client, ids[kind])
    finally:
        event.remove(SessionSnapshotRecord, "before_insert", fail)
    assert state(client) == before


def test_actual_network_role_gate_protects_queue_and_decisions_from_other_roles_and_origins(client: TestClient) -> None:
    ids = mixed_requests(client)
    action = form_action(selected(client, ids["notebook_share"]).text)
    before = state(client)
    with _network_client(client.app) as player, _network_client(client.app) as keeper:
        for peer, role in [(player, "investigator-2"), (keeper, "keeper")]:
            peer.headers["origin"] = LOCAL_ORIGIN
            join(peer, role)
        assert player.get(ROOT).status_code == 403
        assert PRIVATE not in player.get(ROOT).text
        fields = {"operator_id": KEEPER_ID, "expected_state_version": str(before.state_version), "decision": "approve",
            "decision_confirmed": "true", "title": "公开摘要", "text": FINAL}
        assert player.post(action, data=fields).status_code == 403
        assert keeper.post(action, data=fields, headers={"origin": "https://invalid.example"}).status_code == 403
    assert state(client) == before


def test_queue_approval_and_owner_withdrawal_race_still_has_only_one_commit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = mixed_requests(client)
    action = form_action(selected(client, ids["notebook_share"]).text)
    before = state(client)
    service = client.app.state.session_service
    original = service.repository.save
    barrier = Barrier(2)
    def save(session, **kwargs):
        if kwargs.get("reason") == "notebook_communication": barrier.wait(timeout=10)
        return original(session, **kwargs)
    monkeypatch.setattr(service.repository, "save", save)
    def race(approve: bool) -> int:
        if approve:
            return client.post(action, data={"operator_id": KEEPER_ID, "expected_state_version": str(before.state_version),
                "decision": "approve", "decision_confirmed": "true", "title": "最终摘要", "text": FINAL}, follow_redirects=False).status_code
        from coc_runner.domain.errors import ConflictError
        try:
            service.withdraw_notebook_share(SOURCE_ID, ids["notebook_share"].split(":",1)[1], NotebookShareWithdrawal(
                actor_id="investigator-1", expected_state_version=before.state_version, withdrawal_confirmed=True))
            return 303
        except ConflictError: return 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race, [True, False])) == [303, 409]
    assert state(client).state_version == before.state_version + 1


def test_read_only_restart_and_escaping_do_not_invoke_provider(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = mixed_requests(client)
    def forbidden(*args, **kwargs): raise AssertionError("review inbox must not invoke AI")
    monkeypatch.setattr(client.app.state.local_llm_service, "generate_assistant", forbidden)
    attack = '<script>alert("x")</script><img src="https://invalid.example">'
    assert decide(client, ids["notebook_share"], text=attack).status_code == 303
    before = state(client)
    page = selected(client, ids["notebook_share"], search=attack)
    assert attack not in page.text and "&lt;script&gt;" in page.text
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert state(restarted) == before
        assert "已交付的最终摘要" in selected(restarted, ids["notebook_share"]).text
    assert state(client) == before
