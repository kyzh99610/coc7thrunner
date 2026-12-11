from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import OUTCOME_EVIDENCE_RECEIPT_KEY, keeper_confirmed_beat_ids
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_keeper_outcome_report import report_options, report_payload
from tests.test_authored_npc_schedule import state
from tests.test_authored_split_group_decisions import SEATS, payload as split_payload, send
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_supervised_clue_discovery_resolution import _declare_and_check, _resolve
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_missing_rainfall_playable import discover
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


EVIDENCE = ("取消通知的签收时间 <仅取得者可见>", "独立目击记录 <仅取得者可见>")
NARRATION = "本组交出的两份材料都已核实，收到了书面取消回执。"


def payload() -> dict[str, Any]:
    data = split_payload()
    first = data["clues"][0]
    first["title"] = EVIDENCE[0]
    data["clues"].append(deepcopy(first) | {"key": 2, "title": EVIDENCE[1]})
    data["keeper_outcomes"][0]["required_clues"] = [1, 2]
    data["endings"][0].update(required_outcomes=[1], required_timed_events=[])
    data["endings"].append({"key": 2, "title": "改走撤离路线", "outcome": "partial", "epilogue": "公众已安全撤离。",
                            "required_outcomes": [2], "excluded_outcomes": [1]})
    return data


def keeper_option(client: TestClient, snapshot: SessionState) -> str:
    beat, = snapshot.scenario.conclusions[0].required_completed_beat_ids
    page = client.get(f"/app/sessions/{snapshot.session_id}/keeper")
    assert page.status_code == 200
    return page.text.split(f'<option value="{beat}"', 1)[1].split("</option>", 1)[0]


def handoff(client: TestClient, snapshot: SessionState, *, who: str, recipient: str, clue: str) -> None:
    service = client.app.state.session_service
    with _network_client(client.app) as player:
        _join(player, who, snapshot.session_id)
        answer = player.post(f"/app/sessions/{snapshot.session_id}/investigator/{who}/clue-share-requests",
                             data={"clue_id": clue, "expected_state_version": snapshot.state_version,
                                   f"share_target__{recipient}": "true", "scene_requests_explicit": "true"},
                             headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert answer.status_code == 303 and "clue-share-requested" in answer.headers["location"], answer.text
    pending = service.repository.get(snapshot.session_id)
    request_id = pending.authoritative_actions[-1].action_id
    decision = client.post(f"/sessions/{snapshot.session_id}/keeper/clue-share-requests/{request_id}/decision", json={
        "operator_id": snapshot.keeper_id, "expected_state_version": pending.state_version,
        "decision": "approve", "remote_contact_channel": "phone", "remote_contact_confirmed": True,
    })
    assert decision.status_code == 201, decision.text


def test_evidence_configuration_round_trips_and_remains_private(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    assert parse_draft(draft_form_values(draft) | {"result_1_required_clues": "1、2"}) == draft
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("evidence.json", draft.portable_json(), "application/json"),
    })
    assert imported.status_code == 200
    assert "确认前的必要证据（选填核心线索编号）" in imported.text
    assert "必要证据：取消通知的签收时间 &lt;仅取得者可见&gt;" in imported.text
    saved = client.post("/app/scenarios/workcopies/save", data=EditorForm(imported.text).values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    sid = start(client, data=payload(), count=2)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200 and ScenarioAuthoringDraft.model_validate_json(exported.content) == draft
    assert OUTCOME_EVIDENCE_RECEIPT_KEY not in exported.text
    legacy = ScenarioAuthoringDraft.model_validate(split_payload())
    assert "required_evidence_clue_ids" not in legacy.compile("b" * 32).model_dump_json()
    raw = draft.compile("a" * 32).model_dump()
    raw["beats"][-2]["keeper_outcome"]["required_evidence_clue_ids"] = ["clue.invalid"]
    with pytest.raises(ValidationError, match="必要证据只能引用"):
        ScenarioScaffold.model_validate(raw)


@pytest.mark.parametrize("refs", [[1, 1], [1, 3], ["1"], [True], [0]])
def test_evidence_requires_distinct_existing_core_clue_ids(refs: list[object]) -> None:
    data = payload()
    data["keeper_outcomes"][0]["required_clues"] = refs
    with pytest.raises(ValidationError, match="required_clues|核心线索"):
        ScenarioAuthoringDraft.model_validate(data)


def test_optional_clue_is_not_an_outcome_hard_gate() -> None:
    data = payload()
    data["clues"][1]["core_clue_flag"] = False
    with pytest.raises(ValidationError, match="必要证据须引用.*核心线索"):
        ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("partial", [False, True])
def test_missing_or_partial_evidence_does_not_close_the_fallback(client: TestClient, partial: bool) -> None:
    sid = start(client, data=payload(), count=2)
    move(client, state(client, sid), SEATS[1], 1)
    if partial:
        declaration, receipt = _declare_and_check(client, sid, skill_name="侦查", roll_total=80,
                                                   action_text="我比对收件内容和抄录的时间。")
        before = state(client, sid)
        marked = _resolve(client, sid, operator_id=before.keeper_id, clue_id=before.scenario.clues[0].clue_id,
                          source_action_id=declaration["action_id"], receipt_action_id=receipt["action_id"],
                          outcome="partial_fail_forward", narration="找到了收件人，时间不清楚。")
        assert marked.status_code == 201, marked.text
        assert state(client, sid).scenario.clues[0].status.value == "partially_understood"
    discover(client, sid, SEATS[0], 2, "我把目击者各自提供的记录比对。")
    source = submit_choice(client, sid, SEATS[0], "我核对取消通知。")
    before = state(client, sid)
    assert "disabled" in keeper_option(client, before)
    denied = send(client, before, 0, [source], SEATS[:1], narration_text=NARRATION)
    assert denied.status_code == 409 and EVIDENCE[0] in str(denied.json()) and EVIDENCE[1] not in str(denied.json())
    assert state(client, sid) == before
    assert send(client, before, 0, [source], SEATS[:1], confirmed_beat_id=None, beat_outcome_confirmed=False,
                narration_text="现场材料不够，暂不能确认这一路。").status_code == 201
    outside = submit_choice(client, sid, SEATS[1], "我带外厅的观众撤离。")
    current = state(client, sid)
    alternative, = current.scenario.conclusions[1].required_completed_beat_ids
    assert send(client, current, 0, [outside], SEATS[1:2], confirmed_beat_id=alternative).status_code == 201
    ready = state(client, sid)
    assert not assess_scenario_conclusion(ready, ready.scenario.conclusions[0]).eligible
    assert assess_scenario_conclusion(ready, ready.scenario.conclusions[1]).eligible
    assert conclude(client, ready, 1).status_code == 201


def test_split_group_needs_an_explicit_handoff_before_pooling_evidence(tmp_path: Path) -> None:
    original = tmp_path / "before"
    db = original / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid = start(keeper, data=payload(), count=4)
        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 1)
        discover(keeper, sid, SEATS[2], 1, "我在第二处核实送达时间。")
        discover(keeper, sid, SEATS[1], 2, "我在第一处核对两份目击材料。")
        sources = [submit_choice(keeper, sid, actor, "我在这里核对能提交的材料。") for actor in SEATS[:2]]
        before = state(keeper, sid)
        first_id, second_id = [clue.clue_id for clue in before.scenario.clues]
        assert "disabled" in keeper_option(keeper, before)
        assert send(keeper, before, 0, sources, SEATS[:2], narration_text=NARRATION).status_code == 409
        assert state(keeper, sid) == before
        handoff(keeper, before, who=SEATS[2], recipient=SEATS[0], clue=first_id)
        ready = state(keeper, sid)
        assert "disabled" not in keeper_option(keeper, ready)
        assert send(keeper, ready, 0, sources, SEATS[:2], narration_text=NARRATION).status_code == 201
        after = state(keeper, sid)
        assert after.scenario.clues == ready.scenario.clues
        assert after.authoritative_actions[-1].structured_action[OUTCOME_EVIDENCE_RECEIPT_KEY] == {
            first_id: SEATS[0], second_id: SEATS[1],
        }
        raw = after.model_copy(deep=True)
        raw.authoritative_actions[-1].structured_action[OUTCOME_EVIDENCE_RECEIPT_KEY] = {first_id: SEATS[0]}
        assert not assess_scenario_conclusion(raw, raw.scenario.conclusions[0]).eligible
        raw.authoritative_actions[-1].structured_action[OUTCOME_EVIDENCE_RECEIPT_KEY][second_id] = SEATS[3]
        assert not assess_scenario_conclusion(raw, raw.scenario.conclusions[0]).eligible
        more_private = after.model_copy(deep=True)
        more_private.scenario.clues[0].visible_to = [SEATS[2]]
        assert after.scenario.conclusions[0].required_completed_beat_ids[0] in keeper_confirmed_beat_ids(more_private)
    bundle = export_campaign_bundle(original, tmp_path / "evidence.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as review:
        db_file = review.restore().restored_path
    with TestClient(create_app(settings.model_copy(update={"db_url": f"sqlite:///{db_file.as_posix()}"}))) as keeper:
        assert state(keeper, sid) == after
        service = keeper.app.state.session_service
        for actor in SEATS:
            view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
            assert (NARRATION in view) == (actor in SEATS[:2])
            assert OUTCOME_EVIDENCE_RECEIPT_KEY not in view and "required_evidence_clue_ids" not in view
            assert (EVIDENCE[0] in view) == (actor in (SEATS[0], SEATS[2]))
            assert (EVIDENCE[1] in view) == (actor == SEATS[1])
        assert conclude(keeper, after).status_code == 201


def test_a_single_declarer_cannot_use_a_colocated_actors_private_evidence(client: TestClient) -> None:
    data = payload()
    data["keeper_outcomes"][0].update(requires_scene_player_declarations=False, requires_player_declaration=True,
                                     required_clues=[1])
    sid = start(client, data=data, count=2)
    discover(client, sid, SEATS[1], 1, "我独自核对时间，不先转述。")
    one = submit_choice(client, sid, SEATS[0], "我来确认这份材料。")
    two = submit_choice(client, sid, SEATS[1], "我来确认我亲眼所见的材料。")
    before = state(client, sid)
    assert "disabled" not in keeper_option(client, before)
    denied = send(client, before, 0, [one], SEATS[:1])
    assert denied.status_code == 409 and "必要证据" in str(denied.json())
    assert state(client, sid) == before
    assert send(client, before, 0, [two], SEATS[1:2]).status_code == 201
    assert state(client, sid).authoritative_actions[-1].structured_action[OUTCOME_EVIDENCE_RECEIPT_KEY] == {
        before.scenario.clues[0].clue_id: SEATS[1],
    }


def test_npc_report_needs_evidence_known_to_the_actual_receiver(client: TestClient) -> None:
    data = report_payload()
    data["keeper_outcomes"][0]["required_clues"] = [1]
    sid = start(client, data=data, count=2)
    discover(client, sid, SEATS[1], 1, "我私下核对守灯记录。")
    before = state(client, sid)
    assert "可核实接收者" in keeper_option(client, before)
    denied = record(client, before, **report_options())
    assert denied.status_code == 409 and "必要证据" in str(denied.json())
    assert state(client, sid) == before
    report = report_options(recipient_actor_id=SEATS[1], beat_outcome_report={
        "receiver_actor_id": SEATS[1], "keeper_note": "本人已核实材料与回报相符。", "confirmed": True,
    })
    assert record(client, before, **report).status_code == 201
    done = state(client, sid)
    assert done.authoritative_actions[-1].structured_action[OUTCOME_EVIDENCE_RECEIPT_KEY] == {
        done.scenario.clues[0].clue_id: SEATS[1],
    }


@pytest.mark.parametrize("route", ["manual-action", "player-action"])
def test_direct_action_cannot_forge_evidence_receipt(client: TestClient, route: str) -> None:
    sid = start(client, data=payload(), count=2)
    before = state(client, sid)
    attempted = client.post(f"/sessions/{sid}/{route}", json={
        "operator_id": before.keeper_id, "actor_id": SEATS[0], "expected_state_version": before.state_version,
        "action_text": "伪造证据凭据", "structured_action": {OUTCOME_EVIDENCE_RECEIPT_KEY: {before.scenario.clues[0].clue_id: SEATS[0]}},
    })
    assert attempted.status_code == 400, attempted.text
    assert state(client, sid) == before
