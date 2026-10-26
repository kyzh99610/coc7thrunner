from __future__ import annotations

from copy import deepcopy

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.web_check_prompt import render_keeper_check_requests
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from tests.helpers import make_participant
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend, _start_session
from tests.test_session_import import KEEPER_ID
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action


def menu_snapshot() -> dict:
    participant = make_participant("investigator-1", "调查员甲")
    return {
        "status": "active", "keeper_id": KEEPER_ID, "state_version": 3,
        "participants": [participant], "character_states": {},
        "player_turn_status": {"pending_actions": [{
            "action_id": "source-1", "actor_id": "investigator-1", "text": "我核对维修单。",
        }]},
    }


def test_keeper_ordinary_menu_includes_same_sheet_bases_as_investigator(client: TestClient) -> None:
    sid = _start_session(client)
    _declare_action(client, sid, text="我辨认维修单上的符号，不触碰电路。")
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    assert "电气维修" not in before["participants"][0]["character"]["skills"]
    html = client.get(f"/app/sessions/{sid}/keeper").text
    for name, score in (("电气维修", 10), ("攀爬", 20), ("医学", 1)):
        assert f'<option value="skill:{name}">{name} · {score}</option>' in html
    assert '<select name="check_selection" required><option value="" selected disabled>' in html
    assert "请选择技能或属性" in html
    assert service.snapshot_session(sid) == before


@pytest.mark.parametrize("listed,current,expected,excluded", [
    ({"电气维修": 35}, {"电气维修": 47}, ("电气维修", 47), "电气维修 · 10"),
    ({"电气维修": 35}, {"电气维修": 0}, ("侦查", 25), 'value="skill:电气维修"'),
    ({"密码分析": 42}, {"密码分析": 49}, ("密码分析", 49), "密码分析 · 42"),
    ({"手枪": 41}, {}, ("手枪", 41), 'value="skill:射击（手枪）"'),
    ({"驾驶（汽车）": 65}, {}, ("驾驶（汽车）", 65), 'value="skill:汽车驾驶"'),
    ({"驾驶（汽车）": 65}, {"汽车驾驶": 72}, ("汽车驾驶", 72), 'value="skill:驾驶（汽车）"'),
    ({"驾驶（汽车）": 65}, {"汽车驾驶": 0}, ("侦查", 25), 'value="skill:驾驶（汽车）"'),
])
def test_ordinary_menu_preserves_current_overrides_zero_and_specialization_labels(
    listed: dict[str, int], current: dict[str, int], expected: tuple[str, int], excluded: str,
) -> None:
    snapshot = menu_snapshot()
    snapshot["participants"][0]["character"]["skills"] = listed
    snapshot["character_states"] = {"investigator-1": {"skill_baseline": current}}
    before = deepcopy(snapshot)
    html = render_keeper_check_requests("session-test", snapshot)
    name, score = expected
    assert f'<option value="skill:{name}">{name} · {score}</option>' in html
    assert excluded not in html and snapshot == before


def test_ordinary_menu_does_not_invent_era_training_or_unlisted_specializations() -> None:
    snapshot = menu_snapshot()
    snapshot["participants"][0]["character"]["skills"] = {}
    html = render_keeper_check_requests("session-test", snapshot)
    for name in ("计算机使用", "电子学", "克苏鲁神话", "科学（核物理）", "信用评级"):
        assert f'value="skill:{name}"' not in html
    attrs = snapshot["participants"][0]["character"]["attributes"]
    assert f'闪避 · {attrs["dexterity"] // 2}</option>' in html
    assert f'母语 · {attrs["education"]}</option>' in html
    assert '<option value="attribute:strength">力量 · ' in html


def test_legacy_menu_without_attributes_keeps_only_explicit_scores() -> None:
    snapshot = menu_snapshot()
    snapshot["participants"][0]["character"] = {"skills": {"档案核对": 46}}
    html = render_keeper_check_requests("session-test", snapshot)
    assert '<option value="skill:档案核对">档案核对 · 46</option>' in html
    assert 'value="skill:电气维修"' not in html


@pytest.mark.parametrize("current,score", [(None, 10), (43, 43)])
def test_keeper_can_request_base_skill_and_investigator_executes_locked_value_once(
    client: TestClient, current: int | None, score: int,
) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    if current is not None:
        saved = service.repository.get(sid)
        version = saved.state_version
        saved.character_states["investigator-1"].skill_baseline["电气维修"] = current
        saved.state_version += 1
        service.repository.save(saved, expected_version=version, reason="synthetic_trained_electrical_skill")
    source = _declare_action(client, sid, text="我辨认维修单上的符号，不触碰设备。")
    backend = RecordingDiceBackend(55)
    service.dice_execution_backend = backend
    before = service.snapshot_session(sid)
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        "operator_id": KEEPER_ID, "target_actor_id": "investigator-1",
        "source_player_action_id": source, "check_selection": "skill:电气维修",
        "difficulty": "hard", "dice_modifier": "normal", "expected_state_version": before["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 303
    assert not backend.requests
    state = service.repository.get(sid)
    prompt = pending_check_prompts(state)[0]
    assert prompt.structured_action["target_value"] == score
    assert prompt.structured_action["required_target"] == score // 2
    assert prompt.action_id not in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text
    own = f"/app/sessions/{sid}/investigator/investigator-1"
    assert "电气维修" in client.get(own).text
    data = {"check_prompt_action_id": prompt.action_id, "expected_state_version": state.state_version}
    assert client.post(own + "/requested-check", data=data, follow_redirects=False).status_code == 303
    after = service.snapshot_session(sid)
    receipt = after["authoritative_actions"][-1]["structured_action"]
    assert receipt["target_value"] == score and receipt["roll"]["total"] == 55
    assert receipt["success"] is False and receipt["fail_forward_required"] is True
    assert len(backend.requests) == 1 and backend.requests[0].target_value == score
    assert after["scenario"] == before["scenario"] and after["current_scene"] == before["current_scene"]
    assert client.post(own + "/requested-check", data=data, follow_redirects=False).status_code == 409
    assert service.snapshot_session(sid) == after and len(backend.requests) == 1


def test_driving_menu_card_and_locked_roll_share_trained_score(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    saved = service.repository.get(sid)
    version = saved.state_version
    saved.participants[0].character.skills["驾驶（汽车）"] = 65
    saved.character_states["investigator-1"].skill_baseline["驾驶（汽车）"] = 65
    saved.state_version += 1
    service.repository.save(saved, expected_version=version, reason="synthetic_trained_driving")
    source = _declare_action(client, sid, text="我开车缓慢驶离码头，等候 Keeper 指定检定。")
    before = service.snapshot_session(sid)
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert '<option value="skill:驾驶（汽车）">驾驶（汽车） · 65</option>' in keeper
    assert 'value="skill:汽车驾驶"' not in keeper
    own = f"/app/sessions/{sid}/investigator/investigator-1"
    card = client.get(own + "/character-card.json").json()
    skills = {item["name"]: item["regular"] for item in card["skills"]}
    assert skills["驾驶（汽车）"] == 65 and "汽车驾驶" not in skills
    assert service.snapshot_session(sid) == before
    backend = RecordingDiceBackend(55)
    service.dice_execution_backend = backend
    data = {
        "operator_id": KEEPER_ID, "target_actor_id": "investigator-1",
        "source_player_action_id": source, "difficulty": "hard", "dice_modifier": "normal",
        "expected_state_version": before["state_version"],
    }
    stale = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        **data, "check_selection": "skill:汽车驾驶",
    }, follow_redirects=False)
    assert stale.status_code == 400
    assert service.snapshot_session(sid) == before and not backend.requests
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        **data, "check_selection": "skill:驾驶（汽车）",
    }, follow_redirects=False)
    assert response.status_code == 303
    state = service.repository.get(sid)
    prompt = pending_check_prompts(state)[0]
    assert prompt.structured_action["target_value"] == 65
    assert prompt.structured_action["required_target"] == 32
    assert not backend.requests
    rolled = client.post(own + "/requested-check", data={
        "check_prompt_action_id": prompt.action_id, "expected_state_version": state.state_version,
    }, follow_redirects=False)
    assert rolled.status_code == 303
    assert len(backend.requests) == 1 and backend.requests[0].target_value == 65
    receipt = service.snapshot_session(sid)["authoritative_actions"][-1]["structured_action"]
    assert receipt["target_value"] == 65 and receipt["roll"]["total"] == 55
