from __future__ import annotations

import json

from coc_runner.application.ai_sandbox_provider_json_contract import (
    PARTY_JSON_REQUIRED_FIELDS,
    PARTY_PLAYER_REQUIRED_FIELDS,
    SCENARIO_JSON_REQUIRED_FIELDS,
    extract_provider_json_contract,
    provider_json_contract_for_request,
)


def test_scenario_contract_prompt_lists_required_fields() -> None:
    contract = provider_json_contract_for_request("scenario")
    text = json.dumps(contract, ensure_ascii=False)

    assert "Return JSON only." in text
    assert "No Markdown." in text
    assert "No code fence." in text
    assert "No explanation." in text
    assert "zh-CN content, English keys." in text
    for field in SCENARIO_JSON_REQUIRED_FIELDS:
        assert field in text


def test_party_contract_prompt_lists_player_required_fields() -> None:
    contract = provider_json_contract_for_request("party")
    text = json.dumps(contract, ensure_ascii=False)

    for field in PARTY_JSON_REQUIRED_FIELDS:
        assert field in text
    for field in PARTY_PLAYER_REQUIRED_FIELDS:
        assert field in text


def test_extracts_first_json_object_from_prose_and_normalizes_scenario() -> None:
    result = extract_provider_json_contract(
        text=f"preface {_scenario_json()} trailing words",
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["public_premise"] == "雾中旅馆有客人失踪。"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_strips_markdown_fence_in_memory() -> None:
    result = extract_provider_json_contract(
        text=f"```json\n{_party_json()}\n```",
        contract_stage="party",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["players"] == 2
    assert result.diagnostics.repair_attempted is False


def test_trailing_comma_repair_is_deterministic_and_sanitized() -> None:
    raw = _scenario_json().replace(
        '"safety_boundary": "artifact-only, not authoritative"',
        '"safety_boundary": "artifact-only, not authoritative",',
    )
    result = extract_provider_json_contract(text=raw, contract_stage="scenario")

    assert result.ok is True
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    payload = result.diagnostics.to_payload()
    assert payload["raw_provider_body_persisted"] is False
    assert "雾中旅馆有客人失踪" not in json.dumps(payload, ensure_ascii=False)


def test_missing_required_field_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    del payload["safe_payload"]["premise"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_missing_required_field"
    assert result.diagnostics.missing_fields == ("premise",)


def test_wrong_type_field_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    payload["safe_payload"]["locations"] = "not-a-list"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_wrong_type"
    assert result.diagnostics.wrong_type_fields == ("locations",)


def test_party_player_missing_field_fails_closed() -> None:
    payload = json.loads(_party_json())
    del payload["safe_payload"]["players"][0]["public_motivation"]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="party",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_missing_required_field"
    assert result.diagnostics.missing_fields == ("players[0].public_motivation",)


def test_party_keeper_plural_alias_repairs_in_memory() -> None:
    payload = json.loads(_party_json())
    payload["safe_payload"]["keepers"] = [payload["safe_payload"].pop("keeper")]
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="party",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["keeper"]["actor_id"] == "keeper"
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.repair_success is True
    assert result.diagnostics.raw_provider_body_persisted is False


def test_unsafe_marker_in_parsed_json_fails_closed() -> None:
    payload = json.loads(_scenario_json())
    payload["safe_payload"]["premise"] = "raw_context"
    result = extract_provider_json_contract(
        text=json.dumps(payload, ensure_ascii=False),
        contract_stage="scenario",
    )

    assert result.ok is False
    assert result.diagnostics.contract_error_code == "json_schema_unsafe_marker"
    assert result.diagnostics.raw_provider_body_persisted is False


def test_legacy_fake_server_adapter_shape_is_normalized_without_raw_body() -> None:
    result = extract_provider_json_contract(
        text=json.dumps(
            {
                "status": "ok",
                "safe_payload": {
                    "scenario_id": "legacy-scenario",
                    "title": "Legacy",
                    "public_premise": "兼容旧 fake-server 输出。",
                    "opening_scene": "公开安全开场。",
                    "location_name": "旧大厅",
                    "npc_name": "旧 NPC",
                    "public_clue": "旧线索",
                },
            },
            ensure_ascii=False,
        ),
        contract_stage="scenario",
    )

    assert result.ok is True
    assert result.payload is not None
    assert result.payload["safe_payload"]["premise"] == "兼容旧 fake-server 输出。"
    assert result.diagnostics.repair_attempted is True
    assert result.diagnostics.raw_provider_body_persisted is False


def _scenario_json() -> str:
    return json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "scenario_id": "scenario-contract-test",
                "title": "雾旅馆",
                "premise": "雾中旅馆有客人失踪。",
                "keeper_brief": "慢热封闭空间调查。",
                "public_hook": "登记簿湿透，钥匙还在柜台。",
                "locations": ["大厅", "楼梯", "屋顶"],
                "npcs": ["柜员", "电梯工", "失踪客人"],
                "clues": ["钥匙", "登记簿", "水痕"],
                "threat_or_pressure": "SAN 压力",
                "safety_boundary": "artifact-only, not authoritative",
            },
        },
        ensure_ascii=False,
    )


def _party_json() -> str:
    return json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "party_id": "party-contract-test",
                "keeper": {"actor_id": "keeper", "display_name": "AI KP"},
                "players": [
                    {
                        "actor_id": "investigator-1",
                        "display_name": "AI PL 1",
                        "public_role": "记者",
                        "investigation_style": "证词与摄影",
                        "public_motivation": "找到失踪客人",
                    },
                    {
                        "actor_id": "investigator-2",
                        "display_name": "AI PL 2",
                        "public_role": "医生",
                        "investigation_style": "心理学与急救",
                        "public_motivation": "解释症状",
                    },
                ],
            },
        },
        ensure_ascii=False,
    )
