from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_authoring_limits import MAX_CONTENT_BYTES, ROW_LIMITS
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import create, draft_payload
from tests.test_original_scenario_follow_up import _completed_source, _counts, _form as follow_up_form, _prefix


class EditorForm(HTMLParser):
    """Submit the controls a browser would send, including collapsed rows and defaults."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.values: dict[str, str] = {}
        self.active = False
        self.textarea: str | None = None
        self.select: str | None = None
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            self.active = attributes.get("action", "").endswith("/preview")
        if not self.active:
            return
        name = attributes.get("name")
        if tag == "input" and name:
            kind = attributes.get("type", "text")
            if kind not in {"file", "submit", "button"} and (kind not in {"checkbox", "radio"} or "checked" in attributes):
                self.values[name] = attributes.get("value") or ""
        elif tag == "textarea" and name:
            self.textarea = name
            self.values[name] = ""
        elif tag == "select" and name:
            self.select = name
        elif tag == "option" and self.select:
            if self.select not in self.values or "selected" in attributes:
                self.values[self.select] = attributes.get("value") or ""

    def handle_data(self, data: str) -> None:
        if self.active and self.textarea:
            self.values[self.textarea] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.active = False
        elif tag == "textarea":
            self.textarea = None
        elif tag == "select":
            self.select = None


def long_payload(*, at_limit: bool = False) -> dict:
    payload = draft_payload()
    counts = ROW_LIMITS if at_limit else {"scene": 12, "clue": 24, "npc": 10, "ending": 8}
    for kind, attribute in (("scene", "scenes"), ("clue", "clues"), ("npc", "npcs"), ("ending", "endings")):
        base = payload[attribute][0]
        payload[attribute] = [{**base, "key": key, "name" if kind == "npc" else "title": f"长案{kind}第{key}项"}
                              for key in range(1, counts[kind] + 1)]
    for clue in payload["clues"]:
        clue.update(primary_scene=counts["scene"] - 1, alternate_scene=counts["scene"])
    for npc in payload["npcs"]:
        npc["initial_scene"] = counts["scene"]
    if at_limit:
        last, previous = counts["scene"], counts["scene"] - 1
        payload["npc_schedule"] = [{
            "key": key, "npc": 1, "expected_origin_scene": last if key % 2 else previous,
            "target_scene": previous if key % 2 else last, "game_day": key, "hour": 8, "minute": 0,
            "title": f"第{key}日例行交接", "keeper_note": "PRIVATE：按实际调查情况核对，不自动执行。",
        } for key in range(1, ROW_LIMITS["schedule"] + 1)]
        payload["timed_plot"] = [{
            "key": key, "scene": last if key % 2 else None, "game_day": key, "hour": 8, "minute": 30,
            "title": f"第{key}日固定事件", "keeper_note": "PRIVATE：核对是否仍适用。",
        } for key in range(1, ROW_LIMITS["timed"] + 1)]
        payload["npc_investigation_plans"] = [{
            "key": key, "npc": 1, "scene": last, "clue": key, "title": f"查访记录{key}",
            "assignment": "NPC_SEARCH_PRIVATE：确认能够接触原始记录。", "skill": "图书馆使用",
            "skill_value": 50, "duration_minutes": 30,
        } for key in range(1, ROW_LIMITS["search"] + 1)]
        payload["keeper_outcomes"] = [{
            "key": key, "scene": last, "title": f"现场结果{key}",
            "keeper_note": "仅在确实看见结果后确认。",
        } for key in range(1, ROW_LIMITS["result"] + 1)]
        payload["investigator_tracks"] = [{
            "key": key, "title": f"个人计量{key}", "maximum": 12, "initial": 2,
        } for key in range(1, ROW_LIMITS["track"] + 1)]
        payload["shared_tracks"] = [{
            "key": key, "title": f"全桌计量{key}", "maximum": 100, "initial": 60,
        } for key in range(1, ROW_LIMITS["shared"] + 1)]
        payload["case_ties"] = [{
            "key": key, "title": f"约定{key}", "motivation": "赴约", "track_key": 1, "initial": 0,
        } for key in range(1, ROW_LIMITS["tie"] + 1)]
    for ending in payload["endings"]:
        ending["required_clues"] = list(range(1, counts["clue"] + 1))
        if at_limit:
            ending["required_outcomes"] = list(range(1, ROW_LIMITS["result"] + 1))
    payload["scenes"] = [payload["scenes"][-1], *payload["scenes"][:-1]]
    return payload


def test_long_module_and_maximum_module_preserve_ids_references_and_order() -> None:
    for at_limit in (False, True):
        draft = ScenarioAuthoringDraft.model_validate(long_payload(at_limit=at_limit))
        assert parse_draft(draft_form_values(draft)) == draft
        module = ScenarioScaffold.model_validate_json(draft.compile("a" * 32).model_dump_json())
        assert export_authored_draft(module) == draft
        assert module.start_scene_id.endswith(f".scene.{len(draft.scenes)}")
        assert all(npc.initial_scene_id == module.start_scene_id for npc in module.npcs)
        assert module.conclusions[-1].required_discovered_clue_ids[-1].endswith(f".clue.{len(draft.clues)}")


def test_empty_editor_is_small_and_addition_retains_incomplete_text_without_writes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    page = client.get("/app/scenarios/new")
    values = EditorForm(page.text).values
    assert len(values) < 150
    assert "scene_2_title" in values and "scene_3_title" not in values
    assert "ending_1_title" in values and "ending_2_title" not in values
    values.update(title="仍在写的案件", keeper_truth="PRIVATE <script>不执行</script>\n第二行", investigator_1_name="小林")
    monkeypatch.setattr(client.app.state.session_service, "start_session", lambda *args: pytest.fail("editing cannot create games"))
    monkeypatch.setattr(client.app.state.scenario_workcopy_service, "save", lambda *args: pytest.fail("editing cannot auto-save"))
    for kind in ROW_LIMITS:
        response = client.post("/app/scenarios/expand", data=values | {"add_row": kind})
        assert response.status_code == 200, response.text
        after = EditorForm(response.text).values
        for key, value in values.items():
            if key != f"{kind}_order":
                assert after[key] == value, key
        new_key = 3 if kind == "scene" else 1 if kind in {"search", "result", "track", "shared", "tie"} else 2
        assert f'id="authoring-{kind}-{new_key}" open' in response.text
        assert "<script>不执行</script>" not in response.text
        assert response.headers["cache-control"] == "no-store"
        values = after
    assert _counts(client) == (0, 0)


def test_full_browser_form_at_capacity_can_preview_save_restart_import_and_create(client: TestClient) -> None:
    payload = long_payload(at_limit=True)
    for scene in payload["scenes"]:
        scene["summary"] = "窗外的雨沿着电线滴下来。" * 30
    for clue in payload["clues"]:
        clue["text"] = "交接记录留下了可以核对的时间。" * 20
    payload["keeper_outcomes"][-1]["requires_player_declaration"] = True
    payload["endings"][-1].update(
        recommendation_priority=1,
        personal_afterwords=[{"outcome": ROW_LIMITS["result"], "text": "写给签字人的私信。"}],
    )
    draft = ScenarioAuthoringDraft.model_validate(payload)
    imported = client.post("/app/scenarios/import", files={"scenario_file": (
        "long.json", draft.model_dump_json().encode("utf-8"), "application/json")})
    assert imported.status_code == 200, imported.text
    values = EditorForm(imported.text).values
    assert len(values) > 768
    assert 256 * 1024 < len(urlencode(values).encode()) < 1024 * 1024
    assert parse_draft(values) == draft
    preview = client.post("/app/scenarios/preview", data=values)
    assert preview.status_code == 200, preview.text
    assert "长案scene第32项" in preview.text and "长案ending第16项" in preview.text
    saved = client.post("/app/scenarios/workcopies/save", data=values)
    assert saved.status_code == 200, re.findall(r'<section class="detail-error".*?</section>', saved.text)
    values = EditorForm(saved.text).values
    owner = client.cookies.get(WRITER_COOKIE)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, owner, path="/app")
        opened = restarted.get("/app/scenarios/workcopies/" + values["workcopy_id"])
        assert opened.status_code == 200
        assert parse_draft(EditorForm(opened.text).values) == draft
        backup = restarted.get("/app/scenarios/workcopies/" + values["workcopy_id"] + "/export")
        restored = restarted.post("/app/scenarios/import", files={"scenario_file": ("long.cocdraft", backup.content, "application/json")})
        assert restored.status_code == 200, restored.text
        values = EditorForm(restored.text).values
        assert parse_draft(values) == draft
        values.update(keeper_name="长团主持", authoring_confirmed="true", financial_reference="modern",
                      campaign_era_review_confirmed="true", starting_inventory_confirmed="true")
        for number in range(1, 5):
            values[f"investigator_{number}_name"] = f"玩家{number}"
        created = restarted.post("/app/scenarios/create", data=values, follow_redirects=False)
        assert created.status_code == 303, re.findall(r'<section class="detail-error".*?</section>', created.text)
        session_id = created.headers["location"].split("/")[3]
        assert _counts(restarted) == (1, 1)
        assert restarted.get(f"/app/sessions/{session_id}/keeper/module/export").json() == draft.model_dump(mode="json")
        for number in range(1, 5):
            view = restarted.app.state.session_service.get_session_view(
                session_id, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
            for secret in ("隐藏真相标记", "NPC 私密动机标记", "结局私密标记", "两张凭条时间不同", "写给签字人的私信", "authoring_source"):
                assert secret not in view


@pytest.mark.parametrize("kind", ROW_LIMITS)
def test_add_at_capacity_does_not_replace_any_existing_row(client: TestClient, kind: str) -> None:
    draft = ScenarioAuthoringDraft.model_validate(long_payload(at_limit=True))
    values = draft_form_values(draft)
    response = client.post("/app/scenarios/expand", data=values | {"add_row": kind})
    assert response.status_code == 400
    assert "数量上限" in response.text
    assert parse_draft(EditorForm(response.text).values) == draft
    assert _counts(client) == (0, 0)


@pytest.mark.parametrize("kind,attribute", [("scene", "scenes"), ("clue", "clues"), ("npc", "npcs"), ("ending", "endings")])
def test_out_of_bounds_keys_are_rejected_in_both_import_and_form(client: TestClient, kind: str, attribute: str) -> None:
    payload = long_payload()
    payload[attribute][0]["key"] = ROW_LIMITS[kind] + 1
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)
    assert client.post("/app/scenarios/import", files={"scenario_file": (
        "bad.json", json.dumps(payload).encode(), "application/json")}).status_code == 400
    field = "name" if kind == "npc" else "title"
    assert client.post("/app/scenarios/expand", data={"add_row": kind, f"{kind}_{ROW_LIMITS[kind] + 1}_{field}": "不能隐藏丢弃"}).status_code == 400
    assert _counts(client) == (0, 0)


def test_partial_large_row_reference_and_empty_slots_survive_add_and_save(client: TestClient) -> None:
    values = EditorForm(client.get("/app/scenarios/new").text).values
    values.update(scene_order="12,2,9", scene_12_title="开场月台", scene_9_summary="未写完的第二站",
                  clue_17_title="晚班交接记录", clue_17_primary_scene="12", clue_17_alternate_scene="9")
    response = client.post("/app/scenarios/expand", data=values | {"add_row": "scene"})
    after = EditorForm(response.text).values
    assert after["scene_order"] == "12,2,9,1,3"
    assert after["clue_17_primary_scene"] == "12" and after["clue_17_alternate_scene"] == "9"
    assert after["scene_9_summary"] == values["scene_9_summary"]
    assert client.post("/app/scenarios/workcopies/save", data=after).status_code == 200


def test_expansion_also_works_for_follow_up_without_changing_source_or_carryover(client: TestClient) -> None:
    source_id = _completed_source(client, count=4)
    before = client.app.state.session_service.snapshot_session(source_id)
    values = follow_up_form(client, source_id)
    values.update(scene_order="12,1,2,3", scene_12_title="后续案件开场", replacement_1_name="待核对新人")
    response = client.post(_prefix(source_id) + "/expand", data=values | {"add_row": "ending"})
    assert response.status_code == 200, response.text
    after = EditorForm(response.text).values
    assert after["expected_state_version"] == values["expected_state_version"]
    assert after["replacement_1_name"] == values["replacement_1_name"]
    assert after["scene_order"] == "12,1,2,3"
    assert after["carryover_confirmed"] == values["carryover_confirmed"]
    assert "authoring_confirmed" not in after
    assert client.app.state.session_service.snapshot_session(source_id) == before
    assert _counts(client)[0] == 1


def test_invalid_editor_action_cannot_create_or_save_a_game(client: TestClient) -> None:
    for kind in ("", "session", "../../create"):
        assert client.post("/app/scenarios/expand", data={"title": "保留的标题", "add_row": kind}).status_code == 400
    for suffix in ("preview", "create", "workcopies/save"):
        assert client.post("/app/scenarios/" + suffix, data={"add_row": "scene"}).status_code == 400
    assert _counts(client) == (0, 0)


def test_whole_module_byte_limit_is_enforced_even_when_each_field_is_valid() -> None:
    payload = long_payload(at_limit=True)
    for scene in payload["scenes"]:
        scene.update(summary="雨" * 1200, keeper_notes="密" * 2000)
    for clue in payload["clues"]:
        clue.update(text="线" * 1200, fail_forward="路" * 600)
    assert len(json.dumps(payload, ensure_ascii=False).encode()) > MAX_CONTENT_BYTES
    draft = ScenarioAuthoringDraft.model_validate(payload)
    with pytest.raises(ValueError, match="256 KiB"):
        draft.compile("a" * 32)


def test_old_embedded_authoring_source_is_readable_even_above_new_export_budget() -> None:
    payload = draft_payload()
    for kind, attribute, maximum in (("scene", "scenes", 8), ("clue", "clues", 16), ("npc", "npcs", 8), ("ending", "endings", 4)):
        base = payload[attribute][0]
        payload[attribute] = [{**base, "key": key} for key in range(1, maximum + 1)]
    for scene in payload["scenes"]:
        scene.update(summary="雨" * 1200, objective="查" * 400, keeper_notes="密" * 2000)
    for clue in payload["clues"]:
        clue.update(text="线" * 1200, fail_forward="路" * 600, primary_method="查" * 400, alternate_method="问" * 400)
    for npc in payload["npcs"]:
        npc.update(motive="动" * 600, boundary="底" * 600)
    for ending in payload["endings"]:
        ending.update(epilogue="终" * 1200, keeper_notes="密" * 1200, follow_up="续" * 600)
    draft = ScenarioAuthoringDraft.model_validate(payload)
    assert len(draft.model_dump_json().encode()) > MAX_CONTENT_BYTES
    old = ScenarioAuthoringDraft.model_validate(draft_payload()).compile("b" * 32)
    old.authoring_source = draft
    restored = ScenarioScaffold.model_validate_json(old.model_dump_json())
    assert restored.authoring_source == draft
    assert restored.model_dump_json() == old.model_dump_json()


@pytest.mark.parametrize("mistake", ["missing_scene", "self_locked_clue", "ordinary_ending_requirement", "duplicate_npc"])
def test_extended_rows_still_enforce_reference_and_fail_forward_guards(mistake: str) -> None:
    payload = long_payload(at_limit=True)
    if mistake == "missing_scene":
        payload["scenes"] = payload["scenes"][:-1]
    elif mistake == "self_locked_clue":
        next(scene for scene in payload["scenes"] if scene["key"] == 31).update(entry_policy="clues", required_clues=[64])
    elif mistake == "ordinary_ending_requirement":
        payload["clues"][-1]["core_clue_flag"] = False
    else:
        payload["npcs"][-1]["key"] = 1
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)


def test_new_edit_route_keeps_local_origin_and_role_guards(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'roles.sqlite').as_posix()}", local_llm_enabled=False))
    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000))
    with network() as keeper:
        keeper.headers.update({"origin": origin})
        keeper.get("/app/scenarios/new")
        form = {"add_row": "scene", "keeper_truth": "EDITOR_PRIVATE"}
        assert keeper.post("/app/scenarios/expand", data=form, headers={"origin": origin}).status_code == 200
        assert keeper.post("/app/scenarios/expand", data=form, headers={"origin": "http://foreign.test"}).status_code == 403
        session_id = create(keeper)
        with network() as player, network() as stranger:
            player.get(f"/app/sessions/{session_id}/join")
            player.post(f"/app/sessions/{session_id}/join", data={"code": app.state.session_role_access.code_for(session_id, "investigator-1")}, headers={"origin": origin})
            for actor in (player, stranger):
                response = actor.post("/app/scenarios/expand", data=form, headers={"origin": origin})
                assert response.status_code == 403 and "EDITOR_PRIVATE" not in response.text
