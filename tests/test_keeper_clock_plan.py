from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.config import Settings
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.conftest import client
from tests.test_authored_npc_schedule import clock, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_next_timed_plot import jump
from tests.test_keeper_timed_plot import draft_data, event_path, request_data
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_timed_plot_checkpoints import advance
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE_PLAN = "准备逐项核对私人名单 <keep>"


def setup(client: TestClient) -> str:
    data = draft_data()
    for row in data["timed_plot"][:2]:
        row["clock_checkpoint"] = True
    sid = create(client, form_payload(count=3) | draft_form_values(ScenarioAuthoringDraft.model_validate(data)))
    initial = state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert result.status_code == 303, result.text
    assert clock(client, sid).status_code == 201
    return sid


def path(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/world-time/plan"


def payload(client: TestClient, sid: str, decision: str, **overrides: object) -> dict[str, object]:
    now = state(client, sid)
    return {
        "operator_id": now.keeper_id, "expected_state_version": now.state_version,
        "decision": decision, "confirmed": "true", **overrides,
    }


def plan(client: TestClient, sid: str, decision: str, **overrides: object) -> Response:
    return client.post(path(sid), data=payload(client, sid, decision, **overrides), follow_redirects=False)


def skip(client: TestClient, sid: str, index: int) -> None:
    now = state(client, sid)
    response = client.post(event_path(now, index), json=request_data(now, decision="skip", text="现场核对后不发布。"))
    assert response.status_code == 201, response.text


def test_remaining_clock_plan_survives_two_stops_and_restart(client: TestClient) -> None:
    sid = setup(client)
    original = state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "按计划耗时推进" in page.text
    start = plan(client, sid, "start", hours=10, minutes=20, label=PRIVATE_PLAN)
    assert start.status_code == 303, start.text
    at_first = state(client, sid)
    held = at_first.pending_clock_plan
    assert held is not None and (held.planned_minutes, held.remaining_minutes) == (620, 110)
    assert at_first.canonical_state.world_time_state.elapsed_minutes_total == 510
    assert at_first.timed_plot == original.timed_plot
    assert at_first.authoritative_actions == original.authoritative_actions
    assert at_first.character_states == original.character_states and at_first.investigator_scenes == original.investigator_scenes
    assert len(at_first.timeline) == len(original.timeline) + 1
    assert PRIVATE_PLAN not in at_first.timeline[-1].model_dump_json()
    assert plan(client, sid, "resume").status_code == 409 and state(client, sid) == at_first
    assert advance(client, sid, 1).status_code == 409 and state(client, sid) == at_first

    with TestClient(create_app(client.app.state.settings)) as resumed:
        assert state(resumed, sid) == at_first
        held_html = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert "还剩 1 小时 50 分钟" in held_html and "&lt;keep&gt;" in held_html and PRIVATE_PLAN not in held_html
        assert "继续剩余计划</button>" not in held_html
        skip(resumed, sid, 0)
        resume_request = payload(resumed, sid, "resume")
        assert resumed.post(path(sid), data=resume_request, follow_redirects=False).status_code == 303
        at_second = state(resumed, sid)
        assert at_second.pending_clock_plan.remaining_minutes == 50
        assert at_second.canonical_state.world_time_state.elapsed_minutes_total == 570
        assert resumed.post(path(sid), data=resume_request, follow_redirects=False).status_code == 409
        assert plan(resumed, sid, "resume").status_code == 409 and state(resumed, sid) == at_second
        skip(resumed, sid, 1)
        assert jump(resumed, sid).status_code == 409
        assert plan(resumed, sid, "resume").status_code == 303
        final = state(resumed, sid)
        assert final.pending_clock_plan is None
        assert final.canonical_state.world_time_state.elapsed_minutes_total == 620
        assert final.timed_plot[2].status == "pending"
        assert plan(resumed, sid, "resume").status_code == 409 and state(resumed, sid) == final


def test_discard_does_not_spend_or_rewind_time_or_expose_the_plan(client: TestClient) -> None:
    sid = setup(client)
    assert plan(client, sid, "start", hours=10, minutes=20, label=PRIVATE_PLAN).status_code == 303
    held = state(client, sid)
    with _network_client(client.app) as player:
        actor = "investigator-2"
        _join(player, actor, sid)
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        for output in (
            view.model_dump_json(),
            player.get(f"/app/sessions/{sid}/investigator/{actor}").text,
            player.get(f"/app/sessions/{sid}/investigator/{actor}/recap/export?scope=public&format=json").text,
        ):
            assert PRIVATE_PLAN not in output and "pending_clock_plan" not in output
            assert "还剩 1 小时 50 分钟" not in output
        forbidden = player.post(path(sid), data=payload(client, sid, "discard"),
                                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert forbidden.status_code == 403
    assert state(client, sid) == held
    result = plan(client, sid, "discard")
    assert result.status_code == 303 and "keeper-clock-plan-discarded" in result.headers["location"]
    discarded = state(client, sid)
    assert discarded.pending_clock_plan is None
    assert discarded.canonical_state == held.canonical_state and discarded.timeline == held.timeline
    assert discarded.timed_plot == held.timed_plot and PRIVATE_PLAN not in discarded.audit_log[-1].model_dump_json()
    assert advance(client, sid, 1).status_code == 409
    skip(client, sid, 0)
    assert advance(client, sid, 1).status_code == 201


def test_confirmation_shape_and_concurrent_start_are_fail_closed(client: TestClient) -> None:
    sid = setup(client)
    original = state(client, sid)
    duration = {"hours": 10, "minutes": 20, "label": PRIVATE_PLAN}
    for invalid in ({"confirmed": "yes"}, {"minutes": -1}, {"hours": 169}, {"label": "   "}):
        assert plan(client, sid, "start", **(duration | invalid)).status_code == 400
        assert state(client, sid) == original
    data = payload(client, sid, "start", **duration)
    with ThreadPoolExecutor(max_workers=2) as executor:
        def submit(_: int) -> int:
            return client.post(path(sid), data=data, follow_redirects=False).status_code
        assert sorted(executor.map(submit, range(2))) == [303, 409]
    after = state(client, sid)
    assert after.state_version == original.state_version + 1
    assert after.canonical_state.world_time_state.elapsed_minutes_total == 510
    assert plan(client, sid, "resume", hours=0, minutes=1).status_code == 400
    assert state(client, sid) == after


def test_portable_restore_into_new_storage_resumes_only_the_restored_clock(tmp_path: Path) -> None:
    source = tmp_path / "original"
    source_db = source / "local-data" / "campaigns.sqlite"
    source_db.parent.mkdir(parents=True)
    configured = Settings(db_url="sqlite:///" + source_db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(configured)) as original:
        sid = setup(original)
        assert plan(original, sid, "start", hours=10, minutes=20, label=PRIVATE_PLAN).status_code == 303
        paused = state(original, sid)
        assert paused.pending_clock_plan is not None and paused.pending_clock_plan.remaining_minutes == 110
    source_sha = sha256(source_db.read_bytes()).hexdigest()
    bundle = export_campaign_bundle(source, tmp_path / "in-progress.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    restored_db = restored / "local-data" / "campaigns.sqlite"
    with prepare_campaign_restore(restored, bundle) as review:
        assert not restored_db.is_file() and review.session_count == 1
        assert review.restore().restored_path == restored_db
    with TestClient(create_app(configured.model_copy(update={"db_url": "sqlite:///" + restored_db.as_posix()}))) as target:
        assert state(target, sid) == paused
        assert plan(target, sid, "resume").status_code == 409 and state(target, sid) == paused
        skip(target, sid, 0)
        assert plan(target, sid, "resume").status_code == 303
        continued = state(target, sid)
        assert continued.pending_clock_plan is not None and continued.pending_clock_plan.remaining_minutes == 50
        assert continued.canonical_state.world_time_state.elapsed_minutes_total == 570
    assert sha256(source_db.read_bytes()).hexdigest() == source_sha
