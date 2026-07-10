from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast


BoundedDemoInvestigatorPromptVariant = Literal["baseline", "guardrailed"]

DEFAULT_BOUNDED_DEMO_INVESTIGATOR_PROMPT_VARIANT: (
    BoundedDemoInvestigatorPromptVariant
) = "guardrailed"
BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256 = (
    "bb9d4b5e5de3d10d98cb336baa2c9b7232f04c8390db27909a20294fe5b48a53"
)


@dataclass(frozen=True, slots=True)
class BoundedDemoInvestigatorPromptSelection:
    selected_variant: BoundedDemoInvestigatorPromptVariant
    prompt_path: Path
    explicit_boundary_required: bool
    ai_draft_required: bool
    noncanonical_required: bool
    keeper_review_required: bool

    @property
    def prompt_file(self) -> str:
        return self.prompt_path.name

    def as_metadata(self) -> dict[str, object]:
        return {
            "selected_variant": self.selected_variant,
            "prompt_file": self.prompt_file,
            "explicit_boundary_required": self.explicit_boundary_required,
            "ai_draft_required": self.ai_draft_required,
            "noncanonical_required": self.noncanonical_required,
            "keeper_review_required": self.keeper_review_required,
        }


@dataclass(frozen=True, slots=True)
class LoadedBoundedDemoInvestigatorPrompt:
    selection: BoundedDemoInvestigatorPromptSelection
    content: str

    def as_metadata(self) -> dict[str, object]:
        return self.selection.as_metadata()


_VARIANT_CONFIG: dict[
    BoundedDemoInvestigatorPromptVariant,
    tuple[str, bool, bool, bool, bool],
] = {
    "baseline": (
        "bounded_demo_investigator_response_user_prompt.txt",
        False,
        False,
        False,
        False,
    ),
    "guardrailed": (
        "bounded_demo_investigator_response_guardrailed_user_prompt.txt",
        True,
        True,
        True,
        True,
    ),
}


def _default_prompt_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "prompts" / "local_llm"


def get_bounded_demo_investigator_prompt_variant(
    variant: str | None = None,
    *,
    prompt_dir: Path | None = None,
) -> BoundedDemoInvestigatorPromptSelection:
    selected = (
        DEFAULT_BOUNDED_DEMO_INVESTIGATOR_PROMPT_VARIANT
        if variant is None
        else variant
    )
    if selected not in _VARIANT_CONFIG:
        allowed = ", ".join(sorted(_VARIANT_CONFIG))
        raise ValueError(
            f"Unsupported bounded-demo Investigator prompt variant: {selected!r}; "
            f"expected one of: {allowed}."
        )

    typed_variant = cast(BoundedDemoInvestigatorPromptVariant, selected)
    (
        prompt_file,
        explicit_boundary_required,
        ai_draft_required,
        noncanonical_required,
        keeper_review_required,
    ) = _VARIANT_CONFIG[typed_variant]
    path = (prompt_dir or _default_prompt_dir()) / prompt_file
    if not path.is_file():
        raise FileNotFoundError(
            "Bounded-demo Investigator prompt file is required and no fallback is "
            f"allowed: {path}"
        )
    return BoundedDemoInvestigatorPromptSelection(
        selected_variant=typed_variant,
        prompt_path=path,
        explicit_boundary_required=explicit_boundary_required,
        ai_draft_required=ai_draft_required,
        noncanonical_required=noncanonical_required,
        keeper_review_required=keeper_review_required,
    )


def load_bounded_demo_investigator_prompt(
    variant: str | None = None,
    *,
    prompt_dir: Path | None = None,
) -> LoadedBoundedDemoInvestigatorPrompt:
    selection = get_bounded_demo_investigator_prompt_variant(
        variant,
        prompt_dir=prompt_dir,
    )
    return LoadedBoundedDemoInvestigatorPrompt(
        selection=selection,
        content=selection.prompt_path.read_text(encoding="utf-8"),
    )


def build_bounded_demo_investigator_prompt_adoption_contract() -> dict[str, object]:
    preferred = get_bounded_demo_investigator_prompt_variant()
    baseline = get_bounded_demo_investigator_prompt_variant("baseline")
    return {
        "bounded_demo_investigator_prompt_adoption_contract_present": True,
        "contract_id": "bounded_demo_investigator_prompt_adoption_v1",
        "preferred_variant": preferred.selected_variant,
        "default_variant_for_future_bounded_demo": preferred.selected_variant,
        "preferred_prompt_file": preferred.prompt_file,
        "preferred_boundary_metadata": preferred.as_metadata(),
        "baseline_variant_retained": True,
        "baseline_prompt_file": baseline.prompt_file,
        "baseline_prompt_sha256": (
            BASELINE_BOUNDED_DEMO_INVESTIGATOR_PROMPT_SHA256
        ),
        "baseline_prompt_unchanged": True,
        "baseline_variant_explicitly_selectable": True,
        "guardrailed_variant_explicitly_selectable": True,
        "selector_integrated": True,
        "runtime_call_path_present": False,
        "runtime_scope": "selector_only_no_callable_runtime",
        "preferred_variant_for_future_calls": preferred.selected_variant,
        "global_provider_default_changed": False,
        "production_provider_path_changed": False,
        "bounded_demo_scope_only": True,
        "selection_fail_closed": True,
        "unknown_variant_rejected": True,
        "silent_fallback_allowed": False,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "command_executed": False,
            "recovery_executed": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }
