from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.models import (
    CharacterAttributes,
    InvestigatorSkillCheckRequest,
    StartChaseRequest,
)


def test_sheet_baselines_preserve_explicit_and_current_scores() -> None:
    attributes = CharacterAttributes(
        strength=50,
        constitution=55,
        size=60,
        dexterity=65,
        appearance=45,
        intelligence=70,
        power=60,
        education=75,
    )
    scores = effective_investigator_skill_scores(
        attributes=attributes,
        listed_skills={"侦查": 70, "跳跃": 55, "急救": 0, "密码分析": 42},
        current_skills={"跳跃": 63},
    )
    assert scores["攀爬"] == 20
    assert scores["跳跃"] == 63
    assert scores["闪避"] == 32
    assert scores["母语"] == 75
    assert scores["侦查"] == 70
    assert scores["急救"] == 0
    assert scores["密码分析"] == 42
    assert "计算机使用" not in scores
    assert "电子学" not in scores
    assert "克苏鲁神话" not in scores
    assert "驾驶（汽车）" not in scores


def test_missing_attributes_keeps_legacy_explicit_skill_view() -> None:
    assert effective_investigator_skill_scores(
        attributes=None,
        listed_skills={"侦查": 70},
        current_skills={"侦查": 80},
    ) == {"侦查": 80}


@pytest.mark.parametrize("label", ["驾驶（汽车）", "驾驶(汽车)", " 驾驶 （ 汽车 ） "])
@pytest.mark.parametrize("current", [None, 72, 0])
def test_trained_driving_replaces_car_base_without_merging_other_specializations(
    label: str, current: int | None,
) -> None:
    attributes = CharacterAttributes(
        strength=50, constitution=55, size=60, dexterity=65,
        appearance=45, intelligence=70, power=60, education=75,
    )
    listed = {label: 65, "驾驶（船）": 1, "操作重型机械": 8}
    overrides = {} if current is None else {"汽车驾驶": current}
    scores = effective_investigator_skill_scores(
        attributes=attributes, listed_skills=listed, current_skills=overrides,
    )
    driving = {name: score for name, score in scores.items()
               if name == "汽车驾驶" or "汽车" in name}
    assert driving == ({label: 65} if current is None else {"汽车驾驶": current})
    assert scores["驾驶（船）"] == 1 and scores["操作重型机械"] == 8
    assert listed[label] == 65 and overrides == ({} if current is None else {"汽车驾驶": current})


def test_untrained_car_driving_keeps_sheet_base_and_reverse_alias_override() -> None:
    attributes = CharacterAttributes(
        strength=50, constitution=55, size=60, dexterity=65,
        appearance=45, intelligence=70, power=60, education=75,
    )
    assert effective_investigator_skill_scores(
        attributes=attributes, listed_skills={},
    )["汽车驾驶"] == 20
    assert effective_investigator_skill_scores(
        attributes=None, listed_skills={"汽车驾驶": 65},
        current_skills={"驾驶（汽车）": 0},
    ) == {"驾驶（汽车）": 0}


def test_quick_character_can_use_sheet_base_skill_in_chase(client: TestClient) -> None:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "基础技能测试 Keeper",
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "调查员甲",
            "investigator_2_name": "调查员乙",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_id = created.headers["location"].removeprefix("/app/sessions/")
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    actor_id = snapshot["participants"][0]["actor_id"]
    assert "跳跃" not in snapshot["participants"][0]["character"]["skills"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": snapshot["keeper_id"], "target_status": "active"},
    )
    assert activated.status_code == 200
    snapshot = service.snapshot_session(session_id)
    ordinary_page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
    assert '<select name="skill_name" required><option value="" selected disabled>' in ordinary_page.text
    assert '<option value="攀爬">攀爬 (20)</option>' in ordinary_page.text
    assert "未记录的通用技能使用空白人物卡初始值" in ordinary_page.text
    assert '<option value="" selected disabled>请选择急救技能</option>' in ordinary_page.text
    first_aid_value = snapshot["participants"][0]["character"]["skills"].get("急救", 30)
    assert f'<option value="急救">急救 ({first_aid_value})</option>' in ordinary_page.text
    ordinary_check = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id=actor_id,
            skill_name="攀爬",
            expected_state_version=snapshot["state_version"],
        ),
    )
    assert ordinary_check.skill_value == 20
    snapshot = service.snapshot_session(session_id)
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=snapshot["keeper_id"],
            quarry_id=snapshot["scenario"]["npcs"][0]["npc_id"],
            quarry_movement_rate=7,
            pursuer_actor_ids=[actor_id],
            starting_lead=4,
            escape_threshold=8,
            max_rounds=3,
            expected_state_version=snapshot["state_version"],
        ),
    )
    player = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
    assert player.status_code == 200
    assert '<option value="跳跃">跳跃（20）</option>' in player.text
    action = client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/chase/action",
        data={
            "expected_state_version": str(started.state_version),
            "skill_name": "跳跃",
        },
    )
    assert action.status_code == 200
    saved = service.snapshot_session(session_id)
    assert saved["chase_context"]["action_history"][0]["skill_name"] == "跳跃"
    assert saved["chase_context"]["action_history"][0]["skill_value"] == 20
    assert "跳跃" not in saved["participants"][0]["character"]["skills"]
