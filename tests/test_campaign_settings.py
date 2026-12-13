from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.config import Settings
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.domain.campaign_settings import CampaignEra, CampaignSettings
from coc_runner.domain.investigator_finances import calculate_investigator_financial_profile
from coc_runner.domain.models import SessionStartRequest, SessionState, ViewerRole
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_follow_up_session import KEEPER_ID, _resolve_source
from tests.test_keeper_campaign_roster import request_for
from tests.test_manual_investigator_creation import _draft


def _settings(era: str = "1980s", reference: str = "modern") -> dict:
    return {"era": era, "financial_reference": reference, "keeper_review_confirmed": True}


def _form() -> dict[str, str]:
    return {"keeper_name": "时代主持人", "investigator_1_name": "林舟",
            "scenario_template": "fog_harbor_bells", "campaign_settings_version": "1",
            "campaign_era": "1980s", "financial_reference": "modern",
            "campaign_era_review_confirmed": "true"}


def test_settings_are_explicit_public_safe_and_not_an_invented_1980s_table() -> None:
    settings = CampaignSettings(financial_reference="modern", keeper_review_confirmed=True)
    assert settings.era == CampaignEra.NINETEEN_EIGHTIES
    for invalid in ({"financial_reference": "1980s", "keeper_review_confirmed": True},
                    {"financial_reference": "modern", "keeper_review_confirmed": False},
                    {"financial_reference": "modern"},
                    {**_settings(), "era": "victorian"},
                    {**_settings(), "private_notes": "secret"}):
        with pytest.raises(ValidationError):
            CampaignSettings.model_validate(invalid)


@pytest.mark.parametrize("era,reference", [("1980s", "modern"), ("1980s", "1920s"),
                                         ("1920s", "1920s"), ("modern", "modern")])
def test_setup_applies_chosen_reference_to_all_four_characters(
    client: TestClient, era: str, reference: str,
) -> None:
    form = {**_form(), "campaign_era": era, "financial_reference": reference}
    form.update({f"investigator_{i}_name": f"测试调查员{i}" for i in range(1, 5)})
    response = client.post("/app/setup", data=form, follow_redirects=False)
    assert response.status_code == 303, response.text
    sid = response.headers["location"].split("/app/sessions/")[1]
    service = client.app.state.session_service
    state = service.repository.get(sid)
    assert state.campaign_settings.model_dump(mode="json") == _settings(era, reference)
    for person in state.participants:
        finance = state.character_states[person.actor_id].financial_state
        expected = calculate_investigator_financial_profile(
            credit_rating=person.character.skills["信用评级"], era=state.campaign_settings.financial_reference,
        )
        assert (finance.current_cash_cents, finance.other_assets_cents, finance.spending_level_cents) == (
            expected.cash_cents, expected.other_assets_cents, expected.spending_level_cents,
        )
        assert finance.era.value == reference
        projected = service.get_session_view(sid, viewer_id=person.actor_id, viewer_role=ViewerRole.INVESTIGATOR)
        assert projected.campaign_settings == state.campaign_settings
    for role, actor in ((AiTableRole.KEEPER, None), (AiTableRole.PLAYER, "investigator-1")):
        context = AiTurnContextBuilder(service).build_context(sid, role=role, actor_id=actor)
        assert context.context_payload["campaign_settings"] == _settings(era, reference)
        assert context.role_scoped_projection_payload["campaign_settings"] == _settings(era, reference)
    for path in (f"/app/sessions/{sid}", f"/app/sessions/{sid}/keeper",
                 f"/app/sessions/{sid}/investigator/investigator-1",
                 f"/app/sessions/{sid}/investigator/investigator-1/character-card"):
        page = client.get(path)
        assert page.status_code == 200
        assert "团背景与财务约定" in page.text
    card = client.get(f"/app/sessions/{sid}/investigator/investigator-1/character-card.json").json()
    assert card["campaign_settings"] == _settings(era, reference)


@pytest.mark.parametrize("field,value", [("campaign_settings_version", ""), ("campaign_era", ""),
                                        ("campaign_era", "<script>bad</script>"),
                                        ("financial_reference", ""), ("financial_reference", "1980s"),
                                        ("campaign_era_review_confirmed", ""),
                                        ("campaign_era_review_confirmed", "false")])
def test_incomplete_or_invalid_setting_fails_without_creating_session(
    client: TestClient, field: str, value: str,
) -> None:
    response = client.post("/app/setup", data={**_form(), field: value})
    assert response.status_code == 400
    assert client.app.state.session_service.list_sessions() == []
    assert "<script>bad</script>" not in response.text


def test_setup_defaults_require_deliberate_financial_choice_and_review(client: TestClient) -> None:
    page = client.get("/app/setup").text
    assert 'value="1980s" selected' in page
    assert 'name="financial_reference" required><option value="">' in page
    assert 'name="campaign_era_review_confirmed" value="true"  required' in page
    assert '<label class="checkbox-line"><input type="checkbox" name="campaign_era_review_confirmed"' in page
    assert "不是 1980 年代官方物价" in page
    assert "系统不会自动替换装备或改技能" in page
    partial = client.post("/app/setup", data={"keeper_name": "KP", "investigator_1_name": "甲",
                                            "financial_reference": "modern"})
    assert partial.status_code == 400
    assert client.app.state.session_service.list_sessions() == []


def test_legacy_payload_is_not_guessed_or_recalculated_on_read(client: TestClient) -> None:
    person = make_participant("investigator-1", "旧角色")
    person["character"]["skills"]["信用评级"] = 20
    start = client.post("/sessions/start", json={"keeper_name": "KP", "scenario": make_scenario(),
                                               "participants": [person]})
    sid = start.json()["session_id"]
    service = client.app.state.session_service
    old = service.repository.get(sid)
    assert old.campaign_settings is None
    assert "campaign_settings" not in old.model_dump(mode="json")
    assert SessionState.model_validate_json(old.model_dump_json()).campaign_settings is None
    db = Path(client.app.state.settings.db_url.removeprefix("sqlite:///"))
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    for _ in range(2):
        page = client.get(f"/app/sessions/{sid}/investigator/investigator-1/character-card")
        assert "旧存档未记录团背景时代" in page.text
        assert service.repository.get(sid).character_states["investigator-1"].financial_state.current_cash_cents == 4000
    assert hashlib.sha256(db.read_bytes()).hexdigest() == digest


def test_idempotency_key_cannot_reuse_different_campaign_settings(client: TestClient) -> None:
    data = {**_form(), "start_request_id": "e1" * 16}
    first = client.post("/app/setup", data=data, follow_redirects=False)
    assert first.status_code == 303
    replay = client.post("/app/setup", data=data, follow_redirects=False)
    assert replay.status_code == 303
    assert replay.headers["location"] == first.headers["location"]
    for change in ({"campaign_era": "1920s"}, {"financial_reference": "1920s"}):
        conflict = client.post("/app/setup", data={**data, **change})
        assert conflict.status_code == 409
    assert len(client.app.state.session_service.list_sessions()) == 1


def test_imported_card_uses_campaign_finances_without_rewriting_source(client: TestClient) -> None:
    knowledge = client.app.state.knowledge_service
    source = knowledge.create_manual_investigator(_draft()).source
    before_source = knowledge.get_source(source.source_id).model_dump(mode="json")
    response = client.post("/app/setup", data={**_form(), "investigator_1_source_id": source.source_id},
                           follow_redirects=False)
    assert response.status_code == 303, response.text
    sid = response.headers["location"].split("/app/sessions/")[1]
    service = client.app.state.session_service
    state = service.repository.get(sid)
    assert state.character_states["investigator-1"].financial_state.current_cash_cents == 80000
    assert state.character_states["investigator-1"].inventory == ["笔记本", "手电筒", "便携相机"]
    assert knowledge.get_source(source.source_id).model_dump(mode="json") == before_source
    purchase = client.post(f"/sessions/{sid}/keeper/purchases", json={
        "operator_id": state.keeper_id, "actor_id": "investigator-1", "item_name": "胶卷",
        "price_cents": 1500, "consistent_with_living_standard": False, "add_to_inventory": True,
        "expected_state_version": state.state_version,
    })
    assert purchase.status_code == 201, purchase.text
    for policy, expected_cash in (("refresh_with_merge", 78500), ("force_replace", 80000)):
        result = client.post(f"/sessions/{sid}/apply-character-import", json={
            "operator_id": state.keeper_id, "actor_id": "investigator-1", "source_id": source.source_id,
            "sync_policy": policy, "force_apply_manual_review": True,
        })
        assert result.status_code == 200, result.text
        finance = service.repository.get(sid).character_states["investigator-1"].financial_state
        assert finance.era.value == "modern" and finance.current_cash_cents == expected_cash
    exported = client.get(f"/app/sessions/{sid}/investigator/investigator-1/character-card").text
    assert "KEEPER-ONLY-EDITOR-TRUTH" not in exported and "PLAYER-PRIVATE-INK-MARK" not in exported


@pytest.mark.parametrize("ruling", [{}, {"confirmed_investigation_rule": "wide_criticals"}])
def test_follow_up_inherits_context_preserves_spending_and_initializes_only_newcomers(
    client: TestClient, ruling: dict[str, str],
) -> None:
    from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
    from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario

    person = make_participant("investigator-1", "老调查员")
    person["character"]["skills"]["信用评级"] = 20
    service = client.app.state.session_service
    sid = service.start_session(SessionStartRequest.model_validate({
        "keeper_id": KEEPER_ID, "keeper_name": "连续团主持", "campaign_settings": _settings() | ruling,
        "scenario": build_fog_harbor_bells_scenario(), "participants": [person],
    })).session_id
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE, expected_state_version=1,
    ))
    version = service.repository.get(sid).state_version
    bought = client.post(f"/sessions/{sid}/keeper/purchases", json={
        "operator_id": KEEPER_ID, "actor_id": "investigator-1", "item_name": "备用胶卷", "price_cents": 1200,
        "consistent_with_living_standard": False, "add_to_inventory": True, "expected_state_version": version,
    })
    assert bought.status_code == 201, bought.text
    source = _resolve_source(client, sid)
    old_finance = source["character_states"]["investigator-1"]["financial_state"]
    newcomer = make_participant("investigator-new", "新调查员")
    newcomer["character"]["skills"]["信用评级"] = 30
    response = client.post(f"/sessions/{sid}/keeper/follow-up", json=request_for(source, new=[newcomer]))
    assert response.status_code == 201, response.text
    child_id = response.json()["session_id"]
    child = service.repository.get(child_id)
    assert child.campaign_settings.model_dump(mode="json") == _settings() | ruling
    assert child.character_states["investigator-1"].financial_state.model_dump(mode="json") == old_finance
    assert child.character_states["investigator-new"].financial_state.current_cash_cents == 120000
    assert service.snapshot_session(sid) == source
    db_url = client.app.state.settings.db_url
    with TestClient(create_app(Settings(db_url=db_url))) as restarted:
        restored = restarted.app.state.session_service.repository.get(child_id)
        assert restored.campaign_settings == child.campaign_settings
        assert restored.character_states == child.character_states
