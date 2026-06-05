from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from scripts.evaluate_ai_sandbox_local_model_profiles import (
    COMPARISON_JSON_NAME,
    COMPARISON_MD_NAME,
    INVENTORY_JSON_NAME,
    INVENTORY_MD_NAME,
    build_model_inventory,
    compare_local_model_profiles,
    parse_ollama_list,
    run as run_profile_comparison,
    should_run_five_round,
)
from scripts.run_ai_sandbox_model_contract_probe import (
    REPORT_JSON_NAME as PROBE_JSON_NAME,
    REPORT_MD_NAME as PROBE_MD_NAME,
    ModelContractProbeConfig,
    build_probe_request,
    model_profile_prompt,
    run_model_contract_probe,
)


class _FakeResponse:
    def __init__(
        self,
        json_body: dict[str, Any] | None,
        *,
        status_code: int = 200,
        error_code: str | None = None,
        elapsed_ms: int = 7,
    ) -> None:
        self.json_body = json_body
        self.status_code = status_code
        self.error_code = error_code
        self.elapsed_ms = elapsed_ms


class _FakeTransport:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        timeout_seconds: int,
    ) -> _FakeResponse:
        self.calls.append(
            {
                "url": url,
                "payload": payload,
                "timeout_seconds": timeout_seconds,
            }
        )
        return self.responses.pop(0)


def test_model_profile_inventory_handles_multiple_models() -> None:
    inventory = build_model_inventory(
        ("qwen2.5:1.5b", "qwen3:14b", "gemma3:27b")
    )

    names = [row["name"] for row in inventory["available_models"]]

    assert names == ["qwen2.5:1.5b", "qwen3:14b", "gemma3:27b"]


def test_ollama_list_parser_records_model_size_and_memory_pressure() -> None:
    inventory = parse_ollama_list(
        "NAME              ID              SIZE      MODIFIED\n"
        "qwen2.5:1.5b      abc             986 MB    today\n"
        "qwen3:14b         def             9.3 GB    today\n"
    )

    assert inventory[0].name == "qwen2.5:1.5b"
    assert inventory[0].expected_memory_pressure == "low"
    assert inventory[1].expected_memory_pressure == "medium"


def test_contract_probe_records_scenario_pass(tmp_path: Path) -> None:
    payload = _run_probe(tmp_path, _all_valid_responses())

    assert payload["scenario_contract_passed"] is True


def test_contract_probe_records_scenario_failure(tmp_path: Path) -> None:
    responses = [
        _FakeResponse({"response": json.dumps({"status": "ok", "safe_payload": {}})}),
        *_all_valid_responses()[1:],
    ]

    payload = _run_probe(tmp_path, responses)

    assert payload["scenario_contract_passed"] is False
    assert payload["failure_stage"] == "scenario"


def test_contract_probe_records_turn_pass(tmp_path: Path) -> None:
    payload = _run_probe(tmp_path, _all_valid_responses())

    assert payload["turn_contract_passed"] is True
    assert payload["kp_turn_contract_passed"] is True
    assert payload["pl_turn_contract_passed"] is True


def test_contract_probe_records_turn_failure(tmp_path: Path) -> None:
    responses = _all_valid_responses()
    responses[2] = _FakeResponse({"response": "{\"actor_id\":\"keeper\"}"})

    payload = _run_probe(tmp_path, responses)

    assert payload["turn_contract_passed"] is False
    assert payload["failure_stage"] == "kp_turn"


def test_qwen3_like_model_receives_no_thinking_json_only_profile_text() -> None:
    prompt = model_profile_prompt(
        model_name="qwen3:14b",
        model_profile="no-thinking-json",
    )
    request = build_probe_request(
        "scenario",
        model_name="qwen3:14b",
        provider_preset="ollama-generate",
        model_profile="no-thinking-json",
    )

    assert "Do not include thinking." in prompt
    assert "Return only the JSON object." in prompt
    assert "Do not include thinking." in request["prompt"]


def test_gemma_like_model_receives_compact_schema_profile_text() -> None:
    prompt = model_profile_prompt(
        model_name="gemma3:27b",
        model_profile="compact-schema",
    )
    request = build_probe_request(
        "party",
        model_name="gemma3:27b",
        provider_preset="ollama-generate",
        model_profile="compact-schema",
    )

    assert "Gemma compact-schema profile" in prompt
    assert "smallest valid object" in prompt
    assert "Gemma compact-schema profile" in request["prompt"]


def test_failed_probe_does_not_trigger_5round_eval() -> None:
    assert should_run_five_round(_probe_payload("qwen3:14b", passed=False)) is False


def test_passed_probe_can_trigger_5round_eval() -> None:
    assert should_run_five_round(_probe_payload("qwen2.5:1.5b", passed=True)) is True


def test_profile_comparison_keeps_qwen25_default_when_stronger_model_fails() -> None:
    comparison = compare_local_model_profiles(
        inventory=build_model_inventory(("qwen2.5:1.5b", "qwen3:14b")),
        probe_payloads=(
            _probe_payload("qwen2.5:1.5b", passed=True),
            _probe_payload("qwen3:14b", passed=False),
        ),
        coherence_payloads=(
            {
                "model_results": [
                    _coherence_payload("qwen2.5:1.5b", score=95, success_rate=1.0),
                    _coherence_payload("qwen3:14b", score=33, success_rate=0.0),
                ]
            },
        ),
    )

    assert comparison["recommended_default_model"] == "qwen2.5:1.5b"
    assert "qwen3:14b" in comparison["models_needing_profile_hardening"]


def test_profile_comparison_promotes_stronger_model_only_when_quality_improves() -> None:
    comparison = compare_local_model_profiles(
        inventory=build_model_inventory(("qwen2.5:1.5b", "gemma3:27b")),
        probe_payloads=(
            _probe_payload("qwen2.5:1.5b", passed=True),
            _probe_payload("gemma3:27b", passed=True),
        ),
        coherence_payloads=(
            {
                "model_results": [
                    _coherence_payload("qwen2.5:1.5b", score=90, success_rate=1.0),
                    _coherence_payload("gemma3:27b", score=98, success_rate=1.0),
                ]
            },
        ),
    )

    assert comparison["recommended_quality_model"] == "gemma3:27b"
    assert comparison["recommended_default_model"] == "gemma3:27b"


def test_report_records_runtime_seconds() -> None:
    result = _comparison_result_for_baseline()

    assert result["model_results"][0]["runtime_seconds"] == 120.0


def test_report_records_max_gpu_memory_if_available() -> None:
    result = _comparison_result_for_baseline(max_gpu_memory_mb=5089)

    assert result["model_results"][0]["max_gpu_memory_mb"] == 5089


def test_report_records_raw_provider_body_persisted_false() -> None:
    result = _comparison_result_for_baseline()

    assert result["raw_provider_body_persisted"] is False
    assert result["model_results"][0]["raw_provider_body_persisted"] is False


def test_cli_writes_inventory_and_comparison_artifacts(tmp_path: Path) -> None:
    probe_path = tmp_path / "probe.json"
    coherence_path = tmp_path / "coherence.json"
    probe_path.write_text(
        json.dumps(_probe_payload("qwen2.5:1.5b", passed=True), ensure_ascii=False),
        encoding="utf-8",
    )
    coherence_path.write_text(
        json.dumps(
            {"model_results": [_coherence_payload("qwen2.5:1.5b", score=95)]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    output_dir = tmp_path / "out"

    code = run_profile_comparison(
        [
            "--output-dir",
            str(output_dir),
            "--model",
            "qwen2.5:1.5b",
            "--model",
            "qwen3:14b",
            "--probe-json",
            str(probe_path),
            "--coherence-json",
            str(coherence_path),
            "--skip-ollama-list",
            "--sandbox-only-ack",
            "--artifact-only-ack",
            "--read-only-ack",
            "--no-provider-call",
            "--no-db-write",
            "--no-review-enqueue",
            "--no-canonical-mutation",
            "--no-table-loop",
            "--no-behavior-memory",
        ],
        stdout=io.StringIO(),
    )

    assert code == 0
    assert (output_dir / INVENTORY_JSON_NAME).exists()
    assert (output_dir / INVENTORY_MD_NAME).exists()
    assert (output_dir / COMPARISON_JSON_NAME).exists()
    assert (output_dir / COMPARISON_MD_NAME).exists()


def test_markdown_contains_required_profile_comparison_text(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    comparison = _comparison_result_for_baseline()
    from scripts.evaluate_ai_sandbox_local_model_profiles import write_comparison_reports

    write_comparison_reports(output_dir, comparison)
    markdown = (output_dir / COMPARISON_MD_NAME).read_text(encoding="utf-8")

    assert "Local model profile comparison" in markdown
    assert "本地模型画像对比" in markdown
    assert "recommended_default_model" in markdown
    assert "recommended_quality_model" in markdown
    assert "qwen2.5:1.5b" in markdown


def test_markdown_contains_qwen3_or_skipped_reason(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    comparison = compare_local_model_profiles(
        inventory=build_model_inventory(("qwen2.5:1.5b", "qwen3:14b")),
        probe_payloads=(_probe_payload("qwen3:14b", passed=False),),
        coherence_payloads=(),
    )
    from scripts.evaluate_ai_sandbox_local_model_profiles import write_comparison_reports

    write_comparison_reports(output_dir, comparison)
    markdown = (output_dir / COMPARISON_MD_NAME).read_text(encoding="utf-8")

    assert "qwen3:14b" in markdown


def test_artifacts_avoid_forbidden_markers(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    comparison = _comparison_result_for_baseline()
    from scripts.evaluate_ai_sandbox_local_model_profiles import write_comparison_reports

    write_comparison_reports(output_dir, comparison)
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (output_dir / COMPARISON_JSON_NAME, output_dir / COMPARISON_MD_NAME)
    )

    for marker in (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "authoritative_apply",
        "enqueue_review",
        "approve_action",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
    ):
        assert marker not in combined


def test_contract_probe_cli_writes_json_and_markdown(tmp_path: Path) -> None:
    payload = _run_probe(tmp_path, _all_valid_responses())

    assert payload["model_contract_probe_passed"] is True
    assert (tmp_path / PROBE_JSON_NAME).exists()
    assert (tmp_path / PROBE_MD_NAME).exists()


def test_source_does_not_import_production_db_service() -> None:
    source = "\n".join(
        (
            Path("scripts/run_ai_sandbox_model_contract_probe.py").read_text(
                encoding="utf-8"
            ),
            Path("scripts/evaluate_ai_sandbox_local_model_profiles.py").read_text(
                encoding="utf-8"
            ),
        )
    )
    import_lines = _import_lines(source)

    assert "database" not in import_lines
    assert "SessionLocal" not in import_lines


def test_source_does_not_import_review_approve_or_table_loop_service() -> None:
    source = "\n".join(
        (
            Path("scripts/run_ai_sandbox_model_contract_probe.py").read_text(
                encoding="utf-8"
            ),
            Path("scripts/evaluate_ai_sandbox_local_model_profiles.py").read_text(
                encoding="utf-8"
            ),
        )
    )
    import_lines = _import_lines(source)

    assert "review" not in import_lines
    assert "approve" not in import_lines
    assert "table_loop" not in import_lines


def _run_probe(tmp_path: Path, responses: list[_FakeResponse]) -> dict[str, Any]:
    return run_model_contract_probe(
        ModelContractProbeConfig(
            output_dir=tmp_path,
            model_name="qwen2.5:1.5b",
            localhost_only=True,
            raw_body_never_persisted_ack=True,
            no_db_write=True,
            no_review_enqueue=True,
            no_canonical_mutation=True,
            no_table_loop=True,
            no_behavior_memory=True,
        ),
        transport=_FakeTransport(responses),
    )


def _all_valid_responses() -> list[_FakeResponse]:
    return [
        _FakeResponse({"response": _scenario_json()}),
        _FakeResponse({"response": _party_json()}),
        _FakeResponse({"response": _keeper_turn_json()}),
        _FakeResponse({"response": _player_turn_json()}),
    ]


def _probe_payload(model_name: str, *, passed: bool) -> dict[str, Any]:
    return {
        "model_name": model_name,
        "provider_preset": "ollama-generate",
        "model_profile": "strict-json",
        "model_contract_probe_passed": passed,
        "scenario_contract_passed": passed,
        "party_contract_passed": passed,
        "kp_turn_contract_passed": passed,
        "pl_turn_contract_passed": passed,
        "turn_contract_passed": passed,
        "failure_stage": "" if passed else "scenario",
        "failure_error_code": "" if passed else "json_schema_missing_required_field",
        "raw_provider_body_persisted": False,
    }


def _coherence_payload(
    model_name: str,
    *,
    score: int,
    success_rate: float = 1.0,
    max_gpu_memory_mb: int = 0,
) -> dict[str, Any]:
    return {
        "model_name": model_name,
        "success_rate": success_rate,
        "coherence_label": (
            "5round-coherence-good-demo" if success_rate >= 1.0 else "5round-coherence-failed"
        ),
        "overall_investigation_quality_score": score,
        "npc_claim_followup_score_avg": 90 if success_rate else 0,
        "clue_graph_coherence_score_avg": 100 if success_rate else 0,
        "clue_dependency_score_avg": 99 if success_rate else 0,
        "repetition_count_total": 0,
        "runtime_seconds": 120.0,
        "max_gpu_memory_mb": max_gpu_memory_mb,
        "raw_provider_body_persisted": False,
    }


def _comparison_result_for_baseline(max_gpu_memory_mb: int = 0) -> dict[str, Any]:
    return compare_local_model_profiles(
        inventory=build_model_inventory(("qwen2.5:1.5b",)),
        probe_payloads=(_probe_payload("qwen2.5:1.5b", passed=True),),
        coherence_payloads=(
            {
                "model_results": [
                    _coherence_payload(
                        "qwen2.5:1.5b",
                        score=95,
                        max_gpu_memory_mb=max_gpu_memory_mb,
                    )
                ]
            },
        ),
    )


def _scenario_json() -> str:
    return json.dumps(
        {
            "status": "ok",
            "safe_payload": {
                "scenario_id": "scenario-probe",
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
                "party_id": "party-probe",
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


def _keeper_turn_json() -> str:
    return json.dumps(
        {
            "actor_id": "keeper",
            "actor_role": "keeper",
            "turn_kind": "keeper_response",
            "public_turn_summary": "KP 描述矛盾证词。",
            "keeper_response_type": "frame_scene",
            "keeper_response_type_zh": "铺设场景",
            "keeper_response_reason": "Keeps clue public-safe.",
            "keeper_response_reason_zh": "保持线索公开安全。",
            "scene_progression_tag": "round_stabilized",
            "scene_progression_tag_zh": "本轮稳定",
            "keeper_visible_text": "雾气让证词互相矛盾。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
    )


def _player_turn_json() -> str:
    return json.dumps(
        {
            "actor_id": "investigator-1",
            "actor_role": "player",
            "turn_kind": "player_action",
            "public_turn_summary": "调查员检查前台登记簿。",
            "action_intent": "inspect_scene",
            "action_intent_zh": "调查现场",
            "action_choice_reason": "Looks for public evidence.",
            "action_choice_reason_zh": "寻找公开证据。",
            "scene_progression_tag": "object_examined",
            "scene_progression_tag_zh": "检查物件",
            "player_visible_text": "我检查前台登记簿。",
            "not_authoritative": True,
        },
        ensure_ascii=False,
    )


def _import_lines(source: str) -> str:
    return "\n".join(
        line.strip()
        for line in source.splitlines()
        if line.strip().startswith(("import ", "from "))
    )
