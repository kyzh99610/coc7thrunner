from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_scene_knowledge import render_keeper_scene_entry_progress
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_authored_alternative_clue_routes import route_payload
from tests.test_authored_scene_entry import _state
from tests.test_keeper_supervised_clue_discovery_resolution import _declare_and_check, _resolve, _start_session


def test_keeper_can_distinguish_partial_evidence_from_an_open_scene(client: TestClient) -> None:
    scenario = ScenarioAuthoringDraft.model_validate(route_payload()).compile("c" * 32)
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode="json"))
    target = scenario.scenes[2]

    def inspect() -> tuple[str, str]:
        before = _state(client, sid)
        page = client.get(f"/app/sessions/{sid}/keeper")
        assert page.status_code == 200
        assert _state(client, sid) == before
        panel = page.text.split('id="keeper-scene-entry-progress"', 1)[1].split("</section>", 1)[0]
        assert "不表示某位调查员取得了这些证据" in panel
        assert "未公开物证 3" not in panel
        return page.text, panel

    page, panel = inspect()
    assert "堤岸灯塔 · 尚未开放 · 核对取证条件" in page
    assert "双份挂号凭条：未核实" in panel
    assert "航道图 &lt;旧版&gt;：未核实" in panel

    for key, roll, outcome in (
        (1, 20, "private_to_investigator"),
        (3, 20, "private_to_investigator"),
        (4, 90, "partial_fail_forward"),
    ):
        action, receipt = _declare_and_check(client, sid, roll_total=roll)
        result = _resolve(client, sid, source_action_id=action["action_id"], receipt_action_id=receipt["action_id"],
                          clue_id=scenario.clues[key - 1].clue_id, outcome=outcome)
        assert result.status_code == 201

    _, panel = inspect()
    assert "路线 2 · 未满足" in panel and "信号灯编号：已有方向，仍待核实" in panel
    assert _state(client, sid).canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.LOCKED

    action, receipt = _declare_and_check(client, sid, actor_id="investigator-2")
    result = _resolve(client, sid, source_action_id=action["action_id"], receipt_action_id=receipt["action_id"],
                      clue_id=scenario.clues[3].clue_id, outcome="private_to_investigator")
    assert result.status_code == 201
    page, panel = inspect()
    assert "堤岸灯塔 · 可进入" in page
    assert "可前往：取证条件已齐" in panel
    assert "路线 1 · 未满足" in panel and "路线 2 · 已满足" in panel
    for seat in range(1, 5):
        player = client.get(f"/app/sessions/{sid}/investigator/investigator-{seat}")
        assert player.status_code == 200
        assert "keeper-scene-entry-progress" not in player.text
        assert target.title not in player.text
        if seat not in (1, 2):
            assert "航道图" not in player.text and "信号灯编号" not in player.text


def test_progress_does_not_equate_other_keeper_openings_with_confirmed_evidence(client: TestClient) -> None:
    scenario = ScenarioAuthoringDraft.model_validate(route_payload()).compile("c" * 32)
    sid = _start_session(client, scenario=scenario.model_dump(mode="json"))
    session = _state(client, sid)
    gate = session.canonical_state.scene_gate_runtime[scenario.scenes[2].scene_id]
    gate.status = CanonicalSceneGateStatus.AVAILABLE
    before = session.model_dump()
    panel = render_keeper_scene_entry_progress(session)
    assert "可前往：已另行开放" in panel
    assert "路线 1 · 未满足" in panel and "路线 2 · 未满足" in panel
    assert session.model_dump() == before
