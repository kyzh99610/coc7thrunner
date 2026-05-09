from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from html import escape as html_escape
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_scenario_selection import (
    AiInvestigatorPlan,
    AiSandboxModelProfile,
    AiSandboxPartyPlan,
    AiSandboxScenarioPlan,
    AiSandboxScenarioSelectionPolicy,
    JsonObject,
)


DEFAULT_OUTPUT_DIR = "build-artifacts/local-model-baseline/phase14f"
SUPPORTED_SAMPLES = {"fog-hotel"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only AI sandbox scenario and actor selection preview. "
            "This command builds artifact-only scenario, party, and investigator "
            "plans. It does not create canonical actors, write DB state, call a "
            "model, enqueue review, approve, or run table-loop automation."
        )
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sample", choices=sorted(SUPPORTED_SAMPLES))
    source.add_argument("--input", help="Optional JSON selection input file.")
    parser.add_argument("--investigators", type=int, default=2)
    parser.add_argument("--seed", default="42")
    parser.add_argument("--output-json", help="Optional JSON artifact output path.")
    parser.add_argument("--output-md", help="Optional Markdown artifact output path.")
    return parser


def run_ai_sandbox_selection_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.investigators < 1 or args.investigators > 4:
        _write_json(
            errors,
            _error_payload(
                code="invalid_investigator_count",
                message="--investigators must be between 1 and 4.",
                field="investigators",
            ),
        )
        return 2

    try:
        bundle = (
            _build_sample_bundle(sample=args.sample, count=args.investigators, seed=args.seed)
            if args.sample
            else _build_input_bundle(Path(str(args.input)))
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        _write_json(
            errors,
            _error_payload(
                code="selection_preview_input_invalid",
                message=str(exc),
                field="input",
            ),
        )
        return 2

    payload = _preview_payload(bundle)
    if not payload["ok"]:
        _write_json(errors, payload)
        return 2

    if args.output_json:
        _write_text(
            Path(args.output_json),
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
    if args.output_md:
        _write_text(Path(args.output_md), _render_markdown(payload))

    output.write(json.dumps(_stdout_summary(payload), ensure_ascii=False, sort_keys=True) + "\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_selection_preview(argv)


def _build_sample_bundle(
    *,
    sample: str,
    count: int,
    seed: str,
) -> JsonObject:
    if sample not in SUPPORTED_SAMPLES:
        raise ValueError(f"unsupported sample: {sample}")
    scenario = AiSandboxScenarioPlan.build(
        scenario_id="scenario-fog-hotel",
        title="雾港旅店的低语",
        language="zh-CN",
        opening_scene_id="scene.account-room",
        recommended_player_count=count,
        tone="潮湿、压抑、调查向",
        era="1920s",
        location="雾港",
        available_investigator_hooks=("旧账册异常", "失踪货物", "欠条纠纷"),
        public_premise="调查员来到雾港旅店调查一批失踪货物与旧账册异常。",
        kp_only_premise="旅店账房隐藏了与旧海图和欠条相关的秘密线索。",
        initial_visible_facts=("旅店账房", "旧账册", "欠条", "秦老板"),
        initial_hidden_facts=("KP_ONLY_HIDDEN_LEDGER_TRUTH",),
        safety_content_notes=("低烈度恐怖氛围；避免直接揭示幕后真相。",),
        source_path="samples/fog-hotel.json",
        scenario_pack_metadata={"sample": sample, "seed": seed},
    )
    model_profile = AiSandboxModelProfile.build(
        profile_id="local-qwen36-preview",
        display_name="Local Qwen preview profile",
        provider_family="local",
        model_name="local-qwen36-35b-q4",
        speed_tier="manual",
        quality_tier="quality",
        timeout_seconds=15,
        localhost_only=True,
        metadata={"endpoint_label": "localhost-only"},
    )
    investigators = _sample_investigators(count=count, seed=seed, model_profile=model_profile)
    party = AiSandboxPartyPlan.build(
        party_id="party-fog-hotel-preview",
        scenario_id=scenario.scenario_id,
        count=count,
        random_seed=seed,
        investigators=investigators,
        coverage_hints=("social", "investigation", "physical", "academic"),
        duplicate_archetype_policy="avoid_exact_duplicate",
        party_public_hook="这支队伍都被雾港旅店旧账册异常牵连。",
        model_profile=model_profile,
        metadata={"artifact_only": "true"},
    )
    return {"scenario": scenario, "party": party, "model_profile": model_profile}


def _sample_investigators(
    *,
    count: int,
    seed: str,
    model_profile: AiSandboxModelProfile,
) -> tuple[AiInvestigatorPlan, ...]:
    templates = (
        {
            "display_name": "林舟",
            "occupation": "记者",
            "archetype": "social-investigator",
            "public_background": "追查雾港旅店旧账册异常的报社记者。",
            "private_background": "收到匿名线报，但尚未向其他调查员公开。",
            "motivation": "确认旧账册与失踪货物是否有关。",
            "investigation_style": "先观察再询问",
            "speaking_style": "克制、礼貌",
            "skill_focus": ("话术", "侦查"),
        },
        {
            "display_name": "周岚",
            "occupation": "古物研究者",
            "archetype": "academic",
            "public_background": "受托鉴定旅店账房中夹着的旧海图拓片。",
            "private_background": "曾在档案馆见过相似符号，但只记得碎片。",
            "motivation": "确认旧海图拓片是否属于同一批货物。",
            "investigation_style": "检查文献与物证",
            "speaking_style": "谨慎、分析型",
            "skill_focus": ("图书馆使用", "神秘学"),
        },
        {
            "display_name": "沈砚",
            "occupation": "退役水手",
            "archetype": "physical",
            "public_background": "熟悉雾港码头，愿意协助调查失踪货物。",
            "private_background": "过去欠过码头帮派人情，暂未公开。",
            "motivation": "保护同行并确认货物去向。",
            "investigation_style": "观察环境与退路",
            "speaking_style": "直接、少言",
            "skill_focus": ("聆听", "格斗"),
        },
        {
            "display_name": "许棠",
            "occupation": "医生",
            "archetype": "support",
            "public_background": "随队调查旅店中几起奇怪失眠症状。",
            "private_background": "担心病历记录会牵出旧日误诊。",
            "motivation": "确认失眠症状是否由环境或人为因素造成。",
            "investigation_style": "询问证词并观察身体状态",
            "speaking_style": "温和、专业",
            "skill_focus": ("医学", "心理学"),
        },
    )
    offset = sum(ord(char) for char in seed) % len(templates)
    ordered = [templates[(offset + index) % len(templates)] for index in range(count)]
    return tuple(
        AiInvestigatorPlan.build(
            actor_id=f"ai-investigator-{index}",
            model_profile=model_profile.profile_id,
            relationship_hooks=(f"与雾港旅店线索有关的第 {index} 个安全公开钩子。",),
            risk_tolerance="medium",
            metadata={"sample_seed": seed},
            **template,
        )
        for index, template in enumerate(ordered, start=1)
    )


def _build_input_bundle(path: Path) -> JsonObject:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("selection input must be a JSON object")
    scenario_payload = payload.get("scenario")
    if not isinstance(scenario_payload, dict):
        raise ValueError("selection input requires a scenario object")
    scenario = AiSandboxScenarioPlan.build(**scenario_payload)

    profile_payload = payload.get("model_profile") or {}
    if not isinstance(profile_payload, dict):
        raise ValueError("model_profile must be an object")
    model_profile = AiSandboxModelProfile.build(
        profile_id=profile_payload.get("profile_id", "local-preview"),
        display_name=profile_payload.get("display_name", "Local preview profile"),
        provider_family=profile_payload.get("provider_family", "local"),
        model_name=profile_payload.get("model_name", "local-preview-model"),
        speed_tier=profile_payload.get("speed_tier"),
        quality_tier=profile_payload.get("quality_tier"),
        timeout_seconds=profile_payload.get("timeout_seconds"),
        localhost_only=profile_payload.get("localhost_only", True),
        metadata=profile_payload.get("metadata", {}),
    )

    investigator_payloads = payload.get("investigators")
    if not isinstance(investigator_payloads, list) or not investigator_payloads:
        raise ValueError("selection input requires a non-empty investigators array")
    investigators = tuple(
        AiInvestigatorPlan.build(**item)
        for item in investigator_payloads
        if isinstance(item, dict)
    )
    if len(investigators) != len(investigator_payloads):
        raise ValueError("each investigator must be an object")

    party_payload = payload.get("party") or {}
    if not isinstance(party_payload, dict):
        raise ValueError("party must be an object")
    party = AiSandboxPartyPlan.build(
        party_id=party_payload.get("party_id", "party-preview"),
        scenario_id=party_payload.get("scenario_id", scenario.scenario_id),
        count=party_payload.get("count", len(investigators)),
        random_seed=party_payload.get("random_seed"),
        investigators=investigators,
        coverage_hints=party_payload.get("coverage_hints", ()),
        duplicate_archetype_policy=party_payload.get("duplicate_archetype_policy"),
        party_public_hook=party_payload.get("party_public_hook"),
        model_profile=model_profile,
        metadata=party_payload.get("metadata", {}),
    )
    return {"scenario": scenario, "party": party, "model_profile": model_profile}


def _preview_payload(bundle: JsonObject) -> JsonObject:
    scenario = bundle["scenario"]
    party = bundle["party"]
    model_profile = bundle["model_profile"]
    if not isinstance(scenario, AiSandboxScenarioPlan):
        raise TypeError("scenario must be AiSandboxScenarioPlan")
    if not isinstance(party, AiSandboxPartyPlan):
        raise TypeError("party must be AiSandboxPartyPlan")
    if not isinstance(model_profile, AiSandboxModelProfile):
        raise TypeError("model_profile must be AiSandboxModelProfile")

    policy = AiSandboxScenarioSelectionPolicy()
    validations = {
        "scenario": policy.validate_scenario(scenario).to_payload(),
        "party": policy.validate_party(party).to_payload(),
        "model_profile": policy.validate_model_profile(model_profile).to_payload(),
    }
    ok = all(validation["is_valid"] for validation in validations.values())
    runner_actor_plans = [actor.to_payload() for actor in party.to_runner_actor_plans()]
    return {
        "ok": ok,
        "mode": "artifact_only_selection_preview",
        "boundaries": {
            "artifact_only": True,
            "not_canonical_actors": True,
            "no_db_write": True,
            "no_auto_approve": True,
            "no_model_call": True,
        },
        "validation": validations,
        "scenario": {
            "player_preview": scenario.to_player_preview(),
            "keeper_preview": scenario.to_keeper_preview(),
            "log_metadata": scenario.to_log_metadata(),
        },
        "party": {
            "public_preview": party.to_public_preview(),
            "log_metadata": party.to_log_metadata(),
            "runner_actor_plans": runner_actor_plans,
        },
        "investigators": [
            {
                "actor_id": investigator.actor_id,
                "public_preview": investigator.to_public_preview(),
                "private_preview_metadata": investigator.to_log_metadata(),
            }
            for investigator in party.investigators
        ],
        "fingerprints": {
            "scenario": scenario.stable_fingerprint(),
            "party": party.stable_fingerprint(),
            "model_profile": model_profile.stable_fingerprint(),
        },
    }


def _render_markdown(payload: JsonObject) -> str:
    scenario = payload["scenario"]
    party = payload["party"]
    investigators = payload["investigators"]
    lines = [
        "# AI Sandbox Selection Preview",
        "",
        "> Artifact-only preview. Not canonical actors. No DB write. No auto approve. No model call.",
        "",
        "## Scenario Public Preview",
        "",
    ]
    public = scenario["player_preview"]
    lines.extend(
        [
            f"- Title: {_md(public.get('title'))}",
            f"- Public premise: {_md(public.get('public_premise'))}",
            f"- Tone: {_md(public.get('tone'))}",
            f"- Era: {_md(public.get('era'))}",
            f"- Location: {_md(public.get('location'))}",
            "- Visible facts:",
        ]
    )
    for fact in public.get("initial_visible_facts") or []:
        lines.append(f"  - {_md(fact)}")

    keeper = scenario["keeper_preview"]
    lines.extend(
        [
            "",
            "## Keeper-Only Preview",
            "",
            "<details>",
            "<summary>Keeper-only scenario notes</summary>",
            "",
            f"- KP-only premise: {_md(keeper.get('kp_only_premise'))}",
            "- Hidden facts:",
        ]
    )
    for fact in keeper.get("initial_hidden_facts") or []:
        lines.append(f"  - {_md(fact)}")
    lines.extend(["", "</details>", "", "## Party Preview", ""])

    party_public = party["public_preview"]
    lines.extend(
        [
            f"- Count: {_md(party_public.get('count'))}",
            f"- Seed: {_md(party_public.get('random_seed'))}",
            f"- Fingerprint: {_md(party_public.get('fingerprint'))}",
            "- Coverage hints:",
        ]
    )
    for hint in party_public.get("coverage_hints") or []:
        lines.append(f"  - {_md(hint)}")

    lines.extend(["", "## Investigators", ""])
    for entry in investigators:
        preview = entry["public_preview"]
        metadata = entry["private_preview_metadata"]
        lines.extend(
            [
                f"### {_md(preview.get('actor_id'))}",
                "",
                f"- Display name: {_md(preview.get('display_name'))}",
                f"- Archetype: {_md(preview.get('archetype'))}",
                f"- Occupation: {_md(preview.get('occupation'))}",
                f"- Public background: {_md(preview.get('public_background'))}",
                f"- Investigation style: {_md(preview.get('investigation_style'))}",
                f"- Speaking style: {_md(preview.get('speaking_style'))}",
                f"- Model profile: {_md(preview.get('model_profile'))}",
                f"- Private metadata fingerprint: {_md(metadata.get('fingerprint'))}",
                "- Private background: hidden by default",
                "",
            ]
        )

    lines.extend(["## Runner Actor Plans", ""])
    for actor in party["runner_actor_plans"]:
        lines.append(
            "- "
            + ", ".join(
                (
                    f"actor_id={_md(actor.get('actor_id'))}",
                    f"display_name={_md(actor.get('display_name'))}",
                    f"role={_md(actor.get('role'))}",
                    f"order={_md(actor.get('order'))}",
                    f"model_profile={_md(actor.get('model_profile'))}",
                )
            )
        )
    lines.append("")
    return "\n".join(lines)


def _stdout_summary(payload: JsonObject) -> JsonObject:
    return {
        "ok": payload["ok"],
        "mode": payload["mode"],
        "scenario_id": payload["scenario"]["log_metadata"]["scenario_id"],
        "party_id": payload["party"]["log_metadata"]["party_id"],
        "count": payload["party"]["log_metadata"]["count"],
        "fingerprints": payload["fingerprints"],
        "boundaries": payload["boundaries"],
    }


def _md(value: Any) -> str:
    if value is None:
        return ""
    return html_escape(str(value), quote=True)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _error_payload(
    *,
    code: str,
    message: str,
    field: str | None,
) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
    }


if __name__ == "__main__":
    raise SystemExit(main())
