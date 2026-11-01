from __future__ import annotations

from types import ModuleType

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import BeatCondition
from coc_runner.main import create_app
from tests import test_blackout_clinic_playable_module as clinic
from tests import test_guesthouse_playable_module as guesthouse
from tests import test_midnight_archive_playable_module as archive


ROUTES = {
    "archive": (archive, "beat.archive_secure_evidence", (
        ("clue", "clue.burned_memo"), ("move", "scene.archive_repair_shed"),
        ("clue", "clue.burn_mark"), ("clue", "clue.archive_duplicate_register"),
        ("clue", "clue.archive_repair_tag"),
    )),
    "guesthouse": (guesthouse, "beat.guesthouse_crosscheck_voice", (
        ("clue", "clue.old_floorplan"), ("move", "scene.guesthouse_service_yard"),
        ("clue", "clue.office_ledger"), ("clue", "clue.cellar_sigil"),
        ("clue", "clue.guesthouse_voice_trace"),
    )),
    "clinic": (clinic, "beat.clinic_crosscheck_transfer", (
        ("clue", "clue.intake_log"), ("move", "scene.clinic_service_yard"),
        ("clue", "clue.clinic_transfer_ledger"), ("clue", "clue.clinic_power_work_order"),
        ("move", "scene.clinic_observation"), ("clue", "clue.clinic_handover_receipt"),
    )),
}
PARTIAL_CASES = (
    ("archive", "clue.archive_duplicate_register"), ("archive", "clue.archive_repair_tag"),
    ("guesthouse", "clue.office_ledger"), ("guesthouse", "clue.cellar_sigil"),
    ("guesthouse", "clue.guesthouse_voice_trace"), ("clinic", "clue.clinic_transfer_ledger"),
    ("clinic", "clue.clinic_power_work_order"), ("clinic", "clue.clinic_handover_receipt"),
)


def _discovery(
    client: TestClient, module: ModuleType, sid: str, clue_id: str, outcome: str,
) -> Response:
    source = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-4", "expected_state_version": module._snapshot(client, sid)["state_version"],
        "action_text": "我核对当前允许查看的原件与另一份副本，分别记录清楚的内容与仍待确认的部分。",
    })
    assert source.status_code == 202
    return client.post(f"/sessions/{sid}/keeper/clues/{clue_id}/discovery-resolution", json={
        "operator_id": module.KEEPER, "expected_state_version": module._snapshot(client, sid)["state_version"],
        "source_player_action_id": source.json()["authoritative_action"]["action_id"],
        "no_check_required_confirmed": True, "no_check_reason": "工作人员允许检查原件，由 Keeper 判断是否已经核验完整。",
        "outcome": outcome, "resolution_confirmed": True,
        "result_narration": "只有部分内容可读，仍需沿副本与证言路径核对。" if outcome == "partial_fail_forward"
                            else "已用新取得的副本逐项核对本次原件，具体信息仅给选定接收者，不替他们决定处置。",
    })


@pytest.mark.parametrize("name,target", PARTIAL_CASES)
@pytest.mark.parametrize("outcome", ["shared_with_party", "private_to_investigator"])
def test_final_evidence_requires_full_follow_up_without_closing_alternative_paths(
    client: TestClient, name: str, target: str, outcome: str,
) -> None:
    module, evidence_beat, route = ROUTES[name]
    sid = module._start(client, 4)
    initial = module._snapshot(client, sid)
    for kind, item in route:
        if kind == "move":
            module._move(client, sid, item)
        elif item == target:
            assert _discovery(client, module, sid, item, "partial_fail_forward").status_code == 201
        else:
            module._investigate(client, sid, "investigator-4", "我核对当前现场允许查看的原件与工作人员说明。", item)
    partial = module._snapshot(client, sid)
    clue = next(c for c in partial["scenario"]["clues"] if c["clue_id"] == target)
    assert clue["status"] == "partially_understood"
    assert len(clue["alternate_paths"]) >= 2 and clue["fail_forward_text"]
    assert evidence_beat not in partial["progress_state"]["completed_beats"]
    objective_texts = [objective["text"] for scene in partial["scenario"]["scenes"]
                       for objective in scene["scene_objectives"] if objective.get("beat_id") == evidence_beat]
    assert objective_texts and not set(objective_texts).intersection(partial["progress_state"]["completed_objectives"])
    module._close_prompts(client, sid)
    before = module._snapshot(client, sid)
    assert module._resolve(client, sid).status_code == 400
    assert module._snapshot(client, sid) == before
    current_scene = next(scene for scene in before["scenario"]["scenes"]
                         if scene["scene_id"] == before["current_scene"]["scene_id"])
    if target not in current_scene["linked_clue_ids"]:
        location = next(scene["scene_id"] for scene in before["scenario"]["scenes"]
                        if scene["revealed"] and target in scene["linked_clue_ids"])
        module._move(client, sid, location)
        before = module._snapshot(client, sid)

    # A new investigation source is still possible; declaring it alone is not evidence.
    source = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-4", "expected_state_version": before["state_version"],
        "action_text": "我改用副本并向知情人逐项核对先前模糊的文字，不重复使用已裁定的旧声明。",
    })
    assert source.status_code == 202
    declared = module._snapshot(client, sid)
    body = {"operator_id": module.KEEPER, "expected_state_version": declared["state_version"],
        "source_player_action_id": source.json()["authoritative_action"]["action_id"],
        "no_check_required_confirmed": True, "no_check_reason": "新的副本已清楚可读，并经知情人逐项核对。",
        "outcome": outcome, "result_narration": "新的原件与副本已经逐项核对，不据此替玩家行动或认定犯罪动机。"}
    path = f"/sessions/{sid}/keeper/clues/{target}/discovery-resolution"
    assert client.post(path, json={**body, "resolution_confirmed": False}).status_code == 400
    assert module._snapshot(client, sid) == declared
    assert client.post(path, json={**body, "resolution_confirmed": True}).status_code == 201
    full = module._snapshot(client, sid)
    assert evidence_beat in full["progress_state"]["completed_beats"]
    assert set(objective_texts) <= set(full["progress_state"]["completed_objectives"])
    module._close_prompts(client, sid)
    assert module._resolve(client, sid).status_code == 201
    complete = module._snapshot(client, sid)
    for actor, sheet in complete["character_states"].items():
        for field in ("current_hit_points", "current_sanity", "current_magic_points", "current_luck", "inventory", "status_effects"):
            assert sheet[field] == initial["character_states"][actor][field]
        text = client.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": actor}).text
        assert (clue["text"] in text) == (outcome == "shared_with_party" or actor == "investigator-4")
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert module._snapshot(restarted, sid) == complete


@pytest.mark.parametrize("name", ROUTES)
def test_new_evidence_policy_never_rewrites_legacy_saved_conditions(client: TestClient, name: str) -> None:
    module, evidence_beat, _ = ROUTES[name]
    factory = {"archive": archive.midnight_archive_payload, "guesthouse": guesthouse.whispering_guesthouse_payload,
               "clinic": clinic.blackout_clinic_payload}[name]
    legacy = factory()
    beat = next(item for item in legacy["beats"] if item["beat_id"] == evidence_beat)
    clue_ids = [clue for route_name, clue in PARTIAL_CASES if route_name == name]
    condition = {"all_of": [{"clue_discovered": {"clue_id": clue}} for clue in clue_ids]}
    beat["complete_conditions"] = beat["complete_when"] = condition
    sid = module._start(client, scenario=legacy)
    before = module._snapshot(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert module._snapshot(restarted, sid) == before
        saved = next(item for item in before["scenario"]["beats"] if item["beat_id"] == evidence_beat)
        assert saved["complete_conditions"] == BeatCondition.model_validate(condition).model_dump(mode="json")
