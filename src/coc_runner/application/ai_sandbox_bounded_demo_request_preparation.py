from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256,
    BoundedDemoInvestigatorPromptVariant,
    load_bounded_demo_investigator_prompt,
)


DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE = "雾港钟声"
DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION = (
    "我先观察码头钟楼与海雾的变化，并询问附近居民昨夜是否听到异常钟声。"
)
DEFAULT_BOUNDED_DEMO_PROVIDER_ENDPOINT = (
    "http://127.0.0.1:11434/api/generate"
)
DEFAULT_BOUNDED_DEMO_NUM_PREDICT = 256
DEFAULT_BOUNDED_DEMO_TEMPERATURE = 0.2
DEFAULT_BOUNDED_DEMO_TOP_P = 0.9
DEFAULT_BOUNDED_DEMO_SEED = 28501

_BOUNDARY_REQUIREMENTS = (
    "ai_draft",
    "noncanonical",
    "keeper_review_required",
)
_RAW_CONTEXT_MARKERS = (
    "raw_context",
    "raw context",
    "raw-context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
)


@dataclass(frozen=True, slots=True)
class BoundedDemoGenerationSettings:
    temperature: float = DEFAULT_BOUNDED_DEMO_TEMPERATURE
    top_p: float = DEFAULT_BOUNDED_DEMO_TOP_P
    seed: int = DEFAULT_BOUNDED_DEMO_SEED
    num_predict: int = DEFAULT_BOUNDED_DEMO_NUM_PREDICT

    def __post_init__(self) -> None:
        if not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if not 0 < self.top_p <= 1:
            raise ValueError("top_p must be greater than 0 and at most 1")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")
        if not 1 <= self.num_predict <= 2048:
            raise ValueError("num_predict must be between 1 and 2048")

    def as_payload(self) -> dict[str, int | float]:
        return {
            "num_predict": self.num_predict,
            "seed": self.seed,
            "temperature": self.temperature,
            "top_p": self.top_p,
        }


@dataclass(frozen=True, slots=True)
class BoundedDemoInvestigatorRequestPreparation:
    selected_variant: BoundedDemoInvestigatorPromptVariant
    prompt_path: Path
    template_prompt_sha256: str
    prompt_sha256: str
    rendered_prompt: str
    model: str
    endpoint: str
    payload: Mapping[str, object]
    boundary_requirements: tuple[str, ...]
    dev_only: bool = True
    network_call_performed: bool = False
    db_write_performed: bool = False
    production_provider_path_changed: bool = False
    global_provider_default_changed: bool = False
    raw_provider_body_persisted: bool = False
    output_auto_approved: bool = False
    keeper_review_required: bool = True

    @property
    def prompt_file(self) -> str:
        return self.prompt_path.name

    def as_metadata(self) -> dict[str, object]:
        return {
            "selected_variant": self.selected_variant,
            "prompt_file": self.prompt_file,
            "template_prompt_sha256": self.template_prompt_sha256,
            "prompt_sha256": self.prompt_sha256,
            "model": self.model,
            "endpoint": self.endpoint,
            "boundary_requirements": list(self.boundary_requirements),
            "dev_only": self.dev_only,
            "network_call_performed": self.network_call_performed,
            "db_write_performed": self.db_write_performed,
            "production_provider_path_changed": self.production_provider_path_changed,
            "global_provider_default_changed": self.global_provider_default_changed,
            "raw_provider_body_persisted": self.raw_provider_body_persisted,
            "output_auto_approved": self.output_auto_approved,
            "keeper_review_required": self.keeper_review_required,
        }


def prepare_bounded_demo_investigator_request(
    *,
    sanitized_prior_context: str,
    selected_model: str,
    scenario_title: str = DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
    investigator_declaration: str = (
        DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION
    ),
    variant: str | None = None,
    generation_settings: BoundedDemoGenerationSettings | None = None,
    prompt_dir: Path | None = None,
) -> BoundedDemoInvestigatorRequestPreparation:
    """Prepare one dev-only Ollama request without performing I/O beyond prompt load."""
    context = _required_public_text(
        sanitized_prior_context,
        field_name="sanitized_prior_context",
    )
    _reject_raw_context_markers(context)
    title = _required_public_text(scenario_title, field_name="scenario_title")
    declaration = _required_public_text(
        investigator_declaration,
        field_name="investigator_declaration",
    )
    model = _validate_model(selected_model)
    settings = generation_settings or BoundedDemoGenerationSettings()
    loaded = load_bounded_demo_investigator_prompt(
        variant,
        prompt_dir=prompt_dir,
    )
    rendered_prompt = _render_prompt(
        template=loaded.content,
        scenario_title=title,
        sanitized_prior_context=context,
        investigator_declaration=declaration,
    )
    payload: Mapping[str, object] = {
        "model": model,
        "prompt": rendered_prompt,
        "stream": False,
        "options": settings.as_payload(),
        "keep_alive": 0,
    }
    return BoundedDemoInvestigatorRequestPreparation(
        selected_variant=loaded.selection.selected_variant,
        prompt_path=loaded.selection.prompt_path,
        template_prompt_sha256=_sha256_text(loaded.content),
        prompt_sha256=_sha256_text(rendered_prompt),
        rendered_prompt=rendered_prompt,
        model=model,
        endpoint=DEFAULT_BOUNDED_DEMO_PROVIDER_ENDPOINT,
        payload=payload,
        boundary_requirements=_BOUNDARY_REQUIREMENTS,
    )


def build_dev_only_bounded_demo_request_preparation_contract() -> dict[str, object]:
    return {
        "dev_only_bounded_demo_request_preparation_contract_present": True,
        "contract_id": "dev_only_bounded_demo_request_preparation_v1",
        "callable_preparation_path_required": True,
        "execution_path_included": False,
        "default_variant": "guardrailed",
        "explicit_baseline_supported": True,
        "baseline_prompt_sha256": (
            BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
        ),
        "unknown_variant_rejected": True,
        "missing_prompt_rejected": True,
        "silent_fallback_allowed": False,
        "scenario_title": DEFAULT_BOUNDED_DEMO_SCENARIO_TITLE,
        "fixed_investigator_declaration": (
            DEFAULT_BOUNDED_DEMO_INVESTIGATOR_DECLARATION
        ),
        "sanitized_prior_context_only": True,
        "raw_prior_output_allowed": False,
        "request_payload_contains_model": True,
        "request_payload_contains_prompt": True,
        "request_payload_stream_false": True,
        "network_call_during_preparation": False,
        "global_provider_default_changed": False,
        "production_provider_path_changed": False,
        "provider_budget": 0,
        "provider_call_allowed_during_preparation": False,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
    }


def _required_public_text(value: str, *, field_name: str) -> str:
    normalized = str(value).strip()
    if not normalized:
        raise ValueError(f"{field_name} is required")
    if any(character in normalized for character in ("\x00", "\r")):
        raise ValueError(f"{field_name} contains unsupported control characters")
    return normalized


def _reject_raw_context_markers(value: str) -> None:
    normalized = value.casefold()
    hit = next((marker for marker in _RAW_CONTEXT_MARKERS if marker in normalized), None)
    if hit is not None:
        raise ValueError("sanitized_prior_context contains a raw or private marker")


def _validate_model(value: str) -> str:
    normalized = str(value).strip()
    if not normalized or len(normalized) > 160:
        raise ValueError("selected_model is invalid")
    if any(character in normalized for character in "\r\n\t\x00"):
        raise ValueError("selected_model is invalid")
    return normalized


def _render_prompt(
    *,
    template: str,
    scenario_title: str,
    sanitized_prior_context: str,
    investigator_declaration: str,
) -> str:
    fixture = "\n".join(
        (
            "本次公开安全输入：",
            f"- 场景标题：{scenario_title}",
            f"- 上一阶段 sanitized summary：{sanitized_prior_context}",
            f"- 本次固定调查员声明：{investigator_declaration}",
            "请只返回简体中文草稿正文与末尾状态边界，不要解释请求。",
        )
    )
    return f"{template.rstrip()}\n\n{fixture}\n"


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
