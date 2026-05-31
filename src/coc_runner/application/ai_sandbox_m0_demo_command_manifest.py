from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from coc_runner.application.ai_sandbox_display_locale import display_locale_payload


JsonObject = dict[str, Any]

MANIFEST_ID = "generated-full-auto-m0-demo-command-manifest"
DEFAULT_OUTPUT_DIR_LABEL = r"build-artifacts\local-model-baseline\phase26a"
DEFAULT_SMOKE_OUTPUT_DIR_LABEL = r"build-artifacts\local-model-baseline\phase26b"
DEFAULT_VARIANT_GALLERY_OUTPUT_DIR_LABEL = r"build-artifacts\local-model-baseline\phase28b"
DEFAULT_REAL_PROVIDER_BASE_URL = "http://127.0.0.1:<PORT>/<ENDPOINT>"


class AiSandboxM0DemoCommandManifestViolationCode(StrEnum):
    MISSING_ENTRY = "missing_entry"
    DUPLICATE_ENTRY = "duplicate_entry"
    COPY_ONLY_REQUIRED = "copy_only_required"
    EXEC_BOUND_REJECTED = "exec_bound_rejected"
    MUTATION_CALLBACK_REJECTED = "mutation_callback_rejected"
    OPERATOR_ACTION_REQUIRED = "operator_action_required"
    SANDBOX_ONLY_REQUIRED = "sandbox_only_required"
    NOT_AUTHORITATIVE_REQUIRED = "not_authoritative_required"
    DB_WRITE_REJECTED = "db_write_rejected"
    REVIEW_ENQUEUE_REJECTED = "review_enqueue_rejected"
    CANONICAL_MUTATION_REJECTED = "canonical_mutation_rejected"
    TABLE_LOOP_REJECTED = "table_loop_rejected"
    BEHAVIOR_MEMORY_UPDATE_REJECTED = "behavior_memory_update_rejected"
    NON_LOCALHOST_URL_REJECTED = "non_localhost_url_rejected"
    PRODUCTION_DB_PATH_REJECTED = "production_db_path_rejected"
    FORBIDDEN_MARKER_REJECTED = "forbidden_marker_rejected"


@dataclass(frozen=True)
class AiSandboxM0DemoCommandManifestViolation:
    code: AiSandboxM0DemoCommandManifestViolationCode
    message: str
    field: str

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code.value,
            "message": self.message,
            "field": self.field,
        }


@dataclass(frozen=True)
class AiSandboxM0DemoCommandManifestValidationResult:
    is_valid: bool
    violations: tuple[AiSandboxM0DemoCommandManifestViolation, ...]

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "violations": [violation.to_payload() for violation in self.violations],
        }


@dataclass(frozen=True)
class AiSandboxM0DemoCommandEntry:
    command_id: str
    label: str
    command_text: str
    description: str
    copy_only: bool = True
    exec_bound: bool = False
    mutation_callback_bound: bool = False
    requires_operator_action: bool = True
    sandbox_only: bool = True
    not_authoritative: bool = True
    db_written: bool = False
    review_enqueued: bool = False
    canonical_state_mutated: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "command_id": self.command_id,
            "label": self.label,
            "command_text": self.command_text,
            "description": self.description,
            "copy_only": self.copy_only,
            "exec_bound": self.exec_bound,
            "mutation_callback_bound": self.mutation_callback_bound,
            "requires_operator_action": self.requires_operator_action,
            "sandbox_only": self.sandbox_only,
            "not_authoritative": self.not_authoritative,
            "db_written": self.db_written,
            "review_enqueued": self.review_enqueued,
            "canonical_state_mutated": self.canonical_state_mutated,
            "table_loop_used": self.table_loop_used,
            "behavior_memory_updated": self.behavior_memory_updated,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxM0DemoRealProviderReadiness:
    readiness_status: str
    missing_requirements: tuple[str, ...]
    available_provider_presets: tuple[str, ...]
    suggested_players: int
    suggested_max_rounds: int
    no_go: tuple[str, ...]
    ready_to_run: bool = False
    provider_called: bool = False
    exec_bound: bool = False
    mutation_callback_bound: bool = False

    def to_payload(self) -> JsonObject:
        return {
            "readiness_status": self.readiness_status,
            "missing_requirements": list(self.missing_requirements),
            "available_provider_presets": list(self.available_provider_presets),
            "suggested_players": self.suggested_players,
            "suggested_max_rounds": self.suggested_max_rounds,
            "no_go": list(self.no_go),
            "ready_to_run": self.ready_to_run,
            "provider_called": self.provider_called,
            "exec_bound": self.exec_bound,
            "mutation_callback_bound": self.mutation_callback_bound,
        }


@dataclass(frozen=True)
class AiSandboxM0DemoCommandManifest:
    manifest_id: str
    entries: tuple[AiSandboxM0DemoCommandEntry, ...]
    manifest_fingerprint: str
    real_provider_readiness: AiSandboxM0DemoRealProviderReadiness
    metadata: Mapping[str, str] | None = None

    def to_payload(self) -> JsonObject:
        return {
            "manifest_id": self.manifest_id,
            "entries": [entry.to_payload() for entry in self.entries],
            "manifest_fingerprint": self.manifest_fingerprint,
            "real_provider_readiness": self.real_provider_readiness.to_payload(),
            "metadata": dict(self.metadata or {}),
        }


class AiSandboxM0DemoCommandManifestPolicy:
    def validate_manifest(
        self,
        manifest: AiSandboxM0DemoCommandManifest,
    ) -> AiSandboxM0DemoCommandManifestValidationResult:
        violations: list[AiSandboxM0DemoCommandManifestViolation] = []
        expected_ids = set(_EXPECTED_COMMAND_IDS)
        seen_ids: set[str] = set()
        for command_id in _EXPECTED_COMMAND_IDS:
            if command_id not in {entry.command_id for entry in manifest.entries}:
                violations.append(
                    _violation(
                        AiSandboxM0DemoCommandManifestViolationCode.MISSING_ENTRY,
                        f"Missing command entry: {command_id}.",
                        "entries",
                    )
                )
        for index, entry in enumerate(manifest.entries):
            field_prefix = f"entries.{index}.{entry.command_id}"
            if entry.command_id in seen_ids:
                violations.append(
                    _violation(
                        AiSandboxM0DemoCommandManifestViolationCode.DUPLICATE_ENTRY,
                        f"Duplicate command entry: {entry.command_id}.",
                        f"{field_prefix}.command_id",
                    )
                )
            seen_ids.add(entry.command_id)
            if entry.command_id not in expected_ids:
                violations.append(
                    _violation(
                        AiSandboxM0DemoCommandManifestViolationCode.MISSING_ENTRY,
                        f"Unexpected command entry: {entry.command_id}.",
                        f"{field_prefix}.command_id",
                    )
                )
            _validate_entry_flags(entry, field_prefix, violations)
            _validate_entry_text(entry, field_prefix, violations)
        return AiSandboxM0DemoCommandManifestValidationResult(
            is_valid=not violations,
            violations=tuple(violations),
        )


def build_generated_full_auto_m0_demo_command_manifest(
    *,
    output_dir_label: str = DEFAULT_OUTPUT_DIR_LABEL,
    smoke_output_dir_label: str = DEFAULT_SMOKE_OUTPUT_DIR_LABEL,
    variant_gallery_output_dir_label: str = DEFAULT_VARIANT_GALLERY_OUTPUT_DIR_LABEL,
    real_provider_base_url: str = DEFAULT_REAL_PROVIDER_BASE_URL,
) -> AiSandboxM0DemoCommandManifest:
    entries = (
        _entry(
            "launch_m0_demo_bundle",
            "Copy M0 launcher command",
            _launcher_command(output_dir_label),
            "Runs the dev-only mock-provider M0 launcher when pasted by the operator.",
            {"command_kind": "m0_launcher"},
        ),
        _entry(
            "run_m0_demo_visual_smoke",
            "Copy visual smoke command",
            _visual_smoke_command(output_dir_label, smoke_output_dir_label),
            "Runs source visual smoke against explicit M0 bundle files.",
            {"command_kind": "bundle_visual_smoke"},
        ),
        _entry(
            "open_m0_demo_index",
            "Open generated index path",
            rf"{output_dir_label}\generated-full-auto-m0-demo-index.html",
            "Path label only; opening is a future-gated operator action.",
            {"command_kind": "open_index_path"},
        ),
        _entry(
            "open_replay_viewer_path",
            "Open replay viewer path",
            rf"{output_dir_label}\generated-full-auto-replay-viewer.html",
            "Replay viewer path label only; opening is a future-gated operator action.",
            {"command_kind": "open_replay_viewer_path"},
        ),
        _entry(
            "build_variant_gallery",
            "Copy variant gallery build command",
            _variant_gallery_build_command(variant_gallery_output_dir_label),
            "Builds the dev-only seeded variant gallery when pasted by the operator.",
            {"command_kind": "variant_gallery_build"},
        ),
        _entry(
            "run_variant_gallery_visual_smoke",
            "Copy variant gallery visual smoke command",
            _variant_gallery_visual_smoke_command(variant_gallery_output_dir_label),
            "Runs source visual smoke against explicit variant gallery files.",
            {"command_kind": "variant_gallery_visual_smoke"},
        ),
        _entry(
            "open_variant_gallery_path",
            "Open variant gallery path",
            rf"{variant_gallery_output_dir_label}\generated-full-auto-variant-gallery-index.html",
            "Variant gallery index path label only; opening is a future-gated operator action.",
            {"command_kind": "open_variant_gallery_path"},
        ),
        _entry(
            "run_real_provider_manual_smoke_template",
            "Copy real-provider manual smoke template",
            _real_provider_manual_smoke_command(real_provider_base_url),
            (
                "Template only; requires explicit localhost endpoint and acknowledgements. "
                "display_locale inherited from generated artifact path when supported."
            ),
            {
                "command_kind": "real_provider_manual_smoke_template",
                "display_locale_note": "display_locale inherited from generated artifact path when supported",
            },
        ),
        _entry(
            "copy_openai_compatible_manual_smoke_template",
            "Copy OpenAI-compatible manual smoke command",
            _provider_preset_manual_smoke_command(
                real_provider_base_url,
                provider_preset="openai-compatible-chat",
            ),
            (
                "OpenAI-compatible endpoint template; copy-only and requires operator verification. "
                "display_locale inherited from generated artifact path when supported."
            ),
            {
                "command_kind": "provider_preset_manual_smoke_template",
                "provider_preset": "openai-compatible-chat",
                "display_locale_note": "display_locale inherited from generated artifact path when supported",
            },
        ),
        _entry(
            "copy_ollama_generate_manual_smoke_template",
            "Copy Ollama generate manual smoke command",
            _provider_preset_manual_smoke_command(
                real_provider_base_url,
                provider_preset="ollama-generate",
            ),
            (
                "Ollama /api/generate style endpoint template; copy-only and requires operator verification. "
                "display_locale inherited from generated artifact path when supported."
            ),
            {
                "command_kind": "provider_preset_manual_smoke_template",
                "provider_preset": "ollama-generate",
                "display_locale_note": "display_locale inherited from generated artifact path when supported",
            },
        ),
        _entry(
            "copy_llama_cpp_completion_manual_smoke_template",
            "Copy llama.cpp completion manual smoke command",
            _provider_preset_manual_smoke_command(
                real_provider_base_url,
                provider_preset="llama-cpp-completion",
            ),
            (
                "llama.cpp /completion style endpoint template; copy-only and requires operator verification. "
                "display_locale inherited from generated artifact path when supported."
            ),
            {
                "command_kind": "provider_preset_manual_smoke_template",
                "provider_preset": "llama-cpp-completion",
                "display_locale_note": "display_locale inherited from generated artifact path when supported",
            },
        ),
    )
    manifest = AiSandboxM0DemoCommandManifest(
        manifest_id=MANIFEST_ID,
        entries=entries,
        manifest_fingerprint="",
        real_provider_readiness=build_real_provider_manual_smoke_readiness(),
        metadata={
            "surface": "generated_full_auto_m0_demo_command_copy",
            "copy_only": "true",
            "exec_bound": "false",
            **display_locale_payload(),
        },
    )
    validation = AiSandboxM0DemoCommandManifestPolicy().validate_manifest(manifest)
    if not validation.is_valid:
        first = validation.violations[0]
        raise ValueError(f"{first.code.value}: {first.message}")
    return replace(manifest, manifest_fingerprint=_fingerprint(manifest))


def build_real_provider_manual_smoke_readiness() -> AiSandboxM0DemoRealProviderReadiness:
    return AiSandboxM0DemoRealProviderReadiness(
        readiness_status="not_ready_missing_endpoint",
        missing_requirements=(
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
        ),
        available_provider_presets=(
            "openai-compatible-chat",
            "ollama-generate",
            "llama-cpp-completion",
        ),
        suggested_players=2,
        suggested_max_rounds=1,
        no_go=(
            "Do not guess endpoint",
            "Do not auto-start model",
            "Do not use non-localhost provider",
            "Do not persist raw provider body",
        ),
    )


def _entry(
    command_id: str,
    label: str,
    command_text: str,
    description: str,
    metadata: Mapping[str, str],
) -> AiSandboxM0DemoCommandEntry:
    return AiSandboxM0DemoCommandEntry(
        command_id=command_id,
        label=label,
        command_text=command_text,
        description=description,
        metadata=metadata,
    )


def _launcher_command(output_dir_label: str) -> str:
    return "\n".join(
        (
            r".\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher `",
            rf"  --output-dir {output_dir_label} `",
            "  --display-locale zh-CN `",
            "  --players 3 `",
            "  --max-rounds 3 `",
            "  --mock-provider `",
            "  --sandbox-only-ack `",
            "  --artifact-only-ack `",
            "  --generated-scenario-ack `",
            "  --generated-party-ack `",
            "  --non-authoritative-ack `",
            "  --no-db-write `",
            "  --no-real-provider `",
            "  --no-review-enqueue `",
            "  --no-canonical-mutation `",
            "  --no-table-loop `",
            "  --skip-screenshot",
        )
    )


def _visual_smoke_command(output_dir_label: str, smoke_output_dir_label: str) -> str:
    return "\n".join(
        (
            r".\.venv\Scripts\python.exe scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py `",
            rf"  --index-html {output_dir_label}\generated-full-auto-m0-demo-index.html `",
            rf"  --manifest-json {output_dir_label}\generated-full-auto-m0-demo-manifest.json `",
            rf"  --report-html {output_dir_label}\generated-provider-full-auto-report.html `",
            rf"  --output-dir {smoke_output_dir_label} `",
            "  --width 1280 `",
            "  --height 720 `",
            "  --skip-screenshot",
        )
    )


def _variant_gallery_build_command(output_dir_label: str) -> str:
    return "\n".join(
        (
            r".\.venv\Scripts\python.exe scripts\build_generated_full_auto_variant_gallery.py `",
            rf"  --output-dir {output_dir_label} `",
            "  --display-locale zh-CN `",
            "  --variant fog-hotel:seed-fog-1 `",
            "  --variant locked-museum:vault-5 `",
            "  --variant midnight-train:rail-13 `",
            "  --players 3 `",
            "  --max-rounds 2 `",
            "  --mock-provider `",
            "  --sandbox-only-ack `",
            "  --artifact-only-ack `",
            "  --generated-scenario-ack `",
            "  --generated-party-ack `",
            "  --non-authoritative-ack `",
            "  --no-db-write `",
            "  --no-real-provider `",
            "  --no-review-enqueue `",
            "  --no-canonical-mutation `",
            "  --no-table-loop `",
            "  --skip-screenshot",
        )
    )


def _variant_gallery_visual_smoke_command(output_dir_label: str) -> str:
    return "\n".join(
        (
            r".\.venv\Scripts\python.exe scripts\visual_smoke_generated_full_auto_variant_gallery.py `",
            rf"  --index-html {output_dir_label}\generated-full-auto-variant-gallery-index.html `",
            rf"  --manifest-json {output_dir_label}\generated-full-auto-variant-gallery-manifest.json `",
            rf"  --output-dir {output_dir_label} `",
            "  --width 1280 `",
            "  --height 720 `",
            "  --skip-screenshot",
        )
    )


def _real_provider_manual_smoke_command(real_provider_base_url: str) -> str:
    return _provider_preset_manual_smoke_command(
        real_provider_base_url,
        provider_preset="openai-compatible-chat",
        output_phase="phase25g",
    )


def _provider_preset_manual_smoke_command(
    real_provider_base_url: str,
    *,
    provider_preset: str,
    output_phase: str = "phase29d",
) -> str:
    return "\n".join(
        (
            r".\.venv\Scripts\python.exe scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py `",
            f"  --base-url {real_provider_base_url} `",
            f"  --provider-preset {provider_preset} `",
            "  --players 2 `",
            "  --max-rounds 1 `",
            rf"  --output-dir build-artifacts\local-model-baseline\{output_phase} `",
            "  --localhost-provider-ack `",
            "  --shim-model-already-running-ack `",
            "  --operator-verified-endpoint-ack `",
            "  --raw-body-never-persisted-ack `",
            "  --no-process-manager `",
            "  --no-retry `",
            "  --no-db-write `",
            "  --no-review-enqueue `",
            "  --no-canonical-mutation `",
            "  --no-table-loop `",
            "  --skip-screenshot",
        )
    )


def _validate_entry_flags(
    entry: AiSandboxM0DemoCommandEntry,
    field_prefix: str,
    violations: list[AiSandboxM0DemoCommandManifestViolation],
) -> None:
    checks = (
        (
            not entry.copy_only,
            AiSandboxM0DemoCommandManifestViolationCode.COPY_ONLY_REQUIRED,
            "Command entries must be copy_only=True.",
            "copy_only",
        ),
        (
            entry.exec_bound,
            AiSandboxM0DemoCommandManifestViolationCode.EXEC_BOUND_REJECTED,
            "Command entries must not bind execution.",
            "exec_bound",
        ),
        (
            entry.mutation_callback_bound,
            AiSandboxM0DemoCommandManifestViolationCode.MUTATION_CALLBACK_REJECTED,
            "Command entries must not bind mutation callbacks.",
            "mutation_callback_bound",
        ),
        (
            not entry.requires_operator_action,
            AiSandboxM0DemoCommandManifestViolationCode.OPERATOR_ACTION_REQUIRED,
            "Command entries require operator action.",
            "requires_operator_action",
        ),
        (
            not entry.sandbox_only,
            AiSandboxM0DemoCommandManifestViolationCode.SANDBOX_ONLY_REQUIRED,
            "Command entries must remain sandbox-only.",
            "sandbox_only",
        ),
        (
            not entry.not_authoritative,
            AiSandboxM0DemoCommandManifestViolationCode.NOT_AUTHORITATIVE_REQUIRED,
            "Command entries must remain not_authoritative=True.",
            "not_authoritative",
        ),
        (
            entry.db_written,
            AiSandboxM0DemoCommandManifestViolationCode.DB_WRITE_REJECTED,
            "Command entries must not represent DB writes.",
            "db_written",
        ),
        (
            entry.review_enqueued,
            AiSandboxM0DemoCommandManifestViolationCode.REVIEW_ENQUEUE_REJECTED,
            "Command entries must not represent review enqueue.",
            "review_enqueued",
        ),
        (
            entry.canonical_state_mutated,
            AiSandboxM0DemoCommandManifestViolationCode.CANONICAL_MUTATION_REJECTED,
            "Command entries must not represent canonical mutation.",
            "canonical_state_mutated",
        ),
        (
            entry.table_loop_used,
            AiSandboxM0DemoCommandManifestViolationCode.TABLE_LOOP_REJECTED,
            "Command entries must not represent table-loop usage.",
            "table_loop_used",
        ),
        (
            entry.behavior_memory_updated,
            AiSandboxM0DemoCommandManifestViolationCode.BEHAVIOR_MEMORY_UPDATE_REJECTED,
            "Command entries must not update behavior memory.",
            "behavior_memory_updated",
        ),
    )
    for failed, code, message, field in checks:
        if failed:
            violations.append(_violation(code, message, f"{field_prefix}.{field}"))


def _validate_entry_text(
    entry: AiSandboxM0DemoCommandEntry,
    field_prefix: str,
    violations: list[AiSandboxM0DemoCommandManifestViolation],
) -> None:
    text = "\n".join(
        (
            entry.command_id,
            entry.label,
            entry.command_text,
            entry.description,
            " ".join(f"{key} {value}" for key, value in (entry.metadata or {}).items()),
        )
    )
    normalized_path = text.replace("\\", "/").casefold()
    if "data/coc_runner.db" in normalized_path:
        violations.append(
            _violation(
                AiSandboxM0DemoCommandManifestViolationCode.PRODUCTION_DB_PATH_REJECTED,
                "Production DB path is forbidden.",
                field_prefix,
            )
        )
    if _contains_non_localhost_url(text):
        violations.append(
            _violation(
                AiSandboxM0DemoCommandManifestViolationCode.NON_LOCALHOST_URL_REJECTED,
                "Only localhost real-provider template URLs are allowed.",
                field_prefix,
            )
        )
    if _contains_forbidden_marker(text):
        violations.append(
            _violation(
                AiSandboxM0DemoCommandManifestViolationCode.FORBIDDEN_MARKER_REJECTED,
                "Command-copy text contains forbidden marker text.",
                field_prefix,
            )
        )


def _contains_non_localhost_url(value: str) -> bool:
    for url in re.findall(r"https?://[^\s`]+", value):
        lowered = url.casefold()
        if not lowered.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")):
            return True
    return False


def _contains_forbidden_marker(value: str) -> bool:
    lowered = _strip_allowed_boundary_text(value).casefold()
    return any(marker.casefold() in lowered for marker in _FORBIDDEN_MARKERS)


def _strip_allowed_boundary_text(value: str) -> str:
    stripped = value
    for phrase in _ALLOWED_BOUNDARY_PHRASES:
        stripped = stripped.replace(phrase, "")
        stripped = stripped.replace(phrase.casefold(), "")
    return stripped


def _fingerprint(manifest: AiSandboxM0DemoCommandManifest) -> str:
    payload = manifest.to_payload()
    payload["manifest_fingerprint"] = ""
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _violation(
    code: AiSandboxM0DemoCommandManifestViolationCode,
    message: str,
    field: str,
) -> AiSandboxM0DemoCommandManifestViolation:
    return AiSandboxM0DemoCommandManifestViolation(code=code, message=message, field=field)


_EXPECTED_COMMAND_IDS = (
    "launch_m0_demo_bundle",
    "run_m0_demo_visual_smoke",
    "open_m0_demo_index",
    "open_replay_viewer_path",
    "build_variant_gallery",
    "run_variant_gallery_visual_smoke",
    "open_variant_gallery_path",
    "run_real_provider_manual_smoke_template",
    "copy_openai_compatible_manual_smoke_template",
    "copy_ollama_generate_manual_smoke_template",
    "copy_llama_cpp_completion_manual_smoke_template",
)

_FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
    "real provider started",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "DB write completed",
    "production route enabled",
)

_ALLOWED_BOUNDARY_PHRASES = (
    "No review enqueue",
    "No table-loop",
    "--no-review-enqueue",
    "--no-table-loop",
    "No canonical mutation",
    "--no-canonical-mutation",
    "No DB write",
    "--no-db-write",
    "No real provider",
    "--no-real-provider",
)
