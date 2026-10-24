from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from coc_runner.api.web_keeper_tools import (
    KEEPER_TOOLS_SCRIPT, keeper_tool_defaults, render_keeper_tool_group,
)
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_wound_consciousness import _injure


class Tools(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.groups: dict[str, bool] = {}
        self.details: list[str] = []
        self.forms: list[tuple[dict[str, str | None], tuple[str, ...]]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "details":
            self.details.append(values.get("id") or "")
            if "data-keeper-tool" in values:
                self.groups[str(values["id"]).removeprefix("keeper-tools-")] = "open" in values
        if tag == "form":
            self.forms.append((values, tuple(self.details)))

    def handle_endtag(self, tag: str) -> None:
        if tag == "details":
            self.details.pop()


@pytest.mark.parametrize("status,opened", [
    ("planned", {"party"}), ("active", {"investigation"}),
    ("paused", set()), ("completed", {"ending"}),
])
def test_lifecycle_disclosure_defaults_are_not_operation_authorizations(status: str, opened: set[str]) -> None:
    snapshot = {"status": status}
    defaults = keeper_tool_defaults(snapshot)
    assert {key for key, value in defaults.items() if value} == opened
    assert snapshot == {"status": status}


@pytest.mark.parametrize("chase_status,active", [
    ("setup", True), ("active", True), ("awaiting_keeper_resolution", True),
    ("resolved", False), ("not_started", False),
])
def test_only_unfinished_chases_take_display_priority(chase_status: str, active: bool) -> None:
    defaults = keeper_tool_defaults({"status": "active", "chase_context": {"status": chase_status}})
    assert defaults["chase"] is active
    assert defaults["investigation"] is not active


@pytest.mark.parametrize("field,value", [
    ("current_hit_points", 0), ("heavy_wound_active", True), ("is_unconscious", True),
    ("is_dying", True), ("rescue_window_open", True), ("pending_damage_context", {"source": "hit"}),
])
def test_saved_urgent_wounds_expand_without_reinterpreting_rules(field: str, value: Any) -> None:
    assert keeper_tool_defaults({"character_states": {"a": {field: value}}})["wounds"]


def test_pending_work_and_failed_text_are_not_hidden_by_conflict_defaults() -> None:
    defaults = keeper_tool_defaults(
        {"status": "active", "combat_context": {"status": "active"}},
        pending_checks=True, investigation_feedback=True, npc_feedback=True,
    )
    assert defaults["combat"] and defaults["wounds"] and defaults["checks"]
    assert defaults["investigation"] and defaults["npcs"]
    assert not defaults["chase"]


@pytest.mark.parametrize("status,expanded", [("pending", True), ("acknowledged", True), ("completed", False), ("dismissed", False)])
def test_finished_sanity_prompts_do_not_keep_the_tools_open(status: str, expanded: bool) -> None:
    snapshot = {"progress_state": {"queued_kp_prompts": [{"category": "san_aftermath", "status": status}]}}
    assert keeper_tool_defaults(snapshot)["sanity"] is expanded
    snapshot["character_states"] = {"a": {"sanity_condition": {"phase": "underlying"}}}
    assert keeper_tool_defaults(snapshot)["sanity"]


def test_group_copy_escapes_text_but_preserves_the_original_form() -> None:
    form = '<form method="post" action="/original"><input name="confirmation" required></form>'
    rendered = render_keeper_tool_group('x"', '<script>标题</script>', '说明<img>', form)
    assert "<script>" not in rendered and "说明&lt;img&gt;" in rendered
    assert 'id="keeper-tools-x&quot;"' in rendered and form in rendered
    assert ' data-keeper-tool>' in rendered


def test_keeper_categories_are_read_only_and_never_sent_to_players(table: Table) -> None:
    _, keeper, players, sid, db = table
    before = _state(table).model_dump(mode="json")
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    for fragment in ("", "#keeper-tools-combat", "#keeper-manual-narration"):
        page = keeper.get(f"/app/sessions/{sid}/keeper{fragment}")
        assert page.status_code == 200
        parsed = Tools(page.text)
        assert parsed.groups["investigation"]
        assert not parsed.groups["combat"] and not parsed.groups["chase"]
        assert not parsed.groups["assistance"] and not parsed.groups["wounds"]
        assert len(parsed.groups) == 11
        narration = next(form for form, groups in parsed.forms if form.get("action", "").endswith("/keeper/narration"))
        assert narration["method"] == "post"
        assert 'name="narration_confirmed" value="true" required' in page.text
        assert 'name="expected_state_version"' in page.text
        assert 'aria-label="主持工具分类"' in page.text
        assert page.headers["cache-control"] == "no-store"
    for index, player in enumerate(players, 1):
        assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403
        own = player.get(f"/app/sessions/{sid}/investigator/investigator-{index}")
        assert own.status_code == 200
        assert "data-keeper-tool" not in own.text and "CocKeeperTools" not in own.text
    assert _state(table).model_dump(mode="json") == before
    assert hashlib.sha256(db.read_bytes()).hexdigest() == digest


def test_actual_combat_wound_and_stale_submission_remain_safe(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    prompt_id = _injure(table, monkeypatch)
    before = _state(table).model_dump(mode="json")
    page = table[1].get(f"/app/sessions/{table[3]}/keeper")
    parsed = Tools(page.text)
    assert parsed.groups["combat"] and parsed.groups["wounds"]
    assert not parsed.groups["investigation"] and not parsed.groups["chase"]
    assert "确认并进行重伤意识检定" in page.text
    assert _submit(table, "wounds/investigator-1/consciousness", {
        "prompt_id": prompt_id, "check_confirmed": "true", "expected_state_version": 1,
    }).status_code == 409
    assert _state(table).model_dump(mode="json") == before


def test_failed_narration_remains_visible_even_during_combat(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    _injure(table, monkeypatch)
    before = _state(table).model_dump(mode="json")
    response = table[1].post(f"/app/sessions/{table[3]}/keeper/narration", data={
        "operator_id": _state(table).keeper_id, "expected_state_version": _state(table).state_version,
        "narration_text": "尚未提交的主持文字，不应因收起工具而丢失。",
        "visibility_scope": "public", "narration_confirmed": "false",
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 400
    assert 'id="keeper-narration-working-copy"' in response.text
    assert Tools(response.text).groups["investigation"]
    assert 'name="narration_confirmed" value="true" checked' not in response.text
    assert _state(table).model_dump(mode="json") == before


@pytest.mark.parametrize("scenario", ["initial", "group", "same_hash", "history", "malformed", "scope", "modified", "preserve"])
def test_disclosure_navigation_script(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node runtime unavailable for isolated JavaScript behavior test")
    result = subprocess.run(
        [node, str(Path(__file__).parent / "js/keeper_tools.test.cjs")],
        input=json.dumps({"script": KEEPER_TOOLS_SCRIPT, "scenario": scenario}),
        capture_output=True, text=True, encoding="utf-8", timeout=15, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
