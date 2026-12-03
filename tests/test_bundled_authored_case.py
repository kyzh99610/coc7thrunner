from __future__ import annotations

from pathlib import Path
import tomllib

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from coc_runner.api.routes import scenario_authoring
from coc_runner.api.routes.scenario_authoring import parse_draft
from coc_runner.infrastructure.models import ScenarioWorkCopyRecord, SessionSnapshotRecord
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


EXAMPLE = "/app/scenarios/examples/last-empty-car"
PRIVATE = "事故报告里只留下当时司机的名字"


def empty_store(client: TestClient) -> None:
    service = client.app.state.session_service
    assert not service.repository.list_sessions()
    with service.repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(ScenarioWorkCopyRecord)) == 0


def test_sample_is_discoverable_without_loading_keeper_truth(client: TestClient) -> None:
    setup = client.get("/app/setup")
    assert 'href="/app/scenarios/new"' in setup.text
    new = client.get("/app/scenarios/new")
    assert new.status_code == 200 and f'href="{EXAMPLE}"' in new.text
    assert PRIVATE not in new.text
    empty_store(client)


def test_two_previews_do_not_create_any_saved_state(client: TestClient) -> None:
    first = client.get(EXAMPLE)
    second = client.get(EXAMPLE)
    assert first.status_code == second.status_code == 200
    assert first.headers["cache-control"] == "no-store"
    assert PRIVATE in first.text and "剧本建议开场时刻：第 1 日 22:35" in first.text
    forms = [EditorForm(reply.text).values for reply in (first, second)]
    assert forms[0]["start_request_id"] != forms[1]["start_request_id"]
    assert all("authoring_confirmed" not in values for values in forms)
    draft = parse_draft(forms[0])
    assert draft == scenario_authoring.read_last_empty_car() == parse_draft(forms[1])
    assert (len(draft.scenes), len(draft.clues), len(draft.endings)) == (6, 5, 5)
    assert len(draft.clues[0].source_pairs) == 4
    assert client.post("/app/scenarios/create", data=forms[0]).status_code == 400
    empty_store(client)


def test_export_and_confirmed_start_use_the_normal_authoring_path(client: TestClient) -> None:
    fields = EditorForm(client.get(EXAMPLE).text).values
    exported = client.post("/app/scenarios/export", data=fields)
    assert exported.status_code == 200 and exported.headers["cache-control"] == "no-store"
    assert exported.json() == scenario_authoring.read_last_empty_car().model_dump(mode="json")
    empty_store(client)
    created = client.post("/app/scenarios/create", data=fields | {
        "keeper_name": "夜班 Keeper", "investigator_1_name": "值夜调查员",
        "financial_reference": "modern", "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
    }, follow_redirects=False)
    assert created.status_code == 303
    sid = created.headers["location"].split("/")[3]
    saved = client.app.state.session_service.repository.get(sid)
    assert saved.status.value == "planned" and not saved.canonical_state.world_time_state.clock_configured
    assert not saved.timed_plot and not saved.authoritative_actions
    assert len(saved.participants) == 1 and saved.scenario.title == "最后一班空车"


def test_protected_investigator_cannot_read_sample_run_sheet(client: TestClient) -> None:
    with _network_client(client.app) as keeper:
        fields = EditorForm(keeper.get(EXAMPLE).text).values
        result = keeper.post("/app/scenarios/create", data=fields | {
            "keeper_name": "主持人", "investigator_1_name": "调查员", "financial_reference": "modern",
            "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert result.status_code == 303
        sid = result.headers["location"].split("/")[3]
        join = f"/app/sessions/{sid}/join"
        with _network_client(client.app) as player:
            assert player.get(join).status_code == 200
            code = client.app.state.session_role_access.code_for(sid, "investigator-1")
            response = player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert response.status_code == 303
            for path in (EXAMPLE, f"/app/sessions/{sid}/keeper/module"):
                denied = player.get(path)
                assert denied.status_code == 403 and PRIVATE not in denied.text
            assert PRIVATE not in player.get(response.headers["location"]).text
        assert PRIVATE in keeper.get(EXAMPLE).text


def test_missing_sample_has_safe_recovery_link(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> None:
        raise FileNotFoundError("private disk path from package")

    monkeypatch.setattr(scenario_authoring, "read_last_empty_car", missing)
    response = client.get(EXAMPLE)
    assert response.status_code == 503 and 'href="/app/scenarios/new"' in response.text
    assert "private disk path" not in response.text
    empty_store(client)


def test_sample_is_in_both_build_inputs() -> None:
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    resources = config["tool"]["setuptools"]["package-data"]["coc_runner"]
    assert "scenarios/last-empty-car.json" in resources
    builder = (root / "scripts/Build-InternalLauncherExe.ps1").read_text(encoding="utf-8")
    assert r"coc_runner\scenarios\last-empty-car.json;coc_runner/scenarios" in builder
