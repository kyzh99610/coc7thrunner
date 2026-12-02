from __future__ import annotations

import re

from fastapi.testclient import TestClient
import pytest

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_fog_harbor_multi_investigator_round import _create_session, _snapshot, _start, _submit
from tests.test_fog_harbor_opening_routes import (
    CAVE, DOCK, EXTERIOR, FOOTPRINTS, INN, MECHANISM, MESSAGE, _move, _resolve, _source,
)
from tests.test_keeper_supervised_scenario_resolution import _confirm_fog_harbor_rescue


LEDGER = "clue.fog_harbor_missing_ledger_page"
MECHANISM_CLUE = "clue.fog_harbor_tide_mechanism"
SIGNAL = "clue.fog_harbor_cave_signal"
MANIFEST = "clue.fog_harbor_smuggling_manifest"
CONTRADICTION = "beat.fog_harbor_contradiction"
WITNESS = "beat.fog_harbor_witness"
RESCUE = "beat.fog_harbor_rescue"


def _discover(
    client: TestClient, sid: str, keeper: str, actor: str, clue: str, text: str,
    *, outcome: str = "shared_with_party",
) -> None:
    _submit(client, sid, actor, text)
    response = _resolve(client, sid, keeper, _source(client, sid, actor), clue, outcome=outcome)
    assert response.status_code == 303, re.findall(r'class="detail-error"[^>]*>([^<]+)', response.text)


def _unlocked(client: TestClient, sid: str, scene: str) -> bool:
    return next(item["revealed"] for item in _snapshot(client, sid)["scenario"]["scenes"] if item["scene_id"] == scene)


def _move_table(client: TestClient, sid: str, keeper: str, scene: str) -> None:
    moved = client.post(f"/app/sessions/{sid}/keeper/scene-transition", data={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "target_scene_id": scene, "reason": "全队同意前往已经分别核验过的地点。", "transition_confirmed": "true",
    }, follow_redirects=False)
    assert moved.status_code == 303


@pytest.mark.parametrize("first_clue", [FOOTPRINTS, LEDGER])
def test_two_verified_material_leads_open_mechanism_without_witness_in_either_order(
    client: TestClient, first_clue: str,
) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻", "许霁", "陆旻")
    _start(client, sid, keeper)
    service = client.app.state.session_service
    alan = service.repository.get(sid).canonical_state.npc_runtime["npc.fog_harbor.alan"]
    assert _move(client, sid, keeper, actors[:2], EXTERIOR).status_code == 303
    assert _move(client, sid, keeper, actors[2:], INN).status_code == 303
    evidence = {
        FOOTPRINTS: (actors[0], "我逐一对照钟楼后门与码头两处鞋印的纹路。"),
        LEDGER: (actors[2], "我把柜台下的复写纸拿到灯边，核对第三夜的来客记录。"),
    }
    other = LEDGER if first_clue == FOOTPRINTS else FOOTPRINTS
    first_actor, first_text = evidence[first_clue]
    other_actor, other_text = evidence[other]
    _discover(client, sid, keeper, first_actor, first_clue, first_text, outcome="shared_with_original_group")
    assert not _unlocked(client, sid, MECHANISM)
    _discover(client, sid, keeper, other_actor, other, other_text, outcome="partial_fail_forward")
    assert not _unlocked(client, sid, MECHANISM)
    assert _move(client, sid, keeper, actors[:2], MECHANISM).status_code == 400
    _submit(client, sid, actors[1], "我仍在广场等候同伴回报，未进入钟楼内部。")
    _discover(client, sid, keeper, other_actor, other, other_text, outcome="shared_with_original_group")
    after = _snapshot(client, sid)
    assert _unlocked(client, sid, MECHANISM)
    assert not _unlocked(client, sid, CAVE)
    assert CONTRADICTION in after["progress_state"]["completed_beats"]
    assert WITNESS not in after["progress_state"]["completed_beats"]
    assert next(c for c in after["scenario"]["clues"] if c["clue_id"] == MESSAGE)["status"] == "undiscovered"
    state = service.repository.get(sid)
    assert state.canonical_state.npc_runtime["npc.fog_harbor.alan"] == alan
    assert {item.actor_id for item in inspect_player_turn(state).source_actions} == {actors[1]}
    for actor, forbidden in [(actors[0], LEDGER), (actors[1], LEDGER), (actors[2], FOOTPRINTS), (actors[3], FOOTPRINTS)]:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        body = next(c["text"] for c in after["scenario"]["clues"] if c["clue_id"] == forbidden)
        assert body not in view
        assert MESSAGE not in after["character_states"][actor]["clue_ids"]
    assert after["investigator_scenes"][actors[0]]["scene_id"] == EXTERIOR
    assert after["investigator_scenes"][actors[2]]["scene_id"] == INN


def test_fog_harbor_material_route_reaches_normal_full_ending_after_restart(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻")
    _start(client, sid, keeper)
    actor = actors[0]
    _discover(client, sid, keeper, actor, FOOTPRINTS, "我核对潮湿石阶与钟楼后门的足迹纹路。")
    _move_table(client, sid, keeper, INN)
    _discover(client, sid, keeper, actor, LEDGER, "我核对压痕上留下的时间和来客登记。")
    _move_table(client, sid, keeper, MECHANISM)
    _discover(client, sid, keeper, actor, MECHANISM_CLUE, "我沿传动杆逐项检查铜销、钢索和刻度。")
    _move_table(client, sid, keeper, CAVE)
    _discover(client, sid, keeper, actor, SIGNAL, "我停下听回声，按三短一长敲击，观察洞内是否回应。")
    saved = _snapshot(client, sid)
    assert RESCUE not in saved["progress_state"]["completed_beats"]
    assert WITNESS not in saved["progress_state"]["completed_beats"]

    settings = client.app.state.settings.model_copy(deep=True)
    with TestClient(create_app(settings)) as resumed:
        assert _snapshot(resumed, sid) == saved
        _confirm_fog_harbor_rescue(resumed, session_id=sid, keeper_id=keeper)
        _discover(resumed, sid, keeper, actor, MANIFEST, "我取出受潮货签夹层，将可辨的日期和登记核对后封存。")
        _move_table(resumed, sid, keeper, DOCK)
        before = _snapshot(resumed, sid)
        outcome = resumed.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
            "operator_id": keeper, "expected_state_version": before["state_version"],
            "conclusion_id": "conclusion.fog_harbor_resolved", "resolution_confirmed": True,
            "public_epilogue": "人在涨潮前获救，货签装入干燥袋；回到码头，队伍确认人员和记录齐全。",
            "override_confirmed": False,
        })
        assert outcome.status_code == 201, outcome.text
        finished = _snapshot(resumed, sid)
        assert finished["status"] == "completed" and finished["scenario_resolution"]["eligibility_met"]
        assert finished["scenario_resolution"]["override_reason"] is None
        assert WITNESS not in finished["progress_state"]["completed_beats"]
        assert next(c for c in finished["scenario"]["clues"] if c["clue_id"] == MESSAGE)["status"] == "undiscovered"


def test_saved_witness_locked_module_is_not_rewritten_on_reopen(client: TestClient) -> None:
    legacy = build_fog_harbor_bells_scenario().model_dump(mode="json")
    legacy_beat = next(beat for beat in legacy["beats"] if beat["beat_id"] == CONTRADICTION)
    legacy_beat["unlock_conditions"] = {"beat_status_is": {"beat_id": WITNESS, "status": "completed"}}
    opened = client.post("/sessions/start", json={
        "keeper_id": "keeper-old-plot", "keeper_name": "旧案主持人", "scenario": legacy,
        "participants": [make_participant("investigator-1", "启闻")],
    })
    assert opened.status_code == 201
    sid, keeper = opened.json()["session_id"], "keeper-old-plot"
    _start(client, sid, keeper)
    _discover(client, sid, keeper, "investigator-1", FOOTPRINTS, "我核实两处鞋印。")
    _move_table(client, sid, keeper, INN)
    _discover(client, sid, keeper, "investigator-1", LEDGER, "我核对账册压痕。")
    before = _snapshot(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert _snapshot(reopened, sid) == before
        assert not _unlocked(reopened, sid, MECHANISM)
        _discover(reopened, sid, keeper, "investigator-1", MESSAGE, "我核对短信。")
        assert _unlocked(reopened, sid, MECHANISM)
