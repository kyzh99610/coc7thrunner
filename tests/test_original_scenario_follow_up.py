from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from coc_runner.api.routes.scenario_authoring import MAX_FORM_BYTES, draft_form_values
from coc_runner.config import Settings
from coc_runner.domain.models import (
    ClueProgressState, OpenDevelopmentPhaseRequest, SessionStatus,
    UpdateSessionLifecycleRequest, ViewerRole, VisibilityScope,
)
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.infrastructure.models import SessionSnapshotRecord
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import create, draft_payload, form_payload


def _completed_source(client: TestClient, count: int = 2, *, era: str | None = None) -> str:
    form = form_payload(count=count)
    if era is not None:
        form.update(campaign_settings_version="1", campaign_era=era, financial_reference="modern",
                    campaign_era_review_confirmed="true")
    session_id = create(client, form)
    service = client.app.state.session_service
    source = service.repository.get(session_id)
    service.update_keeper_session_lifecycle(session_id, UpdateSessionLifecycleRequest(
        operator_id=source.keeper_id, target_status=SessionStatus.ACTIVE,
        expected_state_version=source.state_version,
    ))
    source = service.repository.get(session_id)
    version = source.state_version
    for actor, state in source.character_states.items():
        state.skill_baseline["侦查"] = 78
        state.current_luck = 31
        state.current_sanity = 44
        state.inventory = [f"{actor} 的旧相机"]
        state.private_notes = [f"{actor} 私密治疗备注"]
    clue = source.scenario.clues[0]
    clue.status = ClueProgressState.PRIVATE_TO_ACTOR
    clue.visibility_scope = VisibilityScope.INVESTIGATOR_PRIVATE
    clue.visible_to = clue.discovered_by = clue.owner_actor_ids = ["investigator-1"]
    source.character_states["investigator-1"].clue_ids = [clue.clue_id]
    source.state_version += 1
    service.repository.save(source, reason="test_reviewed_source_state", expected_version=version)
    result = client.post(f"/sessions/{session_id}/keeper/scenario-resolution", json={
        "operator_id": source.keeper_id, "expected_state_version": source.state_version,
        "conclusion_id": source.scenario.conclusions[0].conclusion_id,
        "public_epilogue": "调查员带着经过核验的凭条前往外港。",
        "resolution_confirmed": True,
    })
    assert result.status_code == 201, result.text
    return session_id


def _prefix(session_id: str) -> str:
    return f"/app/sessions/{session_id}/keeper/follow-up/scenario"


def _form(client: TestClient, source_id: str) -> dict[str, str]:
    draft = ScenarioAuthoringDraft.model_validate({**draft_payload(), "title": "外港仓库的回信"})
    return {
        **draft_form_values(draft), "authoring_confirmed": "true", "carryover_confirmed": "true",
        "expected_state_version": str(client.app.state.session_service.snapshot_session(source_id)["state_version"]),
    }


def _counts(client: TestClient) -> tuple[int, int]:
    repository = client.app.state.session_service.repository
    with repository.session_factory() as db:
        snapshots = db.scalar(select(func.count()).select_from(SessionSnapshotRecord))
    return len(repository.list_sessions()), snapshots


def _create_follow_up(client: TestClient, source_id: str, form: dict[str, str]) -> str:
    result = client.post(_prefix(source_id) + "/create", data=form, follow_redirects=False)
    assert result.status_code == 303, result.text
    assert result.headers["cache-control"] == "no-store"
    return result.headers["location"].split("/")[3]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_authored_follow_up_carries_reviewed_sheet_and_scoped_memory(client: TestClient, count: int) -> None:
    source_id = _completed_source(client, count)
    service = client.app.state.session_service
    before = service.snapshot_session(source_id)
    counts = _counts(client)
    form = _form(client, source_id)
    child_id = _create_follow_up(client, source_id, form)
    child = service.snapshot_session(child_id)
    assert child["status"] == "planned"
    assert child["scenario"]["title"] == form["title"]
    assert child["continuity"]["previous_session_id"] == source_id
    assert child["continuity"]["sequence_number"] == 2
    assert child["keeper_id"] == before["keeper_id"]
    assert child["participants"] != [] and len(child["participants"]) == count
    assert client.app.state.session_role_access.is_protected(child_id)
    assert _counts(client) == (counts[0] + 1, counts[1] + 1)
    assert service.snapshot_session(source_id) == before
    for number in range(1, count + 1):
        actor = f"investigator-{number}"
        carried = child["character_states"][actor]
        assert carried["skill_baseline"]["侦查"] == 78
        assert (carried["current_luck"], carried["current_sanity"]) == (31, 44)
        assert carried["inventory"] == [f"{actor} 的旧相机"]
        assert carried["private_notes"] == [f"{actor} 私密治疗备注"]
        assert carried["clue_ids"] == []
        public = service.get_session_view(child_id, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        for secret in ("隐藏真相标记", "NPC 私密动机标记", "秘密入口标记", "结局私密标记", "authoring_source"):
            assert secret not in public
        assert ("两张凭条时间不同" in public) == (number == 1)
        for other in range(1, count + 1):
            if other != number:
                assert f"investigator-{other} 私密治疗备注" not in public
    assert all(clue["status"] == "undiscovered" for clue in child["scenario"]["clues"])
    assert _create_follow_up(client, source_id, form) == child_id
    assert _counts(client) == (counts[0] + 1, counts[1] + 1)
    conflict = client.post(_prefix(source_id) + "/create", data={**form, "title": "不同续案"})
    assert conflict.status_code == 409 and "核对后重试" in conflict.text
    assert service.snapshot_session(child_id) == child


def test_editor_preview_import_are_read_only_and_preserve_roster(client: TestClient) -> None:
    source_id = _completed_source(client)
    service = client.app.state.session_service
    before, counts = service.snapshot_session(source_id), _counts(client)
    page = client.get(_prefix(source_id))
    assert page.status_code == 200 and "沿用队伍与人物卡" in page.text
    assert 'name="start_request_id"' not in page.text
    assert 'name="keeper_name"' not in page.text
    assert _prefix(source_id) in client.get(f"/app/sessions/{source_id}/keeper").text
    form = {**_form(client, source_id), "roster_investigator-2": "retire",
            "retirement_reason_investigator-2": '<script>private()</script>',
            "replacement_1_name": "继任调查员", "replacement_1_luck": "42", "roster_change_confirmed": "true"}
    preview = client.post(_prefix(source_id) + "/preview", data=form)
    assert preview.status_code == 200
    assert '<option value="retire" selected>' in preview.text
    assert 'value="继任调查员"' in preview.text and 'value="42"' in preview.text
    assert "&lt;script&gt;private()&lt;/script&gt;" in preview.text
    assert "<script>private()" not in preview.text
    payload = {**draft_payload(), "scenes": list(reversed(draft_payload()["scenes"]))}
    imported = client.post(_prefix(source_id) + "/import", files={
        "scenario_file": ("module.json", json.dumps(payload).encode(), "application/json"),
    })
    assert imported.status_code == 200
    assert 'name="scene_order" value="3,2,1"' in imported.text
    assert f'action="{_prefix(source_id)}/preview"' in imported.text
    assert f'formaction="{_prefix(source_id)}/create"' in imported.text
    assert service.snapshot_session(source_id) == before and _counts(client) == counts
    child_id = _create_follow_up(client, source_id, form)
    child = service.snapshot_session(child_id)
    assert "investigator-2" not in child["character_states"]
    assert len(child["participants"]) == 2
    newcomer = child["continuity"]["new_actor_ids"][0]
    assert child["character_states"][newcomer]["current_luck"] == 42
    assert child["character_states"][newcomer]["case_memory_history"] == []


@pytest.mark.parametrize("field", ["authoring_confirmed", "carryover_confirmed", "expected_state_version"])
def test_required_confirmation_and_version_fail_closed(client: TestClient, field: str) -> None:
    source_id = _completed_source(client)
    form = _form(client, source_id)
    del form[field]
    before, counts = client.app.state.session_service.snapshot_session(source_id), _counts(client)
    result = client.post(_prefix(source_id) + "/create", data=form)
    assert result.status_code == 400
    assert 'value="外港仓库的回信"' in result.text
    assert client.app.state.session_service.snapshot_session(source_id) == before
    assert _counts(client) == counts


@pytest.mark.parametrize("extra", ["operator_id", "keeper_name", "start_request_id", "investigator_5_name", "roster_stranger", "replacement_5_name"])
def test_spoofed_or_out_of_range_fields_are_rejected(client: TestClient, extra: str) -> None:
    source_id = _completed_source(client)
    counts = _counts(client)
    response = client.post(_prefix(source_id) + "/create", data={**_form(client, source_id), extra: "spoof"})
    assert response.status_code == 400
    assert _counts(client) == counts


def test_stale_page_and_open_growth_phase_do_not_create_branch(client: TestClient) -> None:
    source_id = _completed_source(client)
    service = client.app.state.session_service
    form = _form(client, source_id)
    source = service.repository.get(source_id)
    service.open_investigator_development_phase(source_id, OpenDevelopmentPhaseRequest(
        operator_id=source.keeper_id, expected_state_version=source.state_version,
        interval_label="结案成长尚未结束", interval_confirmed=True,
    ))
    before, counts = service.snapshot_session(source_id), _counts(client)
    stale = client.post(_prefix(source_id) + "/create", data=form)
    assert stale.status_code == 409 and "原场次状态已变化" in stale.text
    assert f'name="expected_state_version" value="{form["expected_state_version"]}"' in stale.text
    current = client.post(_prefix(source_id) + "/create", data=_form(client, source_id))
    assert current.status_code == 409 and "未处理待办" in current.text
    assert service.snapshot_session(source_id) == before and _counts(client) == counts


@pytest.mark.parametrize("payload", [b"{}", b"{bad", b"\xff", b"x" * (MAX_FORM_BYTES + 1)], ids=["empty", "invalid-json", "invalid-utf8", "oversize"])
def test_invalid_imports_leave_source_untouched(client: TestClient, payload: bytes) -> None:
    source_id = _completed_source(client)
    before, counts = client.app.state.session_service.snapshot_session(source_id), _counts(client)
    result = client.post(_prefix(source_id) + "/import", files={"scenario_file": ("scenario.json", payload, "application/json")})
    assert result.status_code == 400
    assert client.app.state.session_service.snapshot_session(source_id) == before and _counts(client) == counts


def test_duplicate_fields_and_oversize_form_are_rejected(client: TestClient) -> None:
    source_id = _completed_source(client)
    counts = _counts(client)
    duplicate = client.post(_prefix(source_id) + "/create", content="title=a&title=b",
                            headers={"content-type": "application/x-www-form-urlencoded"})
    huge = client.post(_prefix(source_id) + "/preview", data={"title": "x" * (MAX_FORM_BYTES + 1)})
    assert duplicate.status_code == huge.status_code == 400
    assert _counts(client) == counts


def test_concurrent_follow_up_creation_has_one_session_and_snapshot(client: TestClient) -> None:
    source_id = _completed_source(client)
    form, counts = _form(client, source_id), _counts(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(_prefix(source_id) + "/create", data=form, follow_redirects=False), range(2)))
    assert all(result.status_code == 303 for result in results)
    assert results[0].headers["location"] == results[1].headers["location"]
    assert _counts(client) == (counts[0] + 1, counts[1] + 1)


def test_network_roles_and_origin_cannot_access_or_create_other_campaign_follow_up(client: TestClient) -> None:
    source_id = _completed_source(client, 4)
    app, origin = client.app, "http://127.0.0.1:8765"
    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 44000))

    with network() as keeper, network() as stranger:
        keeper.get(f"/app/sessions/{source_id}/join")
        joined = keeper.post(f"/app/sessions/{source_id}/join", headers={"origin": origin},
                             data={"code": app.state.session_role_access.code_for(source_id, "keeper")})
        assert joined.status_code == 200
        form = _form(client, source_id)
        counts = _counts(client)
        for number in range(1, 5):
            with network() as player:
                player.get(f"/app/sessions/{source_id}/join")
                player.post(f"/app/sessions/{source_id}/join", headers={"origin": origin},
                            data={"code": app.state.session_role_access.code_for(source_id, f"investigator-{number}")})
                for actor in (player, stranger):
                    response = actor.get(_prefix(source_id))
                    assert response.status_code == 403 and "隐藏真相标记" not in response.text
                    for operation in ("preview", "create", "import"):
                        assert actor.post(_prefix(source_id) + "/" + operation, data=form, headers={"origin": origin}).status_code == 403
        assert keeper.post(_prefix(source_id) + "/create", data=form, headers={"origin": "http://evil.test"}).status_code == 403
        assert _counts(client) == counts
        response = keeper.post(_prefix(source_id) + "/create", data=form, headers={"origin": origin}, follow_redirects=False)
        assert response.status_code == 303, response.text
        child_id = response.headers["location"].split("/")[3]
        assert keeper.get(f"/app/sessions/{child_id}/keeper/module").status_code == 200
        assert stranger.get(f"/app/sessions/{child_id}/keeper/module").status_code == 403
        with network() as previous_player:
            previous_player.get(f"/app/sessions/{source_id}/join")
            previous_player.post(f"/app/sessions/{source_id}/join", headers={"origin": origin},
                                 data={"code": app.state.session_role_access.code_for(source_id, "investigator-1")})
            assert previous_player.get(f"/app/sessions/{child_id}/investigator/investigator-1").status_code == 403
            previous_player.get(f"/app/sessions/{child_id}/join")
            previous_player.post(f"/app/sessions/{child_id}/join", headers={"origin": origin},
                                 data={"code": app.state.session_role_access.code_for(child_id, "investigator-1")})
            view = previous_player.get(f"/app/sessions/{child_id}/investigator/investigator-1")
            assert view.status_code == 200 and "隐藏真相标记" not in view.text
            assert previous_player.get(f"/app/sessions/{child_id}/investigator/investigator-2").status_code == 403
        other_id = _completed_source(client)
        with network() as other_keeper:
            other_keeper.get(f"/app/sessions/{other_id}/join")
            other_keeper.post(f"/app/sessions/{other_id}/join", headers={"origin": origin},
                              data={"code": app.state.session_role_access.code_for(other_id, "keeper")})
            assert other_keeper.get(_prefix(source_id)).status_code == 403
            assert other_keeper.post(_prefix(source_id) + "/create", data=form, headers={"origin": origin}).status_code == 403


def test_restart_restores_original_follow_up_without_changing_parent(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'continuity.sqlite').as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as client:
        source_id = _completed_source(client, 4)
        parent = client.app.state.session_service.snapshot_session(source_id)
        child_id = _create_follow_up(client, source_id, _form(client, source_id))
        child = client.app.state.session_service.snapshot_session(child_id)
    with TestClient(create_app(settings)) as restarted:
        service = restarted.app.state.session_service
        assert service.snapshot_session(source_id) == parent
        assert service.snapshot_session(child_id) == child
        assert restarted.app.state.session_role_access.is_protected(child_id)
        assert "外港仓库的回信" in restarted.get(f"/app/sessions/{child_id}/keeper/module").text
        public = service.get_session_view(child_id, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert "两张凭条时间不同" not in public and "隐藏真相标记" not in public


def test_active_source_cannot_offer_or_create_authored_follow_up(client: TestClient) -> None:
    source_id = create(client)
    before, counts = client.app.state.session_service.snapshot_session(source_id), _counts(client)
    assert client.get(_prefix(source_id)).status_code == 409
    for operation in ("preview", "create", "import"):
        assert client.post(_prefix(source_id) + "/" + operation, data=_form(client, source_id)).status_code == 409
    assert client.app.state.session_service.snapshot_session(source_id) == before and _counts(client) == counts
