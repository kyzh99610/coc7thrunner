from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_notebook import InvestigatorNotebookRequest
from coc_runner.domain.models import KeeperFollowUpSessionRequest, KeeperParticipantAttendanceRequest, SessionState, ViewerRole
from coc_runner.domain.notebook_communication import (
    ExcerptContent, NotebookShareDecision, NotebookShareRequest, NotebookShareWithdrawal,
)
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_authored_npc_placement import move, setup
from tests.test_keeper_supervised_campaign_world_memory import SOURCE_ID, _resolve, _start_source
from tests.test_keeper_supervised_returning_npc_reentry import _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

PRIVATE = "私人原文：我怀疑柜员说谎；我的秘密代号是黑伞-19。"
DRAFT = "申请文本：也许柜员知道钟声前谁离开。待删草稿词红鱼-22。"
FINAL = "个人推测：柜员的离岗时间需要再问清楚，暂未证实。"


def state(client: TestClient, sid: str = SOURCE_ID) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def seed(client: TestClient, sid: str | None = None) -> str:
    sid = sid or _start_source(client, participant_count=4)
    client.app.state.session_service.save_investigator_notebook(sid, InvestigatorNotebookRequest(
        actor_id="investigator-1", expected_state_version=state(client, sid).state_version,
        title="时间差疑问", text=PRIVATE))
    return sid


def request(client: TestClient, sid: str = SOURCE_ID, **extra):
    current = state(client, sid)
    entry = current.investigator_notebooks["investigator-1"][0]
    fields = {"actor_id": "investigator-1", "expected_state_version": current.state_version,
        "source_revision": len(entry.revisions), "title": "柜员的说法", "text": DRAFT,
        "target_actor_ids": ["investigator-2", "investigator-3"], "share_confirmed": True, **extra}
    return client.app.state.session_service.request_notebook_share(sid, entry.note_id, NotebookShareRequest(**fields))


def decide(client: TestClient, share_id: str, sid: str = SOURCE_ID, **extra):
    current = state(client, sid)
    return client.app.state.session_service.decide_notebook_share(sid, share_id, NotebookShareDecision(**{
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "decision": "approve", "decision_confirmed": True, "final": ExcerptContent(title="待追问的时间差", text=FINAL), **extra}))


def withdraw(client: TestClient, share_id: str, sid: str = SOURCE_ID, **extra):
    return client.app.state.session_service.withdraw_notebook_share(sid, share_id, NotebookShareWithdrawal(**{
        "actor_id": "investigator-1", "expected_state_version": state(client, sid).state_version,
        "withdrawal_confirmed": True, **extra}))


def view(client: TestClient, actor: str, sid: str = SOURCE_ID) -> dict:
    return client.app.state.session_service.get_session_view(sid, viewer_id=actor,
        viewer_role=ViewerRole.INVESTIGATOR).model_dump(mode="json")


def join(client: TestClient, role: str, sid: str = SOURCE_ID) -> None:
    assert client.get(f"/app/sessions/{sid}/join").status_code == 200
    response = client.post(f"/app/sessions/{sid}/join", data={
        "code": client.app.state.session_role_access.code_for(sid, role)}, follow_redirects=False)
    assert response.status_code == 303, response.text[:1000]


def test_request_is_private_and_keeper_edited_final_is_scoped_opinion_not_world_truth(client: TestClient) -> None:
    seed(client)
    before = state(client)
    pending = request(client)
    submitted = state(client)
    assert submitted.timeline == before.timeline
    for actor in ["investigator-2", "investigator-3", "investigator-4"]:
        payload = view(client, actor)
        assert "visible_notebook_shares" not in payload and "visible_notebook_communications" not in payload
        assert PRIVATE not in str(payload) and DRAFT not in str(payload)
    assert view(client, "investigator-1")["visible_notebook_shares"][0]["source_snapshot"]["text"] == PRIVATE
    approved = decide(client, pending.share_id)
    after = state(client)
    assert approved.text == DRAFT and approved.final.text == FINAL
    for actor in ["investigator-1", "investigator-2", "investigator-3"]:
        receipts = view(client, actor)["visible_notebook_communications"]
        assert receipts[0]["text"] == FINAL and receipts[0]["content_kind"] == "player_opinion"
        assert not {"source_note_id", "source_revision", "source_snapshot", "target_actor_ids"}.intersection(receipts[0])
    assert FINAL not in str(view(client, "investigator-4"))
    for field in ["canonical_state", "progress_state", "character_states", "participants", "draft_actions",
                  "reviewed_actions", "authoritative_actions", "investigator_notebooks"]:
        assert getattr(after, field) == getattr(before, field)
    assert len(after.timeline) == len(before.timeline) + 1
    event = after.timeline[-1]
    assert event.visible_to == ["investigator-1", "investigator-2", "investigator-3"]
    assert event.structured_payload["content_kind"] == "player_opinion"
    assert "未经证实" in event.text and PRIVATE not in event.model_dump_json() and DRAFT not in event.model_dump_json()
    builder = AiTurnContextBuilder(client.app.state.session_service)
    for role, actor in [(AiTableRole.KEEPER, None), *[(AiTableRole.PLAYER, f"investigator-{i}") for i in range(1, 5)]]:
        context = builder.build_context(SOURCE_ID, role=role, actor_id=actor).to_stable_json()
        assert PRIVATE not in context and DRAFT not in context and "source_snapshot" not in context
        assert (FINAL in context) == (actor != "investigator-4")


def test_source_revision_is_frozen_and_private_updates_do_not_change_delivery(client: TestClient) -> None:
    seed(client)
    pending = request(client)
    current = state(client)
    client.app.state.session_service.save_investigator_notebook(SOURCE_ID, InvestigatorNotebookRequest(
        actor_id="investigator-1", expected_state_version=current.state_version, title="新的私人假设",
        text="最新私密修订：不要传播的蓝钥匙-77。"), note_id=pending.source_note_id)
    keeper = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    assert "原笔记已有更新" in keeper.text
    assert pending.source_snapshot.text == PRIVATE
    decide(client, pending.share_id)
    assert "蓝钥匙-77" not in str(view(client, "investigator-2"))
    assert state(client).notebook_share_requests[0].source_snapshot.text == PRIVATE


@pytest.mark.parametrize("choice", ["withdraw", "reject"])
def test_pending_can_be_withdrawn_or_rejected_without_any_recipient_or_world_changes(client: TestClient, choice: str) -> None:
    seed(client)
    pending = request(client)
    before = state(client)
    result = (withdraw(client, pending.share_id) if choice == "withdraw" else
              decide(client, pending.share_id, decision="reject", final=None, reason="这段猜想可能混入私人信息。"))
    assert result.status == ("cancelled" if choice == "withdraw" else "rejected")
    after = state(client)
    assert after.timeline == before.timeline and after.notebook_communications == {}
    assert DRAFT not in str(view(client, "investigator-2"))
    with pytest.raises(ValueError, match="已处理或撤回"):
        decide(client, pending.share_id)


def test_colocation_and_presence_are_rechecked_on_decision_and_rejection_still_works(client: TestClient) -> None:
    sid, _ = setup(client)
    seed(client, sid)
    pending = request(client, sid)
    move(client, sid, ["investigator-2"], 2)
    separated = state(client, sid)
    with pytest.raises(ValueError, match="同地点"):
        decide(client, pending.share_id, sid)
    assert state(client, sid) == separated
    withdraw(client, pending.share_id, sid)
    with pytest.raises(ValueError, match="同地点"):
        request(client, sid, target_actor_ids=["investigator-2"])
    move(client, sid, ["investigator-2"], 1)
    pending = request(client, sid)
    decide(client, pending.share_id, sid)
    another = request(client, sid)
    move(client, sid, ["investigator-3"], 2)
    assert decide(client, another.share_id, sid, decision="reject", final=None, reason="等待重新见面。").status == "rejected"


@pytest.mark.parametrize("extra", [
    {"actor_id": "investigator-4"}, {"target_actor_ids": ["investigator-1"]},
    {"target_actor_ids": ["unknown"]}, {"source_revision": 2}, {"share_confirmed": False},
], ids=["foreign-owner", "self-target", "unknown-target", "stale-source", "missing-consent"])
def test_forged_owner_targets_revision_or_missing_consent_cannot_save(client: TestClient, extra: dict) -> None:
    seed(client)
    before = state(client)
    with pytest.raises((ValueError, PermissionError)):
        request(client, **extra)
    assert state(client) == before


def test_consent_operator_ownership_and_stale_duplicate_requests_are_enforced(client: TestClient) -> None:
    seed(client)
    before = state(client)
    pending = request(client)
    with pytest.raises(ConflictError):
        request(client, expected_state_version=before.state_version)
    with pytest.raises(ValueError, match="已向这些队友"):
        request(client)
    with pytest.raises(ValueError, match="明确确认"):
        decide(client, pending.share_id, decision_confirmed=False)
    with pytest.raises(PermissionError):
        decide(client, pending.share_id, operator_id="investigator-1")
    with pytest.raises(PermissionError):
        withdraw(client, pending.share_id, actor_id="investigator-2")
    approved = decide(client, pending.share_id)
    unchanged = state(client)
    with pytest.raises(ValueError):
        withdraw(client, approved.share_id)
    assert state(client) == unchanged


def test_absent_author_or_recipient_cannot_exchange_but_author_can_still_withdraw(client: TestClient) -> None:
    seed(client)
    pending = request(client)
    service = client.app.state.session_service
    for actor in ["investigator-2", "investigator-1"]:
        current = state(client)
        service.update_keeper_participant_attendance(SOURCE_ID, KeeperParticipantAttendanceRequest(
            operator_id=current.keeper_id, actor_id=actor, status="absent", absence_reason="暂时离席。",
            expected_state_version=current.state_version))
        before = state(client)
        with pytest.raises(ValueError, match="缺席"):
            decide(client, pending.share_id)
        assert state(client) == before
    assert withdraw(client, pending.share_id).status == "cancelled"
    with pytest.raises(ValueError, match="缺席"):
        request(client, target_actor_ids=["investigator-3"])


def test_capacity_failures_preserve_existing_requests_and_deliveries(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import coc_runner.application.session_service as module
    seed(client)
    monkeypatch.setattr(module, "MAX_SHARE_REQUESTS", 1)
    pending = request(client, target_actor_ids=["investigator-2"])
    before = state(client)
    with pytest.raises(ValueError, match="申请上限"):
        request(client, target_actor_ids=["investigator-3"])
    assert state(client) == before
    monkeypatch.setattr(module, "MAX_SHARE_REQUESTS", 128)
    decide(client, pending.share_id)
    next_pending = request(client, target_actor_ids=["investigator-3"])
    monkeypatch.setattr(module, "MAX_COMMUNICATIONS", 1)
    before = state(client)
    with pytest.raises(ValueError, match="摘要上限"):
        decide(client, next_pending.share_id)
    assert state(client) == before


def test_approval_and_withdrawal_race_commit_exactly_one_result(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seed(client)
    pending = request(client)
    service = client.app.state.session_service
    before = state(client)
    barrier = Barrier(2)
    original = service.repository.save
    def save(session, **kwargs):
        if kwargs.get("reason") == "notebook_communication":
            barrier.wait(timeout=10)
        return original(session, **kwargs)
    monkeypatch.setattr(service.repository, "save", save)
    def run(approve: bool) -> str:
        try:
            result = (decide(client, pending.share_id, expected_state_version=before.state_version) if approve else
                      withdraw(client, pending.share_id, expected_state_version=before.state_version))
            return result.status
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, [True, False]))
    assert outcomes.count("conflict") == 1
    after = state(client)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + (after.notebook_share_requests[0].status == "approved")
    assert len(after.audit_log) == len(before.audit_log) + 1
    SessionState.model_validate(after.model_dump())


@pytest.mark.parametrize("operation", ["request", "approve", "withdraw"])
def test_snapshot_insert_failure_rolls_back_request_decision_and_delivery(client: TestClient, operation: str) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    seed(client)
    pending = request(client) if operation != "request" else None
    before = state(client)
    def fail(*args):
        raise RuntimeError("injected sharing snapshot failure")
    event.listen(SessionSnapshotRecord, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="sharing snapshot"):
            if operation == "request": request(client)
            elif operation == "approve": decide(client, pending.share_id)
            else: withdraw(client, pending.share_id)
    finally:
        event.remove(SessionSnapshotRecord, "before_insert", fail)
    assert state(client) == before


def test_final_excerpts_survive_restart_and_follow_up_retirement_but_private_requests_do_not(client: TestClient) -> None:
    seed(client)
    approved = decide(client, request(client).share_id)
    request(client, target_actor_ids=["investigator-4"])
    service = client.app.state.session_service
    _resolve(client, SOURCE_ID)
    source = state(client)
    response = service.start_follow_up_session(SOURCE_ID, KeeperFollowUpSessionRequest.model_validate({
        "operator_id": source.keeper_id, "expected_state_version": source.state_version,
        "scenario": _returning_scenario(suffix="shared-excerpt"), "carryover_confirmed": True,
        "retirements": [{"actor_id": "investigator-1", "keeper_reason": "回家照顾家人，本场退场。"}],
        "new_participants": [make_participant("investigator-new", "新调查员")], "roster_change_confirmed": True,
    }))
    child = state(client, response.session_id)
    assert child.notebook_share_requests == []
    assert set(child.notebook_communications) == {"investigator-2", "investigator-3"}
    assert child.notebook_communications["investigator-2"][0] == approved.final
    assert "visible_notebook_communications" not in view(client, "investigator-new", response.session_id)
    assert PRIVATE not in str(view(client, "investigator-2", response.session_id))
    assert DRAFT not in child.model_dump_json()
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert state(restarted, response.session_id) == child
        assert state(restarted) == source


def test_legacy_defaults_and_import_proof_invariants_reject_corrupt_or_unreviewed_delivery(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    legacy = state(client).model_dump(mode="json")
    assert "notebook_share_requests" not in legacy and "notebook_communications" not in legacy
    seed(client, SOURCE_ID)
    approved = decide(client, request(client).share_id)
    payload = state(client).model_dump(mode="json")
    mutations = []
    import copy
    bad = copy.deepcopy(payload); bad["notebook_share_requests"][0]["source_snapshot"]["text"] = "forged"; mutations.append(bad)
    bad = copy.deepcopy(payload); bad["notebook_communications"]["investigator-4"] = [approved.final.model_dump(mode="json")]; mutations.append(bad)
    bad = copy.deepcopy(payload); bad["notebook_communications"]["investigator-2"][0]["text"] = "forged"; mutations.append(bad)
    bad = copy.deepcopy(payload); del bad["notebook_communications"]["investigator-3"]; mutations.append(bad)
    for bad in mutations:
        with pytest.raises(ValidationError): SessionState.model_validate(bad)
    for fields in [{"target_actor_ids": ["investigator-2", "investigator-2"]}, {"expected_state_version": True}, {"effects": {"grant_clue": True}}]:
        with pytest.raises(ValidationError):
            NotebookShareRequest(actor_id="investigator-1", source_revision=1, title="题", text="摘要", **{
                "expected_state_version": 1, "target_actor_ids": ["investigator-2"], **fields})


def test_real_role_cookies_prg_no_prefill_and_wrong_role_cross_origin_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seed(client)
    def forbidden(*args, **kwargs): raise AssertionError("notebook communication must not invoke a provider")
    monkeypatch.setattr(client.app.state.local_llm_service, "generate_assistant", forbidden)
    app = client.app
    note = state(client).investigator_notebooks["investigator-1"][0]
    path = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/notebook-shares/{note.note_id}"
    with _network_client(app) as owner, _network_client(app) as other, _network_client(app) as keeper:
        for connection, role in [(owner, "investigator-1"), (other, "investigator-2"), (keeper, "keeper")]:
            connection.headers["origin"] = LOCAL_ORIGIN
            join(connection, role)
        html = owner.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
        assert 'name="text" aria-label="可交流摘要" rows="3" maxlength="600" required></textarea>' in html
        before = state(client)
        fields = {"expected_state_version": str(before.state_version), "source_revision": "1",
            "title": "公开疑问", "text": DRAFT, "share_target__investigator-2": "true", "share_confirmed": "true"}
        assert other.post(path, data=fields).status_code == 403
        assert keeper.post(path, data=fields).status_code == 403
        assert owner.post(path, data=fields, headers={"origin": "https://invalid.example"}).status_code == 403
        assert state(client) == before
        response = owner.post(path, data=fields, follow_redirects=False)
        assert response.status_code == 303
        saved = state(client)
        for _ in range(3): assert owner.get(response.headers["location"]).status_code == 200
        assert state(client) == saved
        sid = saved.notebook_share_requests[0].share_id
        decision_path = f"/app/sessions/{SOURCE_ID}/keeper/notebook-shares/{sid}/decision"
        decision = {"operator_id": saved.keeper_id, "expected_state_version": str(saved.state_version),
            "decision": "approve", "title": "最终摘要", "text": FINAL, "decision_confirmed": "true"}
        assert other.post(decision_path, data=decision).status_code == 403
        assert keeper.post(decision_path, data=decision, follow_redirects=False).status_code == 303
        assert owner.post(path, data=fields).status_code == 409
        target = other.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2")
        assert FINAL in target.text and DRAFT not in target.text and PRIVATE not in target.text


@pytest.mark.parametrize("body", [
    "expected_state_version=3&expected_state_version=4", "unknown=x", "text=" + "x" * 601,
    "text=" + "x" * 33000, "text=%FF", "share_confirmed=false", "share_target__investigator-2=maybe",
], ids=["duplicate-version", "unknown-field", "long-text", "large-body", "invalid-utf8", "false-consent", "invalid-target-consent"])
def test_ambiguous_or_oversized_form_cannot_write(client: TestClient, body: str) -> None:
    seed(client)
    join(client, "investigator-1")
    before = state(client)
    note = before.investigator_notebooks["investigator-1"][0]
    response = client.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/notebook-shares/{note.note_id}",
        content=body, headers={"content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400 and state(client) == before


def test_safe_html_and_stale_error_never_auto_reapply_consent_or_leak_source(client: TestClient) -> None:
    seed(client)
    join(client, "investigator-1")
    before = state(client)
    note = before.investigator_notebooks["investigator-1"][0]
    attack = '<script>alert("no")</script><img src="https://invalid.example">'
    fields = {"expected_state_version": str(before.state_version), "source_revision": "1", "title": "疑问",
        "text": attack, "share_target__investigator-2": "true", "share_confirmed": "true"}
    path = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/notebook-shares/{note.note_id}"
    assert client.post(path, data=fields, follow_redirects=False).status_code == 303
    stale = client.post(path, data=fields)
    assert stale.status_code == 409 and attack not in stale.text and "&lt;script&gt;" in stale.text
    assert 'name="share_confirmed" value="true" required checked' not in stale.text
    join(client, "keeper")
    page = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    assert attack not in page.text and "&lt;script&gt;" in page.text
    pending = state(client).notebook_share_requests[0]
    decide(client, pending.share_id, final=ExcerptContent(title="无脚本", text=attack))
    join(client, "investigator-2")
    target = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2").text
    assert attack not in target and "&lt;script&gt;" in target and PRIVATE not in target
