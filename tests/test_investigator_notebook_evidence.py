from __future__ import annotations

from datetime import datetime, timezone
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.web_investigator_notebook import _body
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.domain.investigator_notebook import InvestigatorNotebookEntry, NotebookRevision
from coc_runner.domain.models import ClueProgressState, VisibilityScope
from coc_runner.domain.notebook_evidence import (
    NotebookEvidenceLink, NotebookEvidenceSource, NotebookEvidenceSelection,
    available_notebook_evidence, resolve_notebook_evidence,
)
from coc_runner.domain.npc_conversation import NpcConversationRecord
from tests.test_investigator_private_notebook import _save, _notes
from tests.test_keeper_supervised_campaign_world_memory import (
    SOURCE_ID, _start_source, _resolve, _follow_up,
)
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client
from tests.test_investigator_notebook_communication import request as request_share, decide as decide_share


LEDGER = "夜班簿写着两点由正门搬运。"
PRIVATE = "私人柜门痕迹：只有调查员一知道第二把钥匙。"
QUOTE = "守夜人说：两点我没有打开正门。"
SECRET = "EVIDENCE_KEEPER_ONLY：完整底稿尚未公开。"


def _state(client: TestClient, sid: str = SOURCE_ID):
    return client.app.state.session_service.repository.get(sid)


def seed_evidence(client: TestClient, count: int = 4) -> None:
    _start_source(client, participant_count=count)
    session = _state(client)
    scopes = [VisibilityScope.PUBLIC, VisibilityScope.INVESTIGATOR_PRIVATE,
              VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.KP_ONLY]
    actors = [[], ["investigator-1"], ["investigator-2"], []]
    for i, clue in enumerate(session.scenario.clues[:4]):
        clue.status = ClueProgressState.DISCOVERED if i < 3 else ClueProgressState.PARTIALLY_UNDERSTOOD
        clue.visibility_scope = scopes[i]
        clue.visible_to = actors[i]
        clue.text = [LEDGER, PRIVATE, "另一个人的私密线索。", SECRET][i]
    for suffix, audience, text in [
        ("one", ["investigator-1"], QUOTE),
        ("hidden", [], SECRET),
    ]:
        session.npc_conversations.append(NpcConversationRecord(
            record_id=f"npc-evidence-{suffix}", npc_id=session.scenario.npcs[0].npc_id,
            npc_name="守夜人", kind="statement", text=text, source_session_id=SOURCE_ID,
            source_scene_id=session.current_scene.scene_id, source_event_id=f"qa-{suffix}",
            heard_by_actor_ids=audience, created_at=datetime.now(timezone.utc),
        ))
    version = session.state_version
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=version, reason="qa_evidence")


def _catalog(client: TestClient, actor: str = "investigator-1", sid: str = SOURCE_ID):
    return available_notebook_evidence(_state(client, sid), actor)


def _linked_save(client: TestClient, sources, *, relations=None, **kwargs):
    relations = relations or ["follow_up"] * len(sources)
    fields = {"evidence_form_present": "true"}
    for i, (source, relation) in enumerate(zip(sources, relations, strict=True), 1):
        fields[f"evidence_{i}"] = source.evidence_key
        fields[f"evidence_relation_{i}"] = relation
    return _save(client, **fields, **kwargs)


@pytest.mark.parametrize("actor", ["investigator-1", "investigator-2", "investigator-3", "investigator-4"])
def test_catalog_uses_personal_knowledge_not_keeper_or_other_players_records(client: TestClient, actor: str) -> None:
    seed_evidence(client)
    view = _investigator_state(client, SOURCE_ID, actor)
    options = view["notebook_evidence_options"]
    encoded = json.dumps(options, ensure_ascii=False)
    assert LEDGER in encoded and SECRET not in encoded
    assert (PRIVATE in encoded) is (actor == "investigator-1")
    assert (QUOTE in encoded) is (actor == "investigator-1")
    assert ("另一个人的私密线索。" in encoded) is (actor == "investigator-2")
    assert all("heard_by_actor_ids" not in source and "source_scene_id" not in source for source in options)
    assert [NotebookEvidenceSource.model_validate(item) for item in options] == _catalog(client, actor)


def test_linked_reasoning_is_private_and_not_a_fact_turn_review_or_ai_context(client: TestClient) -> None:
    seed_evidence(client)
    sources = _catalog(client)
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    response = _linked_save(client, [sources[1], sources[-1]], relations=["supports", "contradicts"])
    assert response.status_code == 200
    after = client.app.state.session_service.snapshot_session(SOURCE_ID)
    for key in before.keys() - {"state_version", "updated_at", "investigator_notebooks", "audit_log"}:
        assert after[key] == before[key], key
    entry = InvestigatorNotebookEntry.model_validate(_notes(client)[0])
    assert [link.relation.value for link in entry.latest.evidence_links] == ["supports", "contradicts"]
    assert [link.text for link in entry.latest.evidence_links] == [PRIVATE, QUOTE]
    body = _body(entry, SOURCE_ID)
    assert "支持这个想法" in body and "与这个想法矛盾" in body and "不代表事实已证实" in body
    assert "关联依据 · 个人推理" in response.text
    for path in [f"/app/sessions/{SOURCE_ID}/recap", f"/app/sessions/{SOURCE_ID}",
                 f"/app/sessions/{SOURCE_ID}/investigator/investigator-2"]:
        assert "关联依据 · 个人推理" not in client.get(path).text
    keeper = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    assert "关联依据 · 个人推理" in keeper.text
    builder = AiTurnContextBuilder(client.app.state.session_service)
    note_text = entry.latest.text
    for role, actor in [(AiTableRole.KEEPER, None), (AiTableRole.PLAYER, "investigator-1")]:
        text = builder.build_context(SOURCE_ID, role=role, actor_id=actor).to_stable_json()
        assert "evidence_links" not in text and note_text not in text
    assert PRIVATE not in json.dumps(after["audit_log"], ensure_ascii=False)


@pytest.mark.parametrize("kind", ["unknown", "other_player", "duplicate", "fifth", "bad_relation"])
def test_unknown_or_unavailable_sources_cannot_be_forged_and_fail_without_writes(client: TestClient, kind: str) -> None:
    seed_evidence(client)
    allowed = _catalog(client)[0]
    private_two = next(source for source in _catalog(client, "investigator-2") if "另一个人" in source.text)
    fields = {"evidence_form_present": "true", "evidence_1": allowed.evidence_key}
    if kind == "unknown":
        fields["evidence_1"] = "0" * 64
    elif kind == "other_player":
        fields["evidence_1"] = private_two.evidence_key
    elif kind == "duplicate":
        fields["evidence_2"] = allowed.evidence_key
    elif kind == "fifth":
        # The typed API is bounded even if the browser exposes only four slots.
        with pytest.raises(ValidationError):
            from coc_runner.domain.investigator_notebook import InvestigatorNotebookRequest
            InvestigatorNotebookRequest(actor_id="investigator-1", expected_state_version=3,
                title="疑问", text="内容", evidence_selections=[{"evidence_key":allowed.evidence_key}] * 5)
        return
    else:
        fields["evidence_relation_1"] = "confirmed_world_truth"
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    response = _save(client, **fields)
    assert response.status_code in {400, 422}
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before
    assert "另一个人的私密线索。" not in response.text and SECRET not in response.text
    assert "你的输入仍在下方" in response.text


def test_stale_form_retains_safe_selection_without_automatically_resubmitting(client: TestClient) -> None:
    seed_evidence(client)
    source = _catalog(client)[0]
    version = _state(client).state_version
    assert _linked_save(client, [source], title="第一份记录").status_code == 200
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    response = _linked_save(client, [source], title="仍未提交的推理", expected_state_version=str(version))
    assert response.status_code == 409
    assert "仍未提交的推理" in response.text
    assert f'value="{source.evidence_key}" selected' in response.text
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_evidence_snapshots_never_silently_follow_a_correction_and_can_be_explicitly_replaced(client: TestClient) -> None:
    seed_evidence(client)
    old = _catalog(client)[0]
    assert _linked_save(client, [old], relations=["supports"]).status_code == 200
    entry = _notes(client)[0]
    session = _state(client)
    session.scenario.clues[0].text = "Keeper 更正：登记的两点只是抄写时间，并非搬运时间。"
    version = session.state_version
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=version, reason="qa_corrected_source")
    new = _catalog(client)[0]
    assert old.evidence_key != new.evidence_key
    assert _linked_save(client, [old], note_id=entry["note_id"], text="保留原依据，等待核对。").status_code == 200
    revised = _notes(client)[0]
    assert revised["revisions"][-1]["evidence_links"][0]["text"] == LEDGER
    edit_page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1", params={"notebook_edit_id":entry["note_id"]})
    assert "已保留的旧记录" in edit_page.text
    assert _linked_save(client, [new], relations=["contradicts"], note_id=entry["note_id"] , text="明确改用更正后的依据。").status_code == 200
    assert [rev["evidence_links"][0]["text"] for rev in _notes(client)[0]["revisions"]] == [LEDGER, LEDGER, new.text]


def test_legacy_edit_preserves_links_but_explicit_empty_selection_removes_only_latest_links(client: TestClient) -> None:
    seed_evidence(client)
    assert _linked_save(client, [_catalog(client)[0]]).status_code == 200
    note_id = _notes(client)[0]["note_id"]
    assert _save(client, note_id=note_id, text="旧客户端只修订文字。").status_code == 200
    assert len(_notes(client)[0]["revisions"][-1]["evidence_links"]) == 1
    assert _save(client, note_id=note_id, text="明确移除关联。", evidence_form_present="true").status_code == 200
    revisions = _notes(client)[0]["revisions"]
    assert "evidence_links" not in revisions[-1] and len(revisions[0]["evidence_links"]) == 1


def test_cross_case_notes_preserve_original_evidence_without_rebinding_reused_ids(client: TestClient) -> None:
    seed_evidence(client)
    original = _catalog(client)[0]
    assert _linked_save(client, [original]).status_code == 200
    note_id = _notes(client)[0]["note_id"]
    resolved = _resolve(client, SOURCE_ID)
    child = _follow_up(client, resolved, scenario=_returning_scenario())
    sid = child["session_id"]
    _activate(client, child)
    current = _state(client, sid)
    assert current.scenario.clues[0].clue_id == original.source_id
    current.scenario.clues[0].status = ClueProgressState.DISCOVERED
    current.scenario.clues[0].visibility_scope = VisibilityScope.PUBLIC
    current.scenario.clues[0].text = "本案重新核对的登记时间；同 ID 不代表与上案同一份材料。"
    version = current.state_version
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=version, reason="qa_new_case_same_clue_id")
    assert _catalog(client, sid=sid)[0].evidence_key != original.evidence_key
    copied = _notes(client, session_id=sid)[0]
    assert copied["revisions"][0]["evidence_links"][0]["source_session_id"] == SOURCE_ID
    assert _linked_save(client, [original], note_id=note_id, session_id=sid, text="继续追问上案的登记时间。").status_code == 200
    latest = _notes(client, session_id=sid)[0]["revisions"][-1]
    assert latest["evidence_links"][0]["text"] == LEDGER
    assert "前案：雾港钟声" in client.get(f"/app/sessions/{sid}/investigator/investigator-1").text


def test_real_network_roles_cannot_edit_another_investigators_evidence_notes(client: TestClient) -> None:
    seed_evidence(client)
    app = client.app
    with _network_client(app) as peer:
        assert peer.get(f"/app/sessions/{SOURCE_ID}/join").status_code == 200
        assert peer.post(f"/app/sessions/{SOURCE_ID}/join", data={"code":app.state.session_role_access.code_for(SOURCE_ID,"investigator-2")}, headers={"origin":LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        before = app.state.session_service.snapshot_session(SOURCE_ID)
        response = peer.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1/notebook",
            data={"title":"伪造", "text":"越权关联", "expected_state_version":before["state_version"]},
            headers={"origin":LOCAL_ORIGIN})
        assert response.status_code == 403
        assert app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_old_data_and_safe_snapshot_rendering_keep_their_boundaries() -> None:
    revision = NotebookRevision(title="旧笔记", text="旧内容", status="question",
        session_id=SOURCE_ID, created_at=datetime.now(timezone.utc))
    assert "evidence_links" not in revision.model_dump()
    source = NotebookEvidenceSource(source_session_id=SOURCE_ID, source_scenario_title="本案",
        kind="clue", source_id="same-clue", title='<img src="https://evil.invalid">',
        text="<script>not executable</script>", source_status="discovered")
    link = NotebookEvidenceLink(**source.model_dump(), relation="supports")
    assert source.evidence_key == link.evidence_key
    selection = NotebookEvidenceSelection(evidence_key=source.evidence_key, relation="contradicts")
    assert resolve_notebook_evidence([selection], [source], [])[0].relation == "contradicts"
    entry = InvestigatorNotebookEntry(note_id="note-escaped", actor_id="investigator-1", source_session_id=SOURCE_ID,
        source_scenario_title="本案", revisions=[revision.model_copy(update={"evidence_links":[link]})])
    body = _body(entry, SOURCE_ID)
    assert '<script>' not in body and '<img' not in body
    assert '&lt;script&gt;' in body and '&lt;img' in body


def test_notebook_excerpt_approval_never_grants_linked_private_evidence_to_recipients(client: TestClient) -> None:
    seed_evidence(client)
    assert _linked_save(client, [_catalog(client)[1], _catalog(client)[-1]]).status_code == 200
    pending = request_share(client)
    assert pending.source_snapshot.evidence_links[0].text == PRIVATE
    decide_share(client, pending.share_id)
    for actor in ["investigator-2", "investigator-3", "investigator-4"]:
        payload = json.dumps(_investigator_state(client, SOURCE_ID, actor), ensure_ascii=False)
        assert PRIVATE not in payload and QUOTE not in payload and "evidence_links" not in payload


def test_partial_public_information_is_not_offered_as_a_full_clue_snapshot(client: TestClient) -> None:
    seed_evidence(client)
    session = _state(client)
    session.scenario.clues[0].status = ClueProgressState.PARTIALLY_UNDERSTOOD
    assert LEDGER not in " ".join(source.text for source in available_notebook_evidence(session, "investigator-1"))


def test_large_notebook_does_not_repeat_the_full_evidence_picker_per_entry(client: TestClient) -> None:
    seed_evidence(client)
    source = _catalog(client)[0]
    for index in range(8):
        assert _linked_save(client, [source], title=f"推理 {index}").status_code == 200
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert page.text.count('aria-label="依据 1"') == 1
    assert page.text.count("为本条笔记选择 / 更新关联依据") == 8
    note_id = _notes(client)[3]["note_id"]
    editor = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1", params={"notebook_edit_id":note_id})
    assert editor.text.count('aria-label="依据 1"') == 2


@pytest.mark.parametrize("fields", [
    {"evidence_1":"0" * 64},
    {"evidence_form_present":"true", "evidence_5":"0" * 64},
])
def test_incomplete_or_overlong_browser_forms_are_rejected_without_silent_loss(client: TestClient, fields: dict[str, str]) -> None:
    seed_evidence(client)
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    response = _save(client, **fields)
    assert response.status_code == 400
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


@pytest.mark.parametrize("legacy_canonical_missing", [False, True])
def test_note_save_does_not_persist_read_projection_repairs(client: TestClient, legacy_canonical_missing: bool) -> None:
    seed_evidence(client)
    service = client.app.state.session_service
    if legacy_canonical_missing:
        session = _state(client)
        session.canonical_state = None
        version = session.state_version
        session.state_version += 1
        service.repository.save(session, expected_version=version, reason="qa_legacy_without_canonical")
    before = _state(client).model_dump(mode="json")
    source = _catalog(client)[0]
    assert _linked_save(client, [source]).status_code == 200
    after = _state(client).model_dump(mode="json")
    for key in before.keys() - {"state_version", "updated_at", "audit_log", "investigator_notebooks"}:
        assert before[key] == after[key], key
