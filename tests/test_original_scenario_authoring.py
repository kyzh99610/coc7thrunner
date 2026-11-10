from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft, MAX_FORM_BYTES
from coc_runner.config import Settings
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from coc_runner.infrastructure.models import SessionSnapshotRecord
from tests.test_keeper_supervised_clue_discovery_resolution import _declare_and_check, _resolve
from tests.test_keeper_supervised_scene_transition import _transition
from tests.test_keeper_supervised_scenario_resolution import _start_session


def _play_round(client: TestClient, *, session_id: str, keeper_id: str, investigator_id: str, action_text: str) -> None:
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    result = client.post(f"/app/sessions/{session_id}/investigator/{investigator_id}/action", data={
        "action_text": action_text, "expected_state_version": before["state_version"],
    })
    assert result.status_code == 200, result.text
    current = service.snapshot_session(session_id)
    pending = inspect_player_turn(service.repository.get(session_id))
    assert len(pending.source_action_ids) == 1
    page = client.get(f"/app/sessions/{session_id}/keeper")
    selected = re.search(r'name="([^\"]*' + re.escape(pending.source_action_ids[0]) + r')"', page.text)
    assert selected is not None
    result = client.post(f"/app/sessions/{session_id}/keeper/narration", data={
        "operator_id": keeper_id, "visibility_scope": "public", "narration_confirmed": "true",
        "narration_text": "Keeper 确认：调查员的询问得到回应，但仍需核对现场证据。",
        "expected_state_version": current["state_version"], selected.group(1): "true",
    })
    assert result.status_code == 200, result.text
    assert not inspect_player_turn(service.repository.get(session_id)).source_action_ids


def draft_payload() -> dict:
    return {
        "format": "coc-original-scenario/v1", "title": "末班渡轮的空信封",
        "hook": "一位退休邮差请你们查明渡口失踪的挂号信。", "keeper_truth": "隐藏真相标记：邮差用空信封引开追债者。",
        "scenes": [
            {"key": 1, "title": "渡口候船厅", "summary": "雨水落在空长椅上。", "objective": "核对邮差最后露面的时间", "keeper_notes": "秘密入口标记：不要提前说出仓库入口。"},
            {"key": 2, "title": "邮政仓库", "summary": "霉湿的包装绳堆在门边。", "objective": "追查挂号信去向", "keeper_notes": "仓库门可由邮差协助打开。"},
            {"key": 3, "title": "堤岸灯塔", "summary": "灯光照出一条离岸的小艇。", "objective": "决定如何结束调查", "keeper_notes": "不强迫玩家交出信件。"},
        ],
        "clues": [{"key": 1, "title": "双份挂号凭条", "text": "两张凭条时间不同，收件人相同。",
                   "primary_scene": 2, "alternate_scene": 1, "primary_method": "在仓库核对收据",
                   "alternate_method": "在候船厅询问值班员", "fail_forward": "失败仍发现复写痕，但核对需多花一小时。"}],
        "npcs": [{"key": 1, "name": "老陈", "role": "退休邮差", "motive": "NPC 私密动机标记：保护家人。", "boundary": "不供出家人住址。"}],
        "endings": [{"key": 1, "title": "弄清空信封", "outcome": "resolved", "epilogue": "调查员终于辨明了这封信的来历。",
                     "follow_up": "另一个港口传来了回信。", "keeper_notes": "结局私密标记：债主仍未离开。", "required_clues": [1]}],
    }


def form_payload(*, count: int = 2, token: str | None = None) -> dict[str, str]:
    form = draft_form_values(ScenarioAuthoringDraft.model_validate(draft_payload()))
    form.update(start_request_id=token or uuid4().hex, keeper_name="原创 Keeper", authoring_confirmed="true")
    for number in range(1, count + 1):
        form[f"investigator_{number}_name"] = f"调查员 {number}"
    return form


def create(client: TestClient, form: dict[str, str] | None = None) -> str:
    result = client.post("/app/scenarios/create", data=form or form_payload(), follow_redirects=False)
    assert result.status_code == 303, result.text
    return result.headers["location"].split("/")[3]


def test_compile_is_structured_and_keeps_true_two_scene_paths() -> None:
    draft = ScenarioAuthoringDraft.model_validate(draft_payload())
    module = draft.compile("a" * 32)
    restored = ScenarioScaffold.model_validate_json(module.model_dump_json())
    assert export_authored_draft(restored) == draft
    assert restored.start_scene_id.endswith(".scene.1")
    assert len(restored.scenes) == 3
    assert all(clue.visibility_scope.value == "kp_only" for clue in restored.clues)
    assert len(restored.clues[0].alternate_paths) == 2
    assert len([scene for scene in restored.scenes if restored.clues[0].clue_id in scene.linked_clue_ids]) == 2
    assert restored.clues[0].discovery_triggers == []
    assert restored.conclusions[0].required_discovered_clue_ids == [restored.clues[0].clue_id]
    assert module.scenario_id != draft.compile("b" * 32).scenario_id


@pytest.mark.parametrize("mutation", ["one_scene", "unknown_scene", "same_scene", "same_method", "duplicate_key", "missing_fallback", "unknown_clue", "extra_state", "format"])
def test_invalid_module_fails_closed(mutation: str) -> None:
    payload = draft_payload()
    if mutation == "one_scene": payload["scenes"] = payload["scenes"][:1]
    if mutation == "unknown_scene": payload["clues"][0]["primary_scene"] = 8
    if mutation == "same_scene": payload["clues"][0]["alternate_scene"] = 2
    if mutation == "same_method": payload["clues"][0]["alternate_method"] = payload["clues"][0]["primary_method"]
    if mutation == "duplicate_key": payload["scenes"][1]["key"] = 1
    if mutation == "missing_fallback": payload["clues"][0]["fail_forward"] = " "
    if mutation == "unknown_clue": payload["endings"][0]["required_clues"] = [9]
    if mutation == "extra_state": payload["participants"] = [{"secret": "不能导入玩家"}]
    if mutation == "format": payload["format"] = "future/v99"
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)


def test_preview_does_not_write_or_call_provider(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    service = client.app.state.session_service
    def forbidden(*args, **kwargs):
        pytest.fail("preview must not start a session")
    monkeypatch.setattr(service, "start_session", forbidden)
    form = form_payload(count=0)
    result = client.post("/app/scenarios/preview", data=form)
    assert result.status_code == 200, result.text
    assert "末班渡轮的空信封 · 主持手册" in result.text
    assert "隐藏真相标记" in result.text
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["referrer-policy"] == "same-origin"
    assert service.repository.list_sessions() == []


def test_optional_notes_and_npcs_can_be_left_blank(client: TestClient) -> None:
    payload = draft_payload()
    payload["npcs"] = []
    for row in payload["scenes"] + payload["endings"]:
        row["keeper_notes"] = ""
    form = draft_form_values(ScenarioAuthoringDraft.model_validate(payload))
    form.update(start_request_id=uuid4().hex, keeper_name="Keeper", investigator_1_name="调查员", authoring_confirmed="true")
    assert client.post("/app/scenarios/preview", data=form).status_code == 200
    session_id = create(client, form)
    module = client.app.state.session_service.repository.get(session_id).scenario
    assert module.conclusions[0].keeper_notes == []
    assert module.scenes[1].keeper_notes == []
    assert not module.npcs


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_confirmed_form_creates_playable_protected_session(client: TestClient, count: int) -> None:
    form = form_payload(count=count)
    session_id = create(client, form)
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    assert snapshot["status"] == "planned"
    assert len(snapshot["participants"]) == count
    assert client.app.state.session_role_access.is_protected(session_id)
    assert snapshot["scenario"]["authoring_source"] == ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump(mode="json")
    assert "本团主持手册" in client.get(f"/app/sessions/{session_id}/keeper").text
    assert f'href="/app/sessions/{session_id}/keeper/module"' in client.get(f"/app/sessions/{session_id}/keeper").text
    for number in range(1, count + 1):
        view = service.get_session_view(session_id, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR)
        public = view.model_dump_json()
        for secret in ("隐藏真相标记", "秘密入口标记", "NPC 私密动机标记", "结局私密标记", "两张凭条时间不同"):
            assert secret not in public
    retry = create(client, form)
    assert retry == session_id
    changed = {**form, "keeper_truth": "改变了这次开团的真相。"}
    assert client.post("/app/scenarios/create", data=changed).status_code == 409
    assert len(service.repository.list_sessions()) == 1


def test_missing_confirmation_and_invalid_forms_do_not_create(client: TestClient) -> None:
    form = form_payload()
    del form["authoring_confirmed"]
    assert client.post("/app/scenarios/create", data=form).status_code == 400
    invalid = {**form_payload(), "clue_1_alternate_scene": "8"}
    response = client.post("/app/scenarios/create", data=invalid)
    assert response.status_code == 400
    assert "未填写的场景" in response.text
    assert "末班渡轮的空信封" in response.text
    assert client.app.state.session_service.repository.list_sessions() == []
    duplicate = client.post("/app/scenarios/create", content="title=a&title=b", headers={"content-type": "application/x-www-form-urlencoded"})
    assert duplicate.status_code == 400
    huge = client.post("/app/scenarios/preview", data={"title": "x" * (MAX_FORM_BYTES + 1)})
    assert huge.status_code == 400


def test_form_errors_are_chinese_and_preserve_typed_content(client: TestClient) -> None:
    form = {**form_payload(), "scene_2_objective": "", "ending_1_epilogue": ""}
    result = client.post("/app/scenarios/preview", data=form)
    assert result.status_code == 400
    assert "内容不能为空" in result.text and "该场景的调查目标" in result.text
    assert "Field required" not in result.text and "String should" not in result.text
    assert 'value="末班渡轮的空信封"' in result.text
    assert result.headers["referrer-policy"] == "same-origin"
    assert not client.app.state.session_service.repository.list_sessions()


def test_import_export_and_copy_preserve_draft_but_not_runtime(client: TestClient) -> None:
    session_id = create(client)
    export = client.get(f"/app/sessions/{session_id}/keeper/module/export")
    assert export.status_code == 200
    assert export.json() == ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump(mode="json")
    before = client.app.state.session_service.snapshot_session(session_id)
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("../../module.json", export.content, "application/json")})
    assert imported.status_code == 200
    assert "隐藏真相标记" in imported.text
    assert "导入后仍需审阅" in imported.text
    assert "调查员 1</h3>" in imported.text
    copied = client.get(f"/app/sessions/{session_id}/keeper/module/copy")
    assert copied.status_code == 200
    assert f'value="{session_id.removeprefix("session-web-")}"' not in copied.text
    assert client.app.state.session_service.snapshot_session(session_id) == before


def test_imported_order_and_opening_survive_form_round_trip(client: TestClient) -> None:
    payload = draft_payload()
    payload["scenes"] = [payload["scenes"][2], payload["scenes"][0], payload["scenes"][1]]
    draft = ScenarioAuthoringDraft.model_validate(payload)
    form = draft_form_values(draft)
    assert parse_draft(form) == draft
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("module.json", json.dumps(payload).encode(), "application/json")})
    assert imported.status_code == 200
    assert 'name="scene_order" value="3,1,2"' in imported.text
    form.update(start_request_id=uuid4().hex, keeper_name="Keeper", investigator_1_name="调查员", authoring_confirmed="true")
    session_id = create(client, form)
    module = client.app.state.session_service.repository.get(session_id).scenario
    assert module.start_scene_id.endswith(".scene.3")
    assert module.starting_location == "堤岸灯塔"
    assert client.get(f"/app/sessions/{session_id}/keeper/module/export").json() == draft.model_dump(mode="json")


@pytest.mark.parametrize("order", ["1,1", "1,33", "other"])
def test_invalid_order_does_not_create_session(client: TestClient, order: str) -> None:
    assert client.post("/app/scenarios/create", data={**form_payload(), "scene_order": order}).status_code == 400
    assert not client.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("payload", [b"{}", b"[]", b"{bad", b"\xff", b'{"format":"next/v8"}', b"x" * (MAX_FORM_BYTES + 1)], ids=["empty", "array", "bad-json", "bad-utf8", "future-version", "oversized"])
def test_invalid_import_does_not_write(client: TestClient, payload: bytes) -> None:
    response = client.post("/app/scenarios/import", files={"scenario_file": ("scenario.json", payload, "application/json")})
    assert response.status_code == 400
    assert client.app.state.session_service.repository.list_sessions() == []


def test_new_and_run_sheet_escape_html(client: TestClient) -> None:
    form = form_payload()
    form["title"] = '<img src="https://invalid.test/x" onerror="bad()">'
    form["keeper_truth"] = "</textarea><script>bad()</script>"
    result = client.post("/app/scenarios/preview", data=form)
    assert result.status_code == 200
    assert '<img src="https://invalid.test/x"' not in result.text
    assert "<script>bad()" not in result.text
    session_id = create(client, form)
    sheet = client.get(f"/app/sessions/{session_id}/keeper/module")
    assert "&lt;img" in sheet.text
    assert "<script>bad()" not in sheet.text
    assert 'href="/app/scenarios/new"' in client.get("/app/setup").text


def test_real_role_boundary_rejects_players_strangers_and_cross_origin(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'roles.sqlite').as_posix()}", local_llm_enabled=False))
    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000))
    with network() as keeper:
        keeper.get("/app/scenarios/new")
        form = form_payload()
        created = keeper.post("/app/scenarios/create", data=form, headers={"origin": origin}, follow_redirects=False)
        assert created.status_code == 303, created.text
        session_id = created.headers["location"].split("/")[3]
        with network() as player, network() as stranger:
            player.get(f"/app/sessions/{session_id}/join")
            joined = player.post(f"/app/sessions/{session_id}/join", data={"code": app.state.session_role_access.code_for(session_id, "investigator-1")}, headers={"origin": origin})
            assert joined.status_code == 200
            for actor in (player, stranger):
                for url in ("/app/scenarios/new", f"/app/sessions/{session_id}/keeper/module", f"/app/sessions/{session_id}/keeper/module/export", f"/app/sessions/{session_id}/keeper/module/copy"):
                    forbidden = actor.get(url)
                    assert forbidden.status_code == 403, url
                    assert "隐藏真相标记" not in forbidden.text
                assert actor.post("/app/scenarios/create", data=form, headers={"origin": origin}).status_code == 403
            assert keeper.post("/app/scenarios/create", data=form, headers={"origin": "http://evil.test"}).status_code == 403
            assert keeper.get(f"/app/sessions/{session_id}/keeper/module").status_code == 200


def test_restart_and_simultaneous_creation_deduplicate(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'restart.sqlite').as_posix()}", local_llm_enabled=False)
    form = form_payload()
    with TestClient(create_app(settings)) as client:
        session_id = create(client, form)
        before = client.app.state.session_service.snapshot_session(session_id)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: client.post("/app/scenarios/create", data=form, follow_redirects=False), range(2)))
        assert all(result.status_code == 303 for result in results)
        assert len(client.app.state.session_service.repository.list_sessions()) == 1
    with TestClient(create_app(settings)) as restarted:
        assert restarted.app.state.session_service.snapshot_session(session_id) == before
        assert restarted.get(f"/app/sessions/{session_id}/keeper/module/export").json() == ScenarioAuthoringDraft.model_validate(draft_payload()).model_dump(mode="json")


@pytest.mark.parametrize("conflicting", [False, True])
def test_first_creation_race_has_one_authoritative_module(client: TestClient, conflicting: bool) -> None:
    form = form_payload()
    competing = {**form, "keeper_truth": "另一份人工填写的真相。"} if conflicting else dict(form)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda value: client.post("/app/scenarios/create", data=value, follow_redirects=False), [form, competing]))
    codes = sorted(result.status_code for result in results)
    # The first pending role reservation is not a grant to a concurrent unauthenticated request.
    assert codes in ([[303, 400], [303, 409]] if conflicting else [[303, 303], [303, 400]])
    sessions = client.app.state.session_service.repository.list_sessions()
    assert len(sessions) == 1
    session = client.app.state.session_service.repository.get(sessions[0].session_id)
    assert session.scenario.authoring_source.keeper_truth in {form["keeper_truth"], competing["keeper_truth"]}
    with client.app.state.session_service.repository.session_factory() as db:
        count = db.scalar(select(func.count()).select_from(SessionSnapshotRecord).where(SessionSnapshotRecord.session_id == session.session_id))
    assert count == 1


def test_player_pages_and_state_cannot_expose_original_authoring_source(client: TestClient) -> None:
    session_id = create(client)
    paths = [f"/app/sessions/{session_id}/investigator/investigator-1", f"/app/sessions/{session_id}/recap"]
    documents = [client.get(path).text for path in paths]
    state = client.get(f"/sessions/{session_id}/state", params={"viewer_id": "investigator-1", "viewer_role": "investigator"})
    assert state.status_code == 200
    documents.append(state.text)
    for document in documents:
        for secret in ("authoring_source", "隐藏真相标记", "NPC 私密动机标记", "秘密入口标记", "结局私密标记", "两张凭条时间不同"):
            assert secret not in document


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_original_module_can_finish_without_ai_after_failed_investigation(client: TestClient, count: int) -> None:
    session_id = create(client, form_payload(count=count))
    service = client.app.state.session_service
    initial = service.snapshot_session(session_id)
    keeper = initial["keeper_id"]
    _start_session(client, session_id, keeper)
    # Human narration is the normal no-AI path, not the built-in Fog Harbor demo fixture.
    _play_round(client, session_id=session_id, keeper_id=keeper, investigator_id="investigator-1",
                action_text="我询问老陈最后一次看到信件是什么时候。")
    original_draft = service.snapshot_session(session_id)["scenario"]["authoring_source"]
    clue_id = initial["scenario"]["clues"][0]["clue_id"]
    conclusion_id = initial["scenario"]["conclusions"][0]["conclusion_id"]
    premature = client.post(f"/sessions/{session_id}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": service.snapshot_session(session_id)["state_version"],
        "conclusion_id": conclusion_id, "public_epilogue": "尚未确认的尾声", "resolution_confirmed": True,
    })
    assert premature.status_code == 400
    source, receipt = _declare_and_check(client, session_id, roll_total=100, action_text="我核对候船厅的收据。")
    result = _resolve(client, session_id, operator_id=keeper, clue_id=clue_id,
                      source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
                      outcome="partial_fail_forward", narration="复写痕提示存在另一张收据，需要去仓库核对。")
    assert result.status_code == 201, result.text
    assert "两张凭条时间不同" not in service.get_session_view(session_id, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
    scene_two, scene_three = initial["scenario"]["scenes"][1:]
    blocked = _transition(client, session_id, operator_id=keeper,
                          expected_state_version=service.snapshot_session(session_id)["state_version"],
                          target_scene_id=scene_two["scene_id"])
    assert blocked.status_code == 400
    moved = _transition(client, session_id, operator_id=keeper,
                        expected_state_version=service.snapshot_session(session_id)["state_version"],
                        target_scene_id=scene_two["scene_id"], public_title=scene_two["title"], public_summary=scene_two["summary"], override=True)
    assert moved.status_code == 201, moved.text
    _play_round(client, session_id=session_id, keeper_id=keeper, investigator_id=f"investigator-{count}",
                action_text="我在仓库询问值班员并比对另一份凭条。")
    revealed = client.post(f"/app/sessions/{session_id}/keeper/reveal/clues/{clue_id}", data={
        "operator_id": keeper, "expected_state_version": str(service.snapshot_session(session_id)["state_version"]), "reveal_confirmed": "true",
    })
    assert revealed.status_code == 200, revealed.text
    moved = _transition(client, session_id, operator_id=keeper,
                        expected_state_version=service.snapshot_session(session_id)["state_version"],
                        target_scene_id=scene_three["scene_id"], public_title=scene_three["title"], public_summary=scene_three["summary"], override=True)
    assert moved.status_code == 201, moved.text
    finished = client.post(f"/sessions/{session_id}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": service.snapshot_session(session_id)["state_version"],
        "conclusion_id": conclusion_id, "public_epilogue": "调查员带着经过核验的两份凭条结束调查。", "resolution_confirmed": True,
    })
    assert finished.status_code == 201, finished.text
    assert finished.json()["resolution"]["eligibility_met"] is True
    completed = service.snapshot_session(session_id)
    assert completed["status"] == "completed"
    assert completed["scenario"]["authoring_source"] == original_draft
    for index in range(1, count + 1):
        public = service.get_session_view(session_id, viewer_id=f"investigator-{index}", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert "调查员带着经过核验" in public
        assert "隐藏真相标记" not in public and "authoring_source" not in public


def test_import_rejects_duplicate_and_missing_version(client: TestClient) -> None:
    payload = json.dumps(draft_payload(), ensure_ascii=False)
    duplicate = payload[:-1] + ',"title":"替换旧标题"}'
    missing = draft_payload()
    del missing["format"]
    for text in (duplicate, json.dumps(missing)):
        result = client.post("/app/scenarios/import", files={"scenario_file": ("scenario.json", text.encode("utf-8"), "application/json")})
        assert result.status_code == 400
    assert not client.app.state.session_service.repository.list_sessions()


def test_extra_fifth_player_is_not_silently_discarded(client: TestClient) -> None:
    form = {**form_payload(count=4), "investigator_5_name": "多出的调查员"}
    assert client.post("/app/scenarios/create", data=form).status_code == 400
    assert not client.app.state.session_service.repository.list_sessions()
