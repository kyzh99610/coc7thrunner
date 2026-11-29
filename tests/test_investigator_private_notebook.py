from __future__ import annotations

import json
from copy import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.domain.draft_review_context import draft_context_version_drift
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_notebook import (
    InvestigatorNotebookEntry, InvestigatorNotebookRequest, NotebookRevision,
    revise_notebook,
)
from coc_runner.domain.models import PlayerActionRequest, SessionStartRequest, SessionState
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_campaign_world_memory import (
    SOURCE_ID, _follow_up, _resolve, _start_source,
)
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE = "我怀疑第三夜的账册有第二份，但这尚未证实。"


def _snapshot(client: TestClient, session_id: str = SOURCE_ID) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _save(
    client: TestClient, *, actor: str = "investigator-1", session_id: str = SOURCE_ID,
    note_id: str | None = None, **overrides: str,
):
    payload = {
        "expected_state_version": str(_snapshot(client, session_id)["state_version"]),
        "title": "账册疑问", "text": PRIVATE, "status": "question", **overrides,
    }
    url = f"/app/sessions/{session_id}/investigator/{actor}/notebook" + (f"/{note_id}" if note_id else "")
    if client.base_url.host != "testserver":
        return client.post(url, data=payload)
    # In-process self-play switches actors; real-network tests must use actual join cookies.
    name = session_role_cookie_name(session_id)
    previous = [copy(cookie) for cookie in client.cookies.jar if cookie.name == name]
    if previous:
        del client.cookies[name]
    access = client.app.state.session_role_access
    if access.is_protected(session_id) and actor.startswith("investigator-"):
        client.cookies.set(name, f"{actor}.{access.code_for(session_id, actor)}", domain="testserver.local")
    try:
        return client.post(url, data=payload)
    finally:
        if any(cookie.name == name for cookie in client.cookies.jar):
            del client.cookies[name]
        for cookie in previous:
            client.cookies.jar.set_cookie(cookie)


def _notes(client: TestClient, actor: str = "investigator-1", session_id: str = SOURCE_ID) -> list[dict]:
    return _snapshot(client, session_id).get("investigator_notebooks", {}).get(actor, [])


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_notes_are_separate_from_turns_facts_reviews_rules_and_character_memory(client: TestClient, count: int) -> None:
    _start_source(client, participant_count=count)
    service = client.app.state.session_service
    service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-1", action_text="我追问旅店账册的保管人。",
        expected_state_version=_snapshot(client)["state_version"],
    ))
    before = _snapshot(client)
    for i in range(1, count + 1):
        assert _save(client, actor=f"investigator-{i}", text=f"个人疑问{i}：{PRIVATE}").status_code == 200
    after = _snapshot(client)
    for key in before.keys() - {"state_version", "updated_at", "audit_log", "investigator_notebooks"}:
        assert after[key] == before[key], key
    assert after["state_version"] == before["state_version"] + count
    assert len(inspect_player_turn(service.repository.get(SOURCE_ID)).source_actions) == 1
    assert all(log["action"] == "investigator_note_saved" for log in after["audit_log"][-count:])
    assert PRIVATE not in json.dumps(after["audit_log"], ensure_ascii=False)
    assert len(after["investigator_notebooks"]) == count
    assert "保存笔记（不提交行动）" in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text


def test_private_views_and_public_pages_do_not_expose_other_players_notes(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    for i in range(1, 5):
        assert _save(client, actor=f"investigator-{i}", text=f"专属笔记{i}：{PRIVATE}").status_code == 200
    for i in range(1, 5):
        actor = f"investigator-{i}"
        view = _investigator_state(client, SOURCE_ID, actor)
        assert set(view["visible_investigator_notebooks"]) == {actor}
        page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{actor}").text
        for j in range(1, 5):
            assert (f"专属笔记{j}" in page) is (j == i)
    keeper = client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    assert all(f"专属笔记{i}" in keeper for i in range(1, 5))
    section = keeper.split('id="keeper-investigator-notebooks"', 1)[1].split("</article>", 1)[0]
    assert "<form" not in section
    for path in (f"/app/sessions/{SOURCE_ID}", f"/app/sessions/{SOURCE_ID}/recap", "/app/knowledge"):
        page = client.get(path)
        assert page.status_code == 200
        assert PRIVATE not in page.text


def test_notes_are_not_automatically_included_in_any_ai_context(client: TestClient) -> None:
    _start_source(client)
    assert _save(client).status_code == 200
    builder = AiTurnContextBuilder(client.app.state.session_service)
    for role, actor in ((AiTableRole.KEEPER, None), (AiTableRole.PLAYER, "investigator-1"), (AiTableRole.PLAYER, "investigator-2")):
        context = builder.build_context(SOURCE_ID, role=role, actor_id=actor).to_stable_json()
        assert PRIVATE not in context
        assert "investigator_notebooks" not in context


def test_edit_keeps_original_revision_and_only_changes_owner_notebook(client: TestClient) -> None:
    _start_source(client)
    assert _save(client).status_code == 200
    assert _save(client, actor="investigator-2", text="另一个人的疑问。").status_code == 200
    before = _snapshot(client)
    note_id = _notes(client)[0]["note_id"]
    assert _save(client, note_id=note_id, title="修正后的想法", text="  先核对账册\n再询问目击者。  ", status="hypothesis").status_code == 200
    after = _snapshot(client)
    note = _notes(client)[0]
    assert note["revisions"][:-1] == before["investigator_notebooks"]["investigator-1"][0]["revisions"]
    assert note["revisions"][-1]["text"] == "先核对账册\n再询问目击者。"
    assert note["revisions"][-1]["language_preference"] == "zh-CN"
    assert after["investigator_notebooks"]["investigator-2"] == before["investigator_notebooks"]["investigator-2"]
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
    assert "查看旧版本（1）" in page and PRIVATE in page and "个人猜想" in page
    assert 'style="white-space:pre-wrap;overflow-wrap:anywhere"' in page
    assert _save(client, note_id=note_id, text="暂时无法核对，不视为事实。", status="closed").status_code == 200
    assert _notes(client)[0]["revisions"][-1]["status"] == "closed"


@pytest.mark.parametrize("overrides,status", [
    ({"title": " "}, 400), ({"text": "\n "}, 400), ({"title": "x" * 81}, 400),
    ({"text": "x" * 1201}, 400), ({"status": "verified_fact"}, 400),
    ({"expected_state_version": "0"}, 400), ({"expected_state_version": "1"}, 409),
    ({"expected_state_version": "invalid"}, 400),
])
def test_invalid_save_is_atomic_and_retains_unsaved_input(client: TestClient, overrides: dict, status: int) -> None:
    _start_source(client)
    before = _snapshot(client)
    response = _save(client, **overrides)
    assert response.status_code == status
    assert _snapshot(client) == before
    assert "这次笔记尚未保存" in response.text


def test_stale_edit_preserves_input_but_never_overwrites_newer_content(client: TestClient) -> None:
    _start_source(client)
    assert _save(client).status_code == 200
    note_id = _notes(client)[0]["note_id"]
    version = _snapshot(client)["state_version"]
    assert _save(client, note_id=note_id, text="已保存的新版本。").status_code == 200
    before = _snapshot(client)
    draft = "另一标签页的未保存长段落。"
    response = _save(client, note_id=note_id, text=draft, expected_state_version=str(version))
    assert response.status_code == 409 and draft in response.text
    assert "已保存的新版本" in response.text
    assert _snapshot(client) == before
    assert _save(client, note_id=note_id, text=draft).status_code == 200
    assert len(_notes(client)[0]["revisions"]) == 3


def test_unowned_unknown_and_duplicate_note_edits_do_not_write(client: TestClient) -> None:
    _start_source(client)
    assert _save(client).status_code == 200
    note_id = _notes(client)[0]["note_id"]
    before = _snapshot(client)
    assert _save(client, actor="investigator-2", note_id=note_id).status_code == 400
    assert _save(client, note_id="unknown-note").status_code == 400
    assert _save(client, note_id=note_id).status_code == 400
    assert _save(client).status_code == 400
    assert _save(client, actor="unknown-investigator").status_code in {400, 404}
    assert _snapshot(client) == before


def test_concurrent_and_replayed_submission_save_exactly_once(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    request = InvestigatorNotebookRequest(actor_id="investigator-1", expected_state_version=_snapshot(client)["state_version"], title="账册疑问", text=PRIVATE)
    def save(_: int) -> str:
        try:
            service.save_investigator_notebook(SOURCE_ID, request)
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == ["conflict", "saved"]
    with pytest.raises(ConflictError):
        service.save_investigator_notebook(SOURCE_ID, request)
    assert len(_notes(client)) == 1


def test_remote_owner_can_save_but_other_role_and_cross_origin_cannot(client: TestClient) -> None:
    _start_source(client)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-1"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _save(player).status_code == 200
        before = _snapshot(client)
        assert _save(player, actor="investigator-2").status_code == 403
        assert PRIVATE not in player.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2").text
        player.headers["origin"] = "http://invalid.example"
        assert _save(player, text="跨源修改。").status_code == 403
        assert _snapshot(client) == before
    with _network_client(client.app) as keeper:
        keeper.get(f"/app/sessions/{SOURCE_ID}/join")
        assert keeper.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "keeper"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        keeper.headers["origin"] = LOCAL_ORIGIN
        assert _save(keeper, text="Keeper 不代写玩家猜想。").status_code == 403
        assert _snapshot(client) == before


def test_planned_session_notes_are_human_owned_and_ai_cannot_forge_one(client: TestClient) -> None:
    service = client.app.state.session_service
    service.start_session(SessionStartRequest.model_validate({
        "session_id": SOURCE_ID, "keeper_name": "笔记 Keeper",
        "scenario": build_fog_harbor_bells_scenario().model_dump(mode="json"),
        "participants": [make_participant("investigator-1", "林舟"), make_participant("ai-1", "AI 队友", kind="ai")],
    }))
    assert _snapshot(client)["status"] == "planned"
    assert _save(client).status_code == 200
    before = _snapshot(client)
    with pytest.raises(PermissionError):
        service.save_investigator_notebook(SOURCE_ID, InvestigatorNotebookRequest(
            actor_id="ai-1", expected_state_version=before["state_version"], title="AI 代写", text=PRIVATE,
        ))
    assert _snapshot(client) == before


def test_notebook_save_is_durable_and_included_in_explicit_keeper_rollback(client: TestClient) -> None:
    _start_source(client)
    assert _save(client).status_code == 200
    target = _snapshot(client)
    note_id = _notes(client)[0]["note_id"]
    assert _save(client, note_id=note_id, text="错误修订，Keeper 显式回滚。").status_code == 200
    current = _snapshot(client)
    response = client.post(f"/sessions/{SOURCE_ID}/rollback", json={
        "target_version": target["state_version"], "expected_state_version": current["state_version"],
    })
    assert response.status_code == 200, response.text
    assert _notes(client) == target["investigator_notebooks"]["investigator-1"]
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _notes(restarted) == _notes(client)


def test_notes_survive_restart_and_three_follow_up_sessions_without_rewriting_parents(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    for i in range(1, 5):
        assert _save(client, actor=f"investigator-{i}", text=f"私人续案问题{i}。").status_code == 200
    original = _notes(client)[0]
    sid = SOURCE_ID
    for sequence in range(3):
        completed = _resolve(client, sid)
        assert _save(client, session_id=sid, text="结束后不改写旧案。").status_code == 400
        child = _activate(client, _follow_up(client, completed, scenario=_returning_scenario(suffix=f"notebook-{sequence}")))
        next_sid = child["session_id"]
        with TestClient(create_app(client.app.state.settings)) as restarted:
            assert _snapshot(restarted, next_sid) == child
            for i in range(1, 5):
                view = _investigator_state(restarted, next_sid, f"investigator-{i}")
                assert set(view["visible_investigator_notebooks"]) == {f"investigator-{i}"}
            assert _save(restarted, session_id=next_sid, note_id=original["note_id"], text=f"续案第{sequence + 1}次修订。").status_code == 200
        assert _snapshot(client, sid) == completed
        assert _notes(client, session_id=next_sid)[0]["source_session_id"] == SOURCE_ID
        assert _notes(client, session_id=next_sid)[0]["revisions"][0] == original["revisions"][0]
        sid = next_sid
    assert len(_notes(client, session_id=sid)[0]["revisions"]) == 4


def test_legacy_schema_is_compatible_and_rejects_forged_ownership_or_effects(client: TestClient) -> None:
    _start_source(client)
    legacy = _snapshot(client)
    assert SessionState.model_validate(legacy).investigator_notebooks == {}
    assert "investigator_notebooks" not in legacy
    assert _save(client).status_code == 200
    payload = _snapshot(client)
    note = payload["investigator_notebooks"]["investigator-1"][0]
    for actor in ("keeper-world-memory", "unknown-investigator", "investigator-2"):
        with pytest.raises(ValidationError):
            SessionState.model_validate({**payload, "investigator_notebooks": {actor: [note]}})
    with pytest.raises(ValidationError):
        SessionState.model_validate({**payload, "investigator_notebooks": {"investigator-1": [note, note]}})
    with pytest.raises(ValidationError):
        InvestigatorNotebookRequest(actor_id="investigator-1", expected_state_version=1, title="疑问", text=PRIVATE, effects={"reveal_clue": True})
    with pytest.raises(ValidationError):
        InvestigatorNotebookEntry.model_validate({**note, "source_session_id": "forged"})


def test_limits_preserve_existing_entries_revisions_and_chronology() -> None:
    now = datetime.now(timezone.utc)
    request = InvestigatorNotebookRequest(actor_id="investigator-1", expected_state_version=1, title="问题", text=PRIVATE)
    _, entry = revise_notebook([], request, note_id=None, session_id="source", scenario_title="原案", language_preference="zh-CN", now=now)
    entries = [entry.model_copy(update={"note_id": f"note-{i}"}, deep=True) for i in range(128)]
    before = [item.model_dump() for item in entries]
    with pytest.raises(ValueError, match="128"):
        revise_notebook(entries, request, note_id=None, session_id="source", scenario_title="原案", language_preference="zh-CN", now=now)
    assert [item.model_dump() for item in entries] == before
    revisions = [NotebookRevision(title=f"问题{i}", text=PRIVATE, session_id="source", created_at=now + timedelta(seconds=i)) for i in range(32)]
    capped = InvestigatorNotebookEntry(**{**entry.model_dump(), "revisions": revisions})
    with pytest.raises(ValueError, match="32"):
        revise_notebook([capped], request, note_id=capped.note_id, session_id="source", scenario_title="原案", language_preference="zh-CN", now=now + timedelta(minutes=1))
    for invalid in (list(reversed(revisions)), [revisions[0].model_copy(update={"created_at": now.replace(tzinfo=None)})]):
        with pytest.raises(ValidationError):
            InvestigatorNotebookEntry(**{**entry.model_dump(), "revisions": invalid})


def test_note_html_and_rejected_input_cannot_inject_scripts_or_share_secrets(client: TestClient) -> None:
    _start_source(client)
    attack = '<script>alert("bad")</script><img src="https://invalid.example">'
    assert _save(client, text=attack, title="<script>题目</script>").status_code == 200
    for suffix in ("keeper", "investigator/investigator-1"):
        page = client.get(f"/app/sessions/{SOURCE_ID}/{suffix}").text
        assert attack not in page and "&lt;script&gt;" in page and "&lt;img" in page
    response = _save(client, text=attack, expected_state_version="1")
    assert response.status_code == 409 and attack not in response.text
    assert "&lt;script&gt;" in response.text
    assert attack not in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2").text


def test_four_player_notebooks_do_not_block_keeper_review_multiscene_ending_or_next_case(client: TestClient) -> None:
    from tests.test_keeper_supervised_campaign_world_memory import KEEPER_ID
    from tests.test_keeper_supervised_scenario_resolution import _confirm_fog_harbor_rescue, _play_round, FULL_CONCLUSION_ID
    _start_source(client, participant_count=4)
    beats = (
        ("scene.fog_harbor_dock", "码头", "我沿潮湿脚印检查码头石阶。"),
        ("scene.fog_harbor_inn", "旅店", "我去旅店询问阿岚并核对林守潮未寄出的短信。"),
        ("scene.fog_harbor_inn", "旅店", "我逐项核对第三夜账册缺页和复写纸压痕。"),
        ("scene.fog_harbor_tower_mechanism", "钟楼机械层", "我检查钟锤下的新铜销、钢索和退潮刻度。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "我沿钢索抵达潮洞，回应三短一长信号并寻找林守潮。"),
        ("scene.fog_harbor_tide_cave", "潮洞", "我拆开受潮货签夹层，固定搬运日期、暗号与走私证据。"),
    )
    for index, (scene_id, title, action) in enumerate(beats):
        if _snapshot(client)["current_scene"]["scene_id"] != scene_id:
            moved = client.post(f"/app/sessions/{SOURCE_ID}/keeper/investigator-movement", data={
                "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client)["state_version"]),
                **{f"move_actor__investigator-{i}": "true" for i in range(1, 5)},
                "target_scene_id": scene_id, "public_title": title, "public_summary": "Keeper 确认全队所选调查路线。",
                "reason": "玩家共同选择继续调查。", "transition_confirmed": "true", "keeper_override_confirmed": "true",
            })
            assert moved.status_code == 200
            focused = client.post(f"/app/sessions/{SOURCE_ID}/keeper/scene-focus", data={
                "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client)["state_version"]),
                "actor_id": "investigator-1", "focus_confirmed": "true",
            })
            assert focused.status_code == 200
        for i in range(1, 5):
            assert _save(client, actor=f"investigator-{i}", title=f"第{index + 1}步个人思路", text=f"调查员{i}的私人假设：{action}").status_code == 200
            if i != 1:
                result = client.post(f"/app/sessions/{SOURCE_ID}/investigator/investigator-{i}/action", data={
                    "expected_state_version": str(_snapshot(client)["state_version"]), "action_text": f"我协助核对：{action}",
                }, follow_redirects=False)
                assert result.status_code == 303
        _play_round(client, session_id=SOURCE_ID, keeper_id=KEEPER_ID, investigator_id="investigator-1", action_text=action)
        assert not inspect_player_turn(client.app.state.session_service.repository.get(SOURCE_ID)).source_actions
    _confirm_fog_harbor_rescue(client, session_id=SOURCE_ID, keeper_id=KEEPER_ID)
    before = _snapshot(client)
    assert len(before["progress_state"]["completed_beats"]) == 6
    ending = client.post(f"/sessions/{SOURCE_ID}/keeper/scenario-resolution", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"], "conclusion_id": FULL_CONCLUSION_ID,
        "public_epilogue": "四名调查员完成雾港调查，私人猜想仍未自动成为事实。", "resolution_confirmed": True,
        "override_confirmed": False,
    })
    assert ending.status_code == 201
    completed = _snapshot(client)
    child = _follow_up(client, completed)
    assert child["investigator_notebooks"] == before["investigator_notebooks"]
    assert all(len(entries) == 6 for entries in child["investigator_notebooks"].values())
    assert _snapshot(client) == completed


def test_four_notes_while_waiting_for_keeper_do_not_expire_a_pending_draft(client: TestClient) -> None:
    from tests.test_keeper_supervised_campaign_world_memory import KEEPER_ID
    _start_source(client, participant_count=4)
    service = client.app.state.session_service
    service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-1", action_text="我沿潮湿脚印检查码头石阶。",
        expected_state_version=_snapshot(client)["state_version"],
    ))
    assert client.post(f"/app/sessions/{SOURCE_ID}/keeper/demo-turn-draft", data={
        "expected_state_version": str(_snapshot(client)["state_version"]),
    }, follow_redirects=False).status_code == 303
    pending = next(draft for draft in _snapshot(client)["draft_actions"] if draft["review_status"] == "pending")
    for i in range(1, 5):
        assert _save(client, actor=f"investigator-{i}", text=f"等待 Keeper 时的个人问题{i}。").status_code == 200
    before_review = _snapshot(client)
    assert next(draft for draft in before_review["draft_actions"] if draft["draft_id"] == pending["draft_id"]) == pending
    response = client.post(f"/app/sessions/{SOURCE_ID}/draft-actions/{pending['draft_id']}/review", data={
        "reviewer_id": KEEPER_ID, "decision": "approve", "final_text": pending["draft_text"],
        "expected_state_version": str(before_review["state_version"]), "editor_notes": "只增加了私人猜想，没有改变调查状态。",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text[:500]
    assert next(draft for draft in _snapshot(client)["draft_actions"] if draft["draft_id"] == pending["draft_id"])["review_status"] == "approved"
    assert _snapshot(client)["investigator_notebooks"] == before_review["investigator_notebooks"]
    assert not inspect_player_turn(service.repository.get(SOURCE_ID)).source_actions


@pytest.mark.parametrize("advance_world", [False, True])
def test_private_notes_preserve_ai_draft_context_but_not_world_changes(
    client: TestClient, advance_world: bool,
) -> None:
    from tests.test_keeper_dashboard_ui import KEEPER_ID, _start_keeper_dashboard_session
    from tests.test_supervised_ai_api import _post_ai_step, _keeper_state

    sid = _start_keeper_dashboard_session(client)
    ai = _post_ai_step(client, sid, {"role": "keeper", "mode": "enqueue_review"})
    assert ai.status_code == 200
    assert ai.json()["trace"]["agent_source"] == "deterministic_fake_agent"
    draft_id = ai.json()["draft_id"]
    for index in range(4):
        assert _save(client, session_id=sid, title=f"等待审查的个人笔记{index}", text=PRIVATE).status_code == 200
    if advance_world:
        assert client.post(f"/sessions/{sid}/kp-draft", json={
            "draft_text": "Keeper 改变了后续审查上下文。",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        }).status_code == 202
    before = _snapshot(client, sid)
    pending = next(draft for draft in before["draft_actions"] if draft["draft_id"] == draft_id)
    assert pending["review_status"] == "pending"
    view = _keeper_state(client, sid)
    assert view["canonical_projection"]["keeper_operator_turn_snapshot"]["stale_draft_count"] == 0
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert ("version stale" if advance_world else "version current") in page
    review = client.post(f"/sessions/{sid}/draft-actions/{draft_id}/review", json={
        "reviewer_id": KEEPER_ID, "decision": "approve", "expected_state_version": before["state_version"],
    })
    if advance_world:
        assert review.status_code == 409
        assert review.json()["detail"]["code"] == "stale_ai_provenance"
        assert _snapshot(client, sid) == before
    else:
        assert review.status_code == 200, review.text[:500]
        assert review.json()["authoritative_action"]["draft_id"] == draft_id
        assert _snapshot(client, sid)["investigator_notebooks"] == before["investigator_notebooks"]


def test_only_proven_current_session_notebook_versions_are_context_neutral(client: TestClient) -> None:
    _start_source(client)
    before = _snapshot(client)["state_version"]
    assert _save(client).status_code == 200
    note = _notes(client)[0]
    assert note["revisions"][0]["saved_at_version"] == before + 1
    service = client.app.state.session_service
    session = service.repository.get(SOURCE_ID)
    assert draft_context_version_drift(session, before) == 0
    # Other state writes, unknown legacy saves, future versions and carried history never earn an exemption.
    session.state_version += 3
    assert draft_context_version_drift(session, before) == 3
    revision = session.investigator_notebooks["investigator-1"][0].revisions[0]
    for changes in ({"saved_at_version": None}, {"saved_at_version": session.state_version + 1}, {"session_id": "parent-session"}):
        original = revision.model_dump()
        for key, value in changes.items():
            setattr(revision, key, value)
        assert draft_context_version_drift(session, before) == 4
        for key, value in original.items():
            setattr(revision, key, value)
    session.investigator_notebooks["investigator-1"][0].revisions.append(revision.model_copy(deep=True))
    assert draft_context_version_drift(session, before) == 3
    with pytest.raises(ValidationError):
        InvestigatorNotebookRequest(actor_id="investigator-1", expected_state_version=before,
                                    title="不可伪造版本", text=PRIVATE, saved_at_version=before + 2)
