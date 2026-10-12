from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.investigator_card_export import build_investigator_card_export
from coc_runner.config import Settings
from coc_runner.domain.models import (
    SessionInvestigatorFinancialState, SessionStartRequest, SkillDevelopmentMark, ViewerRole,
)
from coc_runner.domain.sanity_condition import SanityCondition
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_firearm_combat import _weapon, WEAPON_ID


def _seed(client: TestClient) -> str:
    participants = [make_participant(f"investigator-{i}", f"测试角色{i}") for i in range(1, 5)]
    participants[0]["character"].update({
        "notes": "CHARACTER-NOTE-SECRET", "weapons": [_weapon()],
        "melee_weapons": [{
            "name": "旧短刀", "skill_name": "格斗（斗殴）", "card_skill_value": 35,
            "damage_expression": "1d4", "damage_bonus_mode": "full", "impaling": True,
        }],
    })
    service = client.app.state.session_service
    started = service.start_session(SessionStartRequest.model_validate({
        "keeper_name": "测试主持", "scenario": make_scenario(), "participants": participants,
    }))
    state = service.repository.get(started.session_id)
    original = state.state_version
    own = state.character_states["investigator-1"]
    own.current_hit_points = 0
    own.current_sanity = 0
    own.current_magic_points = 0
    own.current_luck = 0
    own.is_unconscious = True
    own.skill_baseline.update({"侦查": 73, "克苏鲁神话": 12, "未学技能": 0, "射击（手枪）": 51,
                               "格斗（斗殴）": 42})
    own.skill_development_marks = [SkillDevelopmentMark(
        skill_name="侦查", marked_skill_value=73, source_check_id="test-check",
        rules_reference="synthetic", character_sheet_reference="synthetic",
    )]
    own.inventory = ["手电筒", "背包 <script>alert(1)</script>"]
    own.private_notes = ["STATE-NOTE-SECRET"]
    own.secret_state_refs = ["SECRET-REF"]
    own.weapon_states[WEAPON_ID].loaded_ammo = 2
    own.weapon_states[WEAPON_ID].reserve_ammo = 7
    own.weapon_states[WEAPON_ID].malfunctioned = True
    state.character_states["investigator-2"].inventory = ["OTHER-ACTOR-INVENTORY"]
    state.state_version += 1
    service.repository.save(state, expected_version=original, reason="synthetic_current_card")
    return state.session_id


def _card_path(sid: str, actor: str = "investigator-1") -> str:
    return f"/app/sessions/{sid}/investigator/{actor}/character-card"


def test_current_card_uses_saved_state_and_existing_rule_thresholds(client: TestClient) -> None:
    sid = _seed(client)
    card = client.get(_card_path(sid) + ".json").json()
    assert card["schema_version"] == "investigator-card.v1"
    assert card["restorable_save"] is False
    assert card["language_preference"] == "zh-CN"
    assert (card["hit_points"], card["sanity"], card["magic_points"], card["luck"]) == (0, 0, 0, 0)
    assert (card["max_hit_points"], card["max_magic_points"], card["max_sanity"]) == (11, 12, 87)
    assert "昏迷" in card["conditions"]
    skills = {row["name"]: row for row in card["skills"]}
    assert skills["侦查"] == {"name": "侦查", "regular": 73, "hard": 36, "extreme": 14,
                             "development_marked": True}
    assert skills["未学技能"]["regular"] == skills["未学技能"]["extreme"] == 0
    assert skills["闪避"]["regular"] == 32
    assert skills["母语"]["regular"] == 75
    assert card["inventory"] == ["手电筒", "背包 <script>alert(1)</script>"]
    gun, knife = card["weapons"]
    assert (gun["skill_value"], gun["loaded_ammo"], gun["reserve_ammo"], gun["malfunctioned"]) == (51, 2, 7, True)
    assert (knife["skill_value"], knife["damage"], knife["impaling"]) == (42, "1d4+DB", True)
    assert card["damage_bonus"] == "0"
    assert card["build"] == 0


@pytest.mark.parametrize("suffix", ["", ".json", "?download=true"])
def test_export_is_read_only_deterministic_and_secret_minimal(client: TestClient, suffix: str) -> None:
    sid = _seed(client)
    service = client.app.state.session_service
    before = service.repository.get(sid).model_dump(mode="json")
    db = Path(client.app.state.settings.db_url.removeprefix("sqlite:///"))
    db_hash = hashlib.sha256(db.read_bytes()).hexdigest()
    first = client.get(_card_path(sid) + suffix)
    second = client.get(_card_path(sid) + suffix)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
    for forbidden in ("CHARACTER-NOTE-SECRET", "STATE-NOTE-SECRET", "SECRET-REF", "OTHER-ACTOR-INVENTORY",
                      "私人笔记", "私有线索", "隐藏标记", "private_notes", "secret_state_refs", "raw_provider"):
        assert forbidden not in first.text
    assert service.repository.get(sid).model_dump(mode="json") == before
    assert hashlib.sha256(db.read_bytes()).hexdigest() == db_hash
    assert first.headers["cache-control"] == "no-store"
    assert first.headers["vary"] == "Cookie"
    assert first.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in first.headers["content-security-policy"]


def test_html_offline_print_and_links_are_safe(client: TestClient) -> None:
    sid = _seed(client)
    page = client.get(_card_path(sid))
    assert "技能与成长" in page.text and "Ctrl+P" in page.text
    assert "下载离线人物卡" in page.text and "下载 JSON 数据" in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    for forbidden in ("<script", "<img", "src=", "https://", "http://", "<form", "onclick"):
        assert forbidden not in page.text
    assert "@media print" in page.text and "@page" in page.text
    offline = client.get(_card_path(sid) + "?download=true")
    assert offline.headers["content-disposition"].endswith('.html"')
    assert "<nav" not in offline.text and "href=" not in offline.text
    downloaded = client.get(_card_path(sid) + ".json")
    assert downloaded.headers["content-disposition"].endswith('.json"')
    assert "测试角色1" in downloaded.text
    workspace = client.get(_card_path(sid).removesuffix("/character-card"))
    assert "下载 / 打印人物卡" in workspace.text
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert "下载 / 打印此调查员人物卡" in keeper.text


def test_projection_rejects_keeper_or_wrong_actor_state(client: TestClient) -> None:
    sid = _seed(client)
    service = client.app.state.session_service
    keeper = service.get_session_view(sid, viewer_id=None, viewer_role=ViewerRole.KEEPER)
    with pytest.raises(ValueError):
        build_investigator_card_export(keeper)
    view = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    with pytest.raises(ValueError):
        build_investigator_card_export(view.model_copy(update={"viewer_id": "investigator-2"}))
    with pytest.raises(ValueError):
        build_investigator_card_export(view.model_copy(update={"own_character_state": None}))


def test_saved_card_survives_restart_without_import_baseline_reversion(client: TestClient) -> None:
    sid = _seed(client)
    before = client.get(_card_path(sid) + ".json").json()
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.get(_card_path(sid) + ".json").json() == before


@pytest.mark.parametrize("suffix", ["", ".json", "?download=true"])
def test_protected_card_requires_owner_or_keeper_and_rechecks_revocation(tmp_path: Path, suffix: str) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'roles.sqlite').as_posix()}", local_llm_enabled=False))
    origin = "http://127.0.0.1:8765"
    options = {"base_url": origin, "client": ("127.0.0.1", 42001)}
    with TestClient(app, **options) as keeper, TestClient(app, **options) as player, TestClient(app, **options) as other:
        keeper.get("/app/setup")
        created = keeper.post("/app/setup", headers={"origin": origin}, follow_redirects=False, data={
            "start_request_id": "a" * 32, "keeper_name": "主持人", "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "林舟", "investigator_2_name": "周岚",
        })
        assert created.status_code == 303, created.text
        sid = created.headers["location"].removeprefix("/app/sessions/")
        access = keeper.get(f"/app/sessions/{sid}/access")
        code = re.search(r'data-actor-id="investigator-1">([0-9a-f]{64})', access.text).group(1)
        assert other.get(_card_path(sid) + suffix).status_code == 403
        player.get(f"/app/sessions/{sid}/join")
        assert player.post(f"/app/sessions/{sid}/join", headers={"origin": origin}, data={"code": code},
                           follow_redirects=False).status_code == 303
        assert player.get(_card_path(sid) + suffix).status_code == 200
        assert player.get(_card_path(sid, "investigator-2") + suffix).status_code == 403
        assert keeper.get(_card_path(sid, "investigator-2") + suffix).status_code == 200
        service = app.state.session_role_access
        service.rotate_code(sid, "investigator-1", code)
        assert player.get(_card_path(sid) + suffix).status_code == 403


def test_missing_card_errors_do_not_echo_raw_data(client: TestClient) -> None:
    assert client.get(_card_path("session-missing") + ".json").status_code == 404
    sid = _seed(client)
    response = client.get(_card_path(sid, "<script>secret</script>") + ".json")
    assert response.status_code in (400, 404)
    assert "<script>" not in response.text


def test_card_uses_current_cash_and_only_sanity_lifecycle_label(client: TestClient) -> None:
    sid = _seed(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    original = state.state_version
    own = state.character_states["investigator-1"]
    own.financial_state = SessionInvestigatorFinancialState(
        era="modern", credit_rating=40, living_standard="average", living_standard_label="标准",
        current_cash_cents=123, other_assets_cents=100000, spending_level_cents=4000,
    )
    own.sanity_condition = SanityCondition(
        condition_id="test-condition", actor_id="investigator-1", kind="temporary", phase="underlying",
        origin_session_id=sid, latest_trigger_session_id=sid, source_prompt_id="test-prompt",
        source_action_id="test-action", latest_trigger_action_id="test-action", confirmed_by="keeper-1",
        confirmed_at=state.updated_at, updated_at=state.updated_at, temporary_hours=4,
        manifestation="PRIVATE-MANIFESTATION", reason="PRIVATE-RULING-REASON",
    )
    state.state_version += 1
    service.repository.save(state, expected_version=original, reason="synthetic_cash_and_condition")
    card = client.get(_card_path(sid) + ".json").json()
    assert card["finances"]["cash"] == "$1.23"
    assert card["sanity_condition"] == "临时疯狂 · 潜在疯狂（未康复）"
    page = client.get(_card_path(sid)).text
    assert "临时疯狂 · 潜在疯狂（未康复）" in page
    assert "PRIVATE-MANIFESTATION" not in page and "PRIVATE-RULING-REASON" not in page


def test_card_escapes_identity_skills_and_weapon_text_and_keeps_missing_ammo_unknown(client: TestClient) -> None:
    sid = _seed(client)
    service = client.app.state.session_service
    view = service.get_session_view(sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    own = view.own_character_state
    own.weapon_states.clear()
    person = view.participants[0]
    person.character.name = '</title><script>identity()</script>'
    person.character.occupation = '<img src="https://outside.invalid">'
    person.character.weapons[0].name = '<svg onload="weapon()">'
    own.skill_baseline['<script>skill()</script>'] = 100
    from coc_runner.api.web_investigator_card import render_investigator_card
    card = build_investigator_card_export(view)
    assert card.weapons[0].loaded_ammo is None
    assert card.weapons[0].reserve_ammo is None
    page = render_investigator_card(card, offline=True)
    assert '<script>' not in page and '<img ' not in page and '<svg ' not in page
    assert '&lt;/title&gt;&lt;script&gt;identity()&lt;/script&gt;' in page
    assert '已装 未记录' in page and '故障状态未记录' in page
