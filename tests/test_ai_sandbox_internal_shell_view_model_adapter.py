from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.application.ai_sandbox_internal_shell_view_model_adapter import (
    AiSandboxInternalShellActionProps,
    AiSandboxInternalShellActionState,
    AiSandboxInternalShellAdapterValidationResult,
    AiSandboxInternalShellAdapterViolationCode,
    AiSandboxInternalShellLandingProps,
    AiSandboxInternalShellViewModelAdapter,
)


ADAPTER = AiSandboxInternalShellViewModelAdapter()


def test_adapts_sample_browser_view_model() -> None:
    props = _props()

    assert props.props_id
    assert props.artifact_rows


def test_landing_props_validate() -> None:
    assert ADAPTER.validate_props(_props()).is_valid


def test_header_contains_ai_sandbox() -> None:
    assert _props().header_title == "AI Sandbox"


@pytest.mark.parametrize(
    "badge",
    ("Sandbox only", "Artifacts only", "Not authoritative", "No canonical mutation"),
)
def test_header_badges_include_required_boundary_copy(badge: str) -> None:
    assert badge in _props().header_badges


@pytest.mark.parametrize(
    "label",
    (
        "No DB write",
        "No provider required",
        "No review enqueue",
        "No behavior memory update",
    ),
)
def test_safety_cards_include_required_labels(label: str) -> None:
    assert label in _safety_labels(_props())


@pytest.mark.parametrize(
    "label",
    (
        "Fake full-auto sandbox",
        "Provider-backed one-round mocked",
        "Provider real-mode fake-server evidence",
        "Review handoff preview",
    ),
)
def test_mode_cards_include_required_modes(label: str) -> None:
    assert label in {card.label for card in _props().mode_cards}


@pytest.mark.parametrize(
    "title",
    (
        "Artifact Browser",
        "Run Launcher Placeholder",
        "Review Handoff Viewer Placeholder",
    ),
)
def test_section_props_include_required_sections(title: str) -> None:
    assert title in {section.title for section in _props().section_props}


@pytest.mark.parametrize(
    "label",
    ("Start real provider run", "Enqueue review", "Apply canonical mutation"),
)
def test_disabled_actions_include_required_actions(label: str) -> None:
    assert label in {action.label for action in _props().disabled_actions}


def test_every_disabled_action_has_explanation() -> None:
    assert all(action.explanation for action in _props().disabled_actions)


def test_every_disabled_action_has_mutation_callback_bound_false() -> None:
    assert not any(action.mutation_callback_bound for action in _props().disabled_actions)


def test_m0_demo_card_appears_in_internal_shell_props() -> None:
    assert _m0_card().card_id == "generated-full-auto-m0-demo"


def test_m0_demo_card_title_is_generated_full_auto_m0_demo() -> None:
    assert _m0_card().title == "Generated Full-Auto M0 Demo"


def test_m0_demo_card_status_ready() -> None:
    assert _m0_card().status == "Ready"


def test_m0_demo_card_contains_mock_provider_cyber_cricket_preview() -> None:
    assert _m0_card().subtitle == "Mock-provider cyber-cricket preview"


@pytest.mark.parametrize(
    "capability",
    (
        "Generated scenario: yes",
        "Generated party: yes",
        "AI KP + AI PL multi-round run: yes",
        "HTML report: yes",
        "Visual smoke: yes",
        "Index / manifest: yes",
        "Replay / Observer Viewer: yes",
        "CoC rule cue summary: yes",
        "Clue progression: yes",
        "Variant Gallery: yes",
        "Seeded variant gallery: yes",
        "fog-hotel",
        "locked-museum",
        "midnight-train",
        "Cyber-cricket variant gallery",
        "Scenario premise comparison",
        "Replay viewer links",
        "Telemetry diagnostic gallery",
        "塞博斗蛐蛐可看性诊断",
        "Cyber-cricket telemetry diagnostic gallery",
        "viewer_readiness_score",
        "run_quality_label",
        "demo-ready",
        "needs-more-clues",
        "stopped-for-adjudication",
        "needs-more-player-action",
        "需要更多线索",
        "需要 Keeper 裁定",
        "需要更多玩家行动",
        "Real-provider manual smoke templates",
        "Locale-aware command templates",
        "--display-locale zh-CN",
        "Real-provider readiness",
        "not_ready_missing_endpoint",
        "OpenAI-compatible",
        "Ollama generate",
        "llama.cpp completion",
        "Requires operator-verified endpoint",
        "Raw provider body never persisted",
        "operator-provided localhost endpoint",
        "provider preset selected",
        "shim/model already running",
        "operator-verified endpoint",
        "raw provider body never persisted",
        "no process manager",
        "no retry",
        "no DB write",
        "no review enqueue",
        "no canonical mutation",
        "no table-loop",
        "openai-compatible-chat",
        "ollama-generate",
        "llama-cpp-completion",
        "players=2",
        "max_rounds=1",
        "Do not guess endpoint",
        "Do not auto-start model",
        "Do not use non-localhost provider",
        "Do not persist raw provider body",
        "display_locale=zh-CN",
        "language_preference=zh-CN-first",
    ),
)
def test_m0_demo_card_contains_capabilities(capability: str) -> None:
    assert capability in _m0_card().capabilities


@pytest.mark.parametrize(
    "path_label",
    (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html",
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-manifest.json",
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.html",
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.md",
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer-smoke.json",
        r"Variant gallery index: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-index.html",
        r"Variant gallery manifest: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-manifest.json",
        r"Variant gallery visual smoke: build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-smoke.json",
        r"Telemetry diagnostic gallery: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.html",
        r"Telemetry diagnostic gallery JSON: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.json",
        r"Telemetry diagnostic gallery smoke: build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery-smoke.json",
    ),
)
def test_m0_demo_card_contains_path_labels(path_label: str) -> None:
    assert path_label in _m0_card().path_labels


@pytest.mark.parametrize(
    "command_label",
    (
        r"coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher",
        r"scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py",
        r"scripts\build_generated_full_auto_variant_gallery.py",
        r"scripts\visual_smoke_generated_full_auto_variant_gallery.py",
        r"scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py",
        r"--display-locale zh-CN",
        r"http://127.0.0.1:<PORT>/<ENDPOINT>",
        r"Open telemetry diagnostic gallery path",
        r"Copy OpenAI-compatible manual smoke command",
        r"Copy Ollama generate manual smoke command",
        r"Copy llama.cpp completion manual smoke command",
    ),
)
def test_m0_demo_card_contains_command_labels(command_label: str) -> None:
    assert command_label in _m0_card().command_labels


@pytest.mark.parametrize(
    "label",
    (
        "Copy M0 launcher command",
        "Copy visual smoke command",
        "Open generated index path",
        "Open replay viewer path",
        "Copy variant gallery build command",
        "Copy variant gallery visual smoke command",
        "Open variant gallery path",
        "Open telemetry diagnostic gallery path",
        "Copy real-provider manual smoke template",
        "Copy OpenAI-compatible manual smoke command",
        "Copy Ollama generate manual smoke command",
        "Copy llama.cpp completion manual smoke command",
    ),
)
def test_m0_demo_card_contains_command_copy_actions(label: str) -> None:
    assert label in {action.label for action in _m0_card().command_copy_actions}


def test_m0_demo_card_command_copy_actions_are_copy_only() -> None:
    for action in _m0_card().command_copy_actions:
        assert action.copy_only is True
        assert action.exec_bound is False
        assert action.mutation_callback_bound is False
        assert action.requires_operator_action is True


def test_m0_demo_card_contains_real_provider_readiness_payload() -> None:
    readiness = _m0_card().real_provider_readiness

    assert readiness["readiness_status"] == "not_ready_missing_endpoint"
    assert readiness["ready_to_run"] is False
    assert readiness["provider_called"] is False
    assert readiness["exec_bound"] is False
    assert readiness["mutation_callback_bound"] is False
    assert "operator-provided localhost endpoint" in readiness["missing_requirements"]
    assert "openai-compatible-chat" in readiness["available_provider_presets"]
    assert "ollama-generate" in readiness["available_provider_presets"]
    assert "llama-cpp-completion" in readiness["available_provider_presets"]
    assert readiness["suggested_players"] == 2
    assert readiness["suggested_max_rounds"] == 1
    assert "Do not guess endpoint" in readiness["no_go"]
    assert "Do not auto-start model" in readiness["no_go"]


@pytest.mark.parametrize(
    "badge",
    ("Sandbox only", "Mock provider only", "Artifact-only", "Not authoritative"),
)
def test_m0_demo_card_contains_mode_badges(badge: str) -> None:
    assert badge in _m0_card().mode_badges


@pytest.mark.parametrize(
    "boundary",
    (
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
    ),
)
def test_m0_demo_card_contains_boundary_copy(boundary: str) -> None:
    assert boundary in _m0_card().boundary_copy


def test_m0_demo_card_disabled_actions_have_mutation_callback_bound_false() -> None:
    assert not any(action.mutation_callback_bound for action in _m0_card().disabled_actions)


def test_artifact_rows_preserve_source_modes() -> None:
    view = build_sample_artifact_browser_view_model()
    props = ADAPTER.adapt(view)

    assert {row.source_mode for row in props.artifact_rows} == {
        item.source_mode.value for item in view.items if item.source_mode
    }


def test_artifact_rows_preserve_artifact_kinds() -> None:
    view = build_sample_artifact_browser_view_model()
    props = ADAPTER.adapt(view)

    assert {row.artifact_kind for row in props.artifact_rows} == {
        item.artifact_kind.value for item in view.items if item.artifact_kind
    }


def test_artifact_rows_preserve_fingerprints() -> None:
    view = build_sample_artifact_browser_view_model()
    props = ADAPTER.adapt(view)

    assert {row.path_fingerprint for row in props.artifact_rows} == {
        item.path_fingerprint for item in view.items
    }
    assert {row.content_fingerprint for row in props.artifact_rows} == {
        item.content_fingerprint for item in view.items
    }


def test_artifact_row_boundary_flags_include_no_canonical_mutation() -> None:
    assert all("no_canonical_mutation" in row.boundary_flags for row in _props().artifact_rows)


def test_diagnostics_props_exist() -> None:
    assert _props().diagnostics is not None


def test_landing_props_not_authoritative_true() -> None:
    assert _props().not_authoritative is True


def test_landing_props_canonical_state_mutated_false() -> None:
    assert _props().canonical_state_mutated is False


def test_landing_props_db_written_false() -> None:
    assert _props().db_written is False


def test_landing_props_review_enqueued_false() -> None:
    assert _props().review_enqueued is False


def test_landing_props_table_loop_used_false() -> None:
    assert _props().table_loop_used is False


def test_landing_props_behavior_memory_updated_false() -> None:
    assert _props().behavior_memory_updated is False


def test_rejects_missing_props_id() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), props_id="")),
        AiSandboxInternalShellAdapterViolationCode.MISSING_PROPS_ID,
    )


def test_rejects_missing_header_title() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), header_title="")),
        AiSandboxInternalShellAdapterViolationCode.MISSING_HEADER_TITLE,
    )


def test_rejects_missing_safety_cards() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), safety_cards=())),
        AiSandboxInternalShellAdapterViolationCode.MISSING_SAFETY_CARDS,
    )


def test_rejects_missing_artifact_rows() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), artifact_rows=())),
        AiSandboxInternalShellAdapterViolationCode.MISSING_ARTIFACT_ROWS,
    )


def test_rejects_not_authoritative_false() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), not_authoritative=False)),
        AiSandboxInternalShellAdapterViolationCode.NOT_AUTHORITATIVE_REQUIRED,
    )


def test_rejects_canonical_state_mutated_true() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), canonical_state_mutated=True)),
        AiSandboxInternalShellAdapterViolationCode.CANONICAL_MUTATION_REJECTED,
    )


def test_rejects_db_written_true() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), db_written=True)),
        AiSandboxInternalShellAdapterViolationCode.DB_WRITE_REJECTED,
    )


def test_rejects_review_enqueued_true() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), review_enqueued=True)),
        AiSandboxInternalShellAdapterViolationCode.REVIEW_ENQUEUE_REJECTED,
    )


def test_rejects_table_loop_used_true() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), table_loop_used=True)),
        AiSandboxInternalShellAdapterViolationCode.TABLE_LOOP_REJECTED,
    )


def test_rejects_behavior_memory_updated_true() -> None:
    assert _has_code(
        ADAPTER.validate_props(replace(_props(), behavior_memory_updated=True)),
        AiSandboxInternalShellAdapterViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
    )


def test_rejects_disabled_action_without_explanation() -> None:
    props = _props_with_changed_action(replace(_props().disabled_actions[0], explanation=""))

    assert _has_code(
        ADAPTER.validate_props(props),
        AiSandboxInternalShellAdapterViolationCode.DISABLED_ACTION_EXPLANATION_REQUIRED,
    )


def test_rejects_disabled_action_with_mutation_callback_bound() -> None:
    props = _props_with_changed_action(
        replace(_props().disabled_actions[0], mutation_callback_bound=True)
    )

    assert _has_code(
        ADAPTER.validate_props(props),
        AiSandboxInternalShellAdapterViolationCode.MUTATION_CALLBACK_REJECTED,
    )


def test_rejects_forbidden_action_enabled() -> None:
    action = next(action for action in _props().disabled_actions if action.label == "Enqueue review")
    props = _props_with_changed_action(replace(action, state=AiSandboxInternalShellActionState.ENABLED))

    assert _has_code(
        ADAPTER.validate_props(props),
        AiSandboxInternalShellAdapterViolationCode.FORBIDDEN_ACTION_ENABLED,
    )


def test_rejects_artifact_row_missing_fingerprint() -> None:
    props = _props_with_changed_row(replace(_props().artifact_rows[0], path_fingerprint=""))

    assert _has_code(
        ADAPTER.validate_props(props),
        AiSandboxInternalShellAdapterViolationCode.ARTIFACT_ROW_FINGERPRINT_REQUIRED,
    )


def test_rejects_artifact_row_canonical_mutation_true() -> None:
    props = _props_with_changed_row(
        replace(_props().artifact_rows[0], canonical_state_mutated=True)
    )

    assert _has_code(
        ADAPTER.validate_props(props),
        AiSandboxInternalShellAdapterViolationCode.ARTIFACT_ROW_CANONICAL_MUTATION_REJECTED,
    )


@pytest.mark.parametrize(
    ("marker", "code"),
    (
        ("raw_context", AiSandboxInternalShellAdapterViolationCode.RAW_MARKER_REJECTED),
        ("raw_provider_envelope", AiSandboxInternalShellAdapterViolationCode.RAW_MARKER_REJECTED),
        ("raw_model_output", AiSandboxInternalShellAdapterViolationCode.RAW_MARKER_REJECTED),
        ("session_json", AiSandboxInternalShellAdapterViolationCode.RAW_MARKER_REJECTED),
        ("private_notes", AiSandboxInternalShellAdapterViolationCode.SECRET_MARKER_REJECTED),
        ("secret_state_refs", AiSandboxInternalShellAdapterViolationCode.SECRET_MARKER_REJECTED),
        ("AI_PLAYER_SECRET_MARKER", AiSandboxInternalShellAdapterViolationCode.SECRET_MARKER_REJECTED),
        ("authoritative_apply", AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED),
        ("enqueue_review", AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED),
        ("approve_action", AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED),
        ("table_loop", AiSandboxInternalShellAdapterViolationCode.ACTION_MARKER_REJECTED),
        ("production_ai_enabled", AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED),
        ("autonomous_canonical", AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED),
        ("canonical_progression", AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED),
        (
            "production UI route enabled",
            AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
        ),
        (
            "real provider started",
            AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
        ),
        (
            "review was enqueued",
            AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
        ),
        (
            "behavior memory updated",
            AiSandboxInternalShellAdapterViolationCode.PRODUCTION_MARKER_REJECTED,
        ),
    ),
)
def test_rejects_forbidden_or_misleading_markers(
    marker: str,
    code: AiSandboxInternalShellAdapterViolationCode,
) -> None:
    props = replace(_props(), metadata={"unsafe": marker})

    assert _has_code(ADAPTER.validate_props(props), code)


def test_props_fingerprint_deterministic() -> None:
    props = _props()

    assert ADAPTER.compute_props_fingerprint(props) == ADAPTER.compute_props_fingerprint(props)
    assert ADAPTER.compute_props_fingerprint(props) == props.props_fingerprint


def test_changing_artifact_row_changes_props_fingerprint() -> None:
    props = _props()
    changed = _props_with_changed_row(
        replace(props.artifact_rows[0], content_fingerprint="fp-content-changed")
    )

    assert ADAPTER.compute_props_fingerprint(props) != ADAPTER.compute_props_fingerprint(changed)


def test_changing_disabled_action_explanation_changes_props_fingerprint() -> None:
    props = _props()
    changed = _props_with_changed_action(
        replace(props.disabled_actions[0], explanation="Changed explanation")
    )

    assert ADAPTER.compute_props_fingerprint(props) != ADAPTER.compute_props_fingerprint(changed)


def test_dependency_boundary_has_no_runtime_service_imports() -> None:
    source = Path(
        "src/coc_runner/application/ai_sandbox_internal_shell_view_model_adapter.py"
    ).read_text(encoding="utf-8")
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
        "db",
        "database",
        "review",
        "approve",
    ):
        assert forbidden not in import_tokens


def _props() -> AiSandboxInternalShellLandingProps:
    return ADAPTER.adapt(build_sample_artifact_browser_view_model())


def _safety_labels(props: AiSandboxInternalShellLandingProps) -> set[str]:
    return {card.label for card in props.safety_cards}


def _m0_card():
    cards = _props().m0_demo_cards
    assert cards
    return cards[0]


def _props_with_changed_action(
    changed_action: AiSandboxInternalShellActionProps,
) -> AiSandboxInternalShellLandingProps:
    props = _props()
    actions = tuple(
        changed_action if action.action_id == changed_action.action_id else action
        for action in props.disabled_actions
    )
    return replace(props, disabled_actions=actions)


def _props_with_changed_row(changed_row) -> AiSandboxInternalShellLandingProps:
    props = _props()
    rows = tuple(
        changed_row if row.row_id == changed_row.row_id else row
        for row in props.artifact_rows
    )
    return replace(props, artifact_rows=rows)


def _has_code(
    validation: AiSandboxInternalShellAdapterValidationResult,
    code: AiSandboxInternalShellAdapterViolationCode,
) -> bool:
    return any(violation.code == code for violation in validation.violations)
