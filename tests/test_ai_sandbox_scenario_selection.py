from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application import ai_sandbox_scenario_selection
from coc_runner.application.ai_sandbox_runner_contract import AiSandboxActorRole
from coc_runner.application.ai_sandbox_scenario_selection import (
    AiInvestigatorPlan,
    AiSandboxModelProfile,
    AiSandboxPartyPlan,
    AiSandboxScenarioPlan,
    AiSandboxScenarioSelectionPolicy,
    AiSandboxScenarioVisibility,
)


def _policy() -> AiSandboxScenarioSelectionPolicy:
    return AiSandboxScenarioSelectionPolicy()


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def _scenario(**overrides: object) -> AiSandboxScenarioPlan:
    payload = {
        "scenario_id": "scenario-whispering-guesthouse",
        "title": "雾港旅店的低语",
        "language": "zh-CN",
        "opening_scene_id": "scene.account-room",
        "recommended_player_count": 2,
        "tone": "潮湿、压抑、调查向",
        "era": "1920s",
        "location": "雾港",
        "available_investigator_hooks": ("欠条纠纷", "旧账册线索"),
        "public_premise": "旅店账房里有旧账册和失踪客人的欠条。",
        "kp_only_premise": "秦老板知道账册背后的邪教交易。",
        "initial_visible_facts": ("账房煤气灯忽明忽暗。", "柜台后有旧账册。"),
        "initial_hidden_facts": ("暗格里有未公开的邪教名单。",),
        "safety_content_notes": ("可保持低烈度恐怖氛围。",),
        "source_path": "scenarios/whispering-guesthouse.json",
        "scenario_pack_metadata": {"pack": "demo"},
    }
    payload.update(overrides)
    return AiSandboxScenarioPlan.build(**payload)


def _investigator(actor_id: str = "investigator-1", **overrides: object) -> AiInvestigatorPlan:
    payload = {
        "actor_id": actor_id,
        "display_name": "林舟",
        "occupation": "记者",
        "archetype": "social-investigator",
        "public_background": "来雾港调查旅店账册纠纷。",
        "private_background": "曾收到匿名信，只对本人和 Keeper 可见。",
        "motivation": "查明失踪客人与账册之间的关系。",
        "risk_tolerance": "medium",
        "investigation_style": "先观察再询问",
        "speaking_style": "克制、礼貌",
        "skill_focus": ("侦查", "话术"),
        "relationship_hooks": ("认识一名报社编辑。",),
        "model_profile": "local-fast",
        "visibility_scope": AiSandboxScenarioVisibility.PUBLIC,
        "locked": False,
        "metadata": {"seed": "demo"},
    }
    payload.update(overrides)
    return AiInvestigatorPlan.build(**payload)


def _model_profile(**overrides: object) -> AiSandboxModelProfile:
    payload = {
        "profile_id": "local-qwen36",
        "display_name": "Qwen3.6 local",
        "provider_family": "local",
        "model_name": "local-qwen36-35b-q4",
        "speed_tier": "slow",
        "quality_tier": "quality",
        "timeout_seconds": 15,
        "localhost_only": True,
        "metadata": {"endpoint_label": "localhost-shim"},
    }
    payload.update(overrides)
    return AiSandboxModelProfile.build(**payload)


def _party(**overrides: object) -> AiSandboxPartyPlan:
    payload = {
        "party_id": "party-demo",
        "scenario_id": "scenario-whispering-guesthouse",
        "count": 2,
        "random_seed": "seed-14e",
        "investigators": (
            _investigator("investigator-1", display_name="林舟"),
            _investigator("investigator-2", display_name="周岚", archetype="academic"),
        ),
        "coverage_hints": ("social", "investigation", "academic"),
        "duplicate_archetype_policy": "avoid_exact_duplicate",
        "party_public_hook": "两名调查员都被旅店旧账册牵连。",
        "model_profile": _model_profile(),
        "metadata": {"created_by": "test"},
    }
    payload.update(overrides)
    return AiSandboxPartyPlan.build(**payload)


def test_valid_scenario_plan_validates() -> None:
    result = _policy().validate_scenario(_scenario())

    assert result.is_valid is True


def test_missing_scenario_id_rejected() -> None:
    result = _policy().validate_scenario(_scenario(scenario_id=""))

    assert "missing_scenario_id" in _codes(result)


def test_recommended_player_count_outside_one_to_four_rejected() -> None:
    result = _policy().validate_scenario(_scenario(recommended_player_count=5))

    assert "invalid_recommended_player_count" in _codes(result)


def test_player_preview_includes_public_premise() -> None:
    preview = _scenario().to_player_preview()

    assert "旅店账房" in preview["public_premise"]


def test_player_preview_excludes_kp_only_premise() -> None:
    serialized = json.dumps(_scenario().to_player_preview(), ensure_ascii=False)

    assert "kp_only_premise" not in serialized
    assert "邪教交易" not in serialized


def test_player_preview_excludes_initial_hidden_facts() -> None:
    serialized = json.dumps(_scenario().to_player_preview(), ensure_ascii=False)

    assert "initial_hidden_facts" not in serialized
    assert "邪教名单" not in serialized


def test_scenario_secret_or_raw_markers_rejected() -> None:
    result = _policy().validate_scenario(_scenario(public_premise="raw_context"))

    assert "secret_marker_rejected" in _codes(result)


def test_valid_investigator_plan_validates() -> None:
    result = _policy().validate_investigator(_investigator())

    assert result.is_valid is True


def test_missing_actor_id_rejected() -> None:
    result = _policy().validate_investigator(_investigator(actor_id=""))

    assert "missing_actor_id" in _codes(result)


def test_missing_display_name_rejected() -> None:
    result = _policy().validate_investigator(_investigator(display_name=""))

    assert "missing_display_name" in _codes(result)


def test_public_preview_includes_public_background() -> None:
    preview = _investigator().to_public_preview()

    assert preview["public_background"] == "来雾港调查旅店账册纠纷。"


def test_public_preview_excludes_private_background() -> None:
    serialized = json.dumps(_investigator().to_public_preview(), ensure_ascii=False)

    assert "private_background" not in serialized
    assert "匿名信" not in serialized


def test_hidden_clue_marker_in_public_background_or_motivation_rejected() -> None:
    result = _policy().validate_investigator(
        _investigator(public_background="This includes a hidden clue.")
    )

    assert "hidden_fact_in_player_preview" in _codes(result)


def test_private_background_rejects_raw_context_model_or_provider_markers() -> None:
    result = _policy().validate_investigator(
        _investigator(private_background="raw_provider_envelope")
    )

    assert "secret_marker_rejected" in _codes(result)


def test_invalid_visibility_scope_rejected() -> None:
    result = _policy().validate_investigator(
        _investigator(visibility_scope="everyone_and_the_mythos")
    )

    assert "invalid_visibility_scope" in _codes(result)


def test_valid_party_of_one_validates() -> None:
    party = _party(count=1, investigators=(_investigator("investigator-1"),))

    result = _policy().validate_party(party)

    assert result.is_valid is True


def test_valid_party_of_four_validates() -> None:
    party = _party(
        count=4,
        investigators=(
            _investigator("investigator-1"),
            _investigator("investigator-2"),
            _investigator("investigator-3"),
            _investigator("investigator-4"),
        ),
    )

    result = _policy().validate_party(party)

    assert result.is_valid is True


def test_party_count_zero_rejected() -> None:
    result = _policy().validate_party(_party(count=0, investigators=()))

    assert "invalid_party_count" in _codes(result)


def test_party_count_five_rejected() -> None:
    party = _party(
        count=5,
        investigators=(
            _investigator("investigator-1"),
            _investigator("investigator-2"),
            _investigator("investigator-3"),
            _investigator("investigator-4"),
            _investigator("investigator-5"),
        ),
    )

    result = _policy().validate_party(party)

    assert "invalid_party_count" in _codes(result)


def test_duplicate_actor_id_rejected() -> None:
    result = _policy().validate_party(
        _party(
            count=2,
            investigators=(
                _investigator("investigator-1"),
                _investigator("investigator-1"),
            ),
        )
    )

    assert "duplicate_actor_id" in _codes(result)


def test_party_count_mismatch_rejected() -> None:
    result = _policy().validate_party(
        _party(count=3, investigators=(_investigator("investigator-1"),))
    )

    assert "party_count_mismatch" in _codes(result)


def test_stable_fingerprint_is_deterministic() -> None:
    first = _party().stable_fingerprint()
    second = _party().stable_fingerprint()

    assert first == second


def test_fingerprint_changes_with_random_seed() -> None:
    assert _party(random_seed="seed-a").stable_fingerprint() != _party(
        random_seed="seed-b"
    ).stable_fingerprint()


def test_public_party_preview_excludes_all_private_background() -> None:
    serialized = json.dumps(_party().to_public_preview(), ensure_ascii=False)

    assert "private_background" not in serialized
    assert "匿名信" not in serialized


def test_runner_actor_plans_generated_with_stable_order_and_no_private_text() -> None:
    actors = _party().to_runner_actor_plans()
    serialized = json.dumps([actor.to_payload() for actor in actors], ensure_ascii=False)

    assert [actor.actor_id for actor in actors] == ["investigator-1", "investigator-2"]
    assert all(actor.role == AiSandboxActorRole.PLAYER for actor in actors)
    assert "匿名信" not in serialized
    assert "private_background" not in serialized


def test_valid_localhost_model_profile_validates() -> None:
    result = _policy().validate_model_profile(_model_profile())

    assert result.is_valid is True


def test_api_key_or_bearer_token_rejected() -> None:
    result = _policy().validate_model_profile(
        _model_profile(metadata={"api_key": "sk-secret"})
    )

    assert "api_key_rejected" in _codes(result)


def test_public_or_cloud_url_rejected() -> None:
    result = _policy().validate_model_profile(
        _model_profile(metadata={"endpoint": "https://api.example.com/v1"})
    )

    assert "public_endpoint_rejected" in _codes(result)


def test_localhost_only_false_rejected_for_local_profile() -> None:
    result = _policy().validate_model_profile(_model_profile(localhost_only=False))

    assert "model_profile_not_localhost" in _codes(result)


def test_log_metadata_excludes_raw_secrets() -> None:
    profile = _model_profile(metadata={"safe_label": "localhost"})
    metadata = profile.to_log_metadata()
    serialized = json.dumps(metadata, ensure_ascii=False)

    assert "fingerprint" in metadata
    assert "safe_label" in serialized
    assert "api_key" not in serialized
    assert "bearer" not in serialized.lower()


def test_contract_module_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_scenario_selection.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_contract_module_has_no_provider_shim_or_runtime_model_dependency() -> None:
    source = Path(ai_sandbox_scenario_selection.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_contract_module_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_scenario_selection.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
