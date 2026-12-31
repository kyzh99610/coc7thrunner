from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.archived_clue_reference import (
    archived_clue_action_reference, archived_clue_source, archived_clue_sources,
)
from coc_runner.domain.models import (
    ClueProgressState, InvestigatorCaseMemory, ScenarioClue, SessionState, VisibilityScope,
)
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form


def _seed_known_evidence(client: TestClient, source_id: str, clues: list[ScenarioClue]) -> SessionState:
    repository = client.app.state.session_service.repository
    source = repository.get(source_id)
    before = source.state_version
    source.scenario.clues.extend(clues)
    for clue in clues:
        for actor in clue.visible_to:
            source.character_states[actor].clue_ids.append(clue.clue_id)
    source.state_version += 1
    repository.save(source, reason="synthetic_prior_case_evidence", expected_version=before)
    return repository.get(source_id)


def _private(clue_id: str, body: str, actors: list[str]) -> ScenarioClue:
    return ScenarioClue(
        clue_id=clue_id, title="未编号的潮汐抄本", text=body,
        status=ClueProgressState.PRIVATE_TO_ACTOR,
        visibility_scope=VisibilityScope.SHARED_SUBSET if len(actors) > 1 else VisibilityScope.INVESTIGATOR_PRIVATE,
        visible_to=actors, owner_actor_ids=actors, discovered_by=actors,
    )


@pytest.mark.parametrize("identical_text", [False, True])
def test_colliding_legacy_summaries_follow_the_source_clue_and_exact_audience(
    client: TestClient, identical_text: bool,
) -> None:
    sid = _completed_source(client, count=4)
    shared_pages = "潮水经过石阶时，值班员记下了时间。" * 45
    first = _private("clue-tide-copy-a", shared_pages + "第一份只由两人核对。", ["investigator-1", "investigator-3"])
    second = _private("clue-tide-copy-b", first.text if identical_text else shared_pages + "第二份有另一道签名。",
                      ["investigator-1", "investigator-2"])
    source = _seed_known_evidence(client, sid, [first, second])
    service = client.app.state.session_service
    form = _form(client, sid) | {
        "roster_investigator-4": "retire", "retirement_reason_investigator-4": "回港后交班。",
        "replacement_1_name": "新来的值班员", "replacement_1_luck": "47", "roster_change_confirmed": "true",
    }
    child_id = _create_follow_up(client, sid, form)
    child = service.repository.get(child_id)
    assert service.repository.get(sid) == source
    assert not child.character_states[child.continuity.new_actor_ids[0]].case_memory_history
    assert all(not state.clue_ids for state in child.character_states.values())
    memory, = child.character_states["investigator-1"].case_memory_history
    a, b = memory.known_clues[-2:]
    assert a.archive_ref != b.archive_ref
    assert UUID(hex=a.archive_ref).version == UUID(hex=b.archive_ref).version == 4
    assert all(clue.clue_id not in memory.model_dump_json() for clue in (first, second))
    assert a.title == b.title and a.summary == b.summary
    assert (a.full_text, b.full_text) == (first.text, second.text)
    ref_a, ref_b = archived_clue_sources([memory])[-2:]
    assert ref_a.reference_key != ref_b.reference_key
    for ref, own_witness, excluded in ((ref_a, "investigator-3", "investigator-2"), (ref_b, "investigator-2", "investigator-3")):
        material, audience = archived_clue_action_reference(
            child, actor_id="investigator-1", reference_key=ref.reference_key,
            candidate_witness_ids=list(child.character_states),
        )
        assert material == ref and audience == ["investigator-1", own_witness]
        with pytest.raises(ValueError, match="你不知道这条旧线索，请从自己的档案里重新选。"):
            archived_clue_action_reference(child, actor_id=excluded, reference_key=ref.reference_key, candidate_witness_ids=[])
    html = client.get(f"/app/sessions/{child_id}/investigator/investigator-1/case-history").text
    assert all(f"archived_clue_key={ref.reference_key}" in html for ref in (ref_a, ref_b))
    peer = client.get(f"/app/sessions/{child_id}/investigator/investigator-2/case-history").text
    assert f"archived_clue_key={ref_b.reference_key}" in peer and f"archived_clue_key={ref_a.reference_key}" not in peer
    assert SessionState.model_validate_json(child.model_dump_json()) == child


def test_keep_improvised_clues_past_the_authoring_limit(client: TestClient) -> None:
    sid = _completed_source(client)
    clues = [ScenarioClue(
        clue_id=f"clue-continued-{n}", title=f"第 {n} 条公开登记", text=f"在旧案核对的正文 {n}。",
        status=ClueProgressState.SHARED_WITH_PARTY, visibility_scope=VisibilityScope.PUBLIC,
    ) for n in range(65)]
    _seed_known_evidence(client, sid, clues)
    child_id = _create_follow_up(client, sid, _form(client, sid))
    child = client.app.state.session_service.repository.get(child_id)
    first, second = (child.character_states[f"investigator-{i}"].case_memory_history[-1] for i in (1, 2))
    assert len(first.known_clues) == 66 and len(second.known_clues) == 65
    assert len({clue.archive_ref for clue in second.known_clues}) == 65
    assert [clue.title for clue in second.known_clues] == [clue.title for clue in clues]
    assert all(clue.clue_id not in second.model_dump_json() for clue in clues)
    assert all(not state.clue_ids for state in child.character_states.values())


def test_legacy_summary_link_keeps_its_identifier() -> None:
    reference = archived_clue_source(
        {"source_session_id": "session-legacy-table", "scenario_title": "旧案", "resolved_at": "2026-03-01T00:00:00Z"},
        {"title": "码头日志", "summary": "第一班船还没到。"},
    )
    assert reference is not None
    assert "archive_ref" not in reference.model_dump(mode="json")
    assert reference.reference_key == "47d1165099726066e3465daf9f587d7b98b86ca35071368cee0d503bd4193f0e"


def test_one_source_clue_cannot_be_archived_twice_under_different_titles() -> None:
    clue = {"archive_ref": "ba57ed8b5cdc4d609db7c680a9728001", "title": "同一份证据", "summary": "见原件。"}
    with pytest.raises(ValidationError, match="known clues must be unique"):
        InvestigatorCaseMemory.model_validate({
            "source_session_id": "session-legacy-table", "campaign_sequence_number": 1,
            "scenario_id": "scenario-tide", "scenario_title": "旧案", "conclusion_title": "抵岸",
            "outcome": "resolved", "public_epilogue": "船已抵岸。", "resolved_at": "2026-03-01T00:00:00Z",
            "known_clues": [clue, clue | {"title": "改名不代表第二份材料"}],
        })
