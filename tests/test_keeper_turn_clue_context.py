from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from fastapi.testclient import TestClient

from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.application.keeper_turn_memory import build_turn_clue_memory
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from tests.helpers import make_participant
from tests.test_fog_harbor_multi_investigator_round import _snapshot
from tests.test_keeper_local_turn_draft import Provider


def _start(client: TestClient, *, query: str, partial: bool = False, long_text: bool = False,
           private_action: bool = False) -> str:
    scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    additions = [{
        "clue_id": f"clue.context-{i}", "title": f"码头旧目录第{i}册", "text": f"这是第{i}册已经可见的目录材料。",
        "status": "discovered", "last_updated_at": (now + timedelta(days=i)).isoformat(),
    } for i in range(9)]
    additions[7].update(title="夜班簿边页", text="边页写着港务编号 ZX91；这是线索原文，不是对邮差行踪的最终结论。",
                        status="partially_understood" if partial else "discovered")
    if long_text:
        additions[7]["text"] = "早先的目录抄录。" * 150 + additions[7]["text"] + "\n末尾提醒：编号存在涂改，尚未核实。"
    additions += [{"clue_id": "clue.context-private", "title": "ZX91 独有材料", "text": "仅林越知道的编号秘密",
                   "status": "private_to_actor", "visibility_scope": "investigator_private", "visible_to": ["investigator-1"],
                   "last_updated_at": (now + timedelta(days=20)).isoformat()},
                  {"clue_id": "clue.context-hidden", "title": "ZX91 隐藏材料", "text": "尚未发现的编号秘密",
                   "status": "undiscovered"}]
    scenario["clues"].extend(additions)
    result = client.post("/sessions/start", json={
        "session_id": "session-clue-context", "keeper_id": "keeper-clue-context", "keeper_name": "线索检索 Keeper",
        "scenario": scenario, "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in (1, 2)],
    })
    assert result.status_code == 201, result.text
    sid = result.json()["session_id"]
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id="keeper-clue-context", expected_state_version=_snapshot(client, sid)["state_version"],
        target_status=SessionStatus.ACTIVE,
    ))
    submitted = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "action_text": query, "expected_state_version": _snapshot(client, sid)["state_version"],
        "private_action": "true" if private_action else "false",
    }, follow_redirects=False)
    assert submitted.status_code == 303
    return sid


def _generate(client: TestClient, sid: str, *, allow_private: bool = False) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(sid)
    source = inspect_player_turn(session).source_actions[0]
    provider = Provider()
    before = _snapshot(client, sid)
    result = client.app.state.keeper_turn_draft_service.prepare(sid, KeeperTurnDraftRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        source_player_action_id=source.action_id, authorize_local_generation=True,
    ), LocalLLMService(provider, enabled=True))
    after = _snapshot(client, sid)
    assert len(provider.calls) == 1 and not any(result.draft_action.effects.model_dump().values())
    for field in ("scenario", "canonical_state", "character_states", "authoritative_actions"):
        assert before[field] == after[field]
    prompt = provider.calls[0]["user_prompt"]
    assert ("仅林越知道的编号秘密" in prompt) == allow_private
    assert "尚未发现的编号秘密" not in prompt
    return json.JSONDecoder().raw_decode(prompt.split("上下文 JSON：", 1)[1].lstrip())[0]


def test_later_relevant_clue_not_lost_after_first_six_known_materials(client: TestClient) -> None:
    sid = _start(client, query="我与同伴核对夜班簿边页的港务编号 ZX91，询问还缺什么佐证。")
    clues = _generate(client, sid)["known_clues"]
    assert len(clues) <= 6
    assert any(clue["title"] == "夜班簿边页" for clue in clues)


def test_partial_understanding_is_not_presented_as_fully_verified_fact(client: TestClient) -> None:
    sid = _start(client, query="我与同伴再次核对夜班簿边页。", partial=True)
    clues = _generate(client, sid)["known_clues"]
    clue = next(item for item in clues if item["title"] == "夜班簿边页")
    assert clue["status"] == "partially_understood"
    assert "部分" in clue["status_label"]


def test_long_clue_excerpt_contains_requested_identifier_and_marks_omission(client: TestClient) -> None:
    sid = _start(client, query="我核对港务编号 ZX91 的涂改，想先确认原文。", long_text=True)
    clues = _generate(client, sid)["known_clues"]
    clue = next(item for item in clues if item["title"] == "夜班簿边页")
    assert "ZX91" in clue["text"] and "尚未核实" in clue["text"]
    assert clue["text_is_excerpt"] is True and len(clue["text"]) <= 600


def test_unrelated_query_uses_recent_known_material_not_fixed_initial_slice(client: TestClient) -> None:
    sid = _start(client, query="我暂时整理手头材料。")
    clues = _generate(client, sid)["known_clues"]
    assert any(clue["clue_id"] == "clue.context-8" for clue in clues)
    assert all(clue["clue_id"] not in {"clue.context-private", "clue.context-hidden"} for clue in clues)


def test_private_source_uses_own_material_without_changing_audience(client: TestClient) -> None:
    sid = _start(client, query="我独自核对 ZX91 独有材料，不向同伴公开。", private_action=True)
    clues = _generate(client, sid, allow_private=True)["known_clues"]
    assert any(clue["clue_id"] == "clue.context-private" for clue in clues)
    draft = client.app.state.session_service.repository.get(sid).draft_actions[-1]
    assert draft.visibility_scope.value == "investigator_private" and draft.visible_to == ["investigator-1"]


def test_empty_audience_is_not_a_vacuously_public_projection(client: TestClient) -> None:
    sid = _start(client, query="我核对夜班簿。")
    session = client.app.state.session_service.repository.get(sid)
    source = inspect_player_turn(session).source_actions[0]
    assert build_turn_clue_memory(session, source, []) == []


def test_selection_is_stable_under_input_reordering_and_legacy_naive_dates(client: TestClient) -> None:
    sid = _start(client, query="我核对港务编号 ZX91。")
    session = client.app.state.session_service.repository.get(sid)
    source = inspect_player_turn(session).source_actions[0]
    before = session.model_dump_json()
    expected = build_turn_clue_memory(session, source, ["investigator-1", "investigator-2"])
    copied = session.model_copy(deep=True)
    copied.scenario.clues.reverse()
    for clue in copied.scenario.clues:
        clue.last_updated_at = clue.last_updated_at.replace(tzinfo=None)
    assert build_turn_clue_memory(copied, source, ["investigator-2", "investigator-1"]) == expected
    assert session.model_dump_json() == before
    assert all(set(clue) == {"clue_id", "title", "text", "status", "status_label", "text_is_excerpt"} for clue in expected)
