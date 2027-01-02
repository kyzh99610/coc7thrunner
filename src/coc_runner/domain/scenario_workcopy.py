from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator, model_validator

from coc_runner.domain.campaign_settings import CampaignEra
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.companion_care import CompanionRestRule
from coc_runner.domain.scenario_authoring import normalize_clue_handout
from coc_runner.domain.travel_timing import MAX_TRAVEL_ESTIMATES_TEXT
from coc_runner.domain.what_it_takes import MAX_FIRST_STEPS
from coc_runner.domain.scenario_authoring_limits import (
    INSERT_FIELDS, MAX_AFTERWORDS_TEXT, MAX_MOMENT_LINES,
    MAX_ADDITIONAL_CLUE_SOURCES_TEXT, MAX_CLUE_HANDOUT_LENGTH, MAX_CONTENT_BYTES, MAX_ENDING_OUTCOME_ROUTES_TEXT, MAX_OUTCOME_REFERENCES_TEXT, MAX_PERSONAL_ENDING_GROUP,
    MAX_SCENE_CLUE_ROUTES_TEXT, MAX_TIMED_EVENT_REFERENCES_TEXT, ROW_LIMITS,
)


NPC_COMBAT_FIELDS = (
    "combat_enabled", "strength", "constitution", "size", "dexterity", "fighting_brawl", "dodge",
    "armor_value", "attack_label", "damage_expression", "blows_per_round", "melee_impaling", "firearm_enabled", "firearm_weapon_id",
    "firearm_name", "firearm_skill_name", "firearm_skill_value", "firearm_damage", "firearm_range",
    "firearm_impaling", "firearm_attacks", "firearm_capacity", "firearm_loaded", "firearm_reserve",
    "firearm_malfunction", "firearm_auto_skill_name", "firearm_auto_skill_value", "firearm_source",
)
NPC_COMBAT_LIMITS = {field: 12 for field in NPC_COMBAT_FIELDS} | {
    "attack_label": 80, "damage_expression": 40, "firearm_weapon_id": 120,
    "firearm_name": 120, "firearm_skill_name": 80, "firearm_damage": 122, "firearm_range": 16,
    "firearm_attacks": 20, "firearm_auto_skill_name": 80, "firearm_source": 160,
}
TIMED_BRANCH_FIELDS = ("track_key", "threshold", "below_note", "reached_note")
TIMED_SHARED_FIELDS = tuple("shared_" + name for name in TIMED_BRANCH_FIELDS)
ROW_FIELDS = {
    "scene": ("title", "summary", "objective", "keeper_notes", "entry_policy", "required_clues",
              "alternative_clue_routes", "known_at_start", "moments"),
    "clue": ("title", "text", "core_clue_flag", "primary_scene", "alternate_scene", "primary_method", "alternate_method",
             "additional_sources", "fail_forward", "revisit_scene", "revisit_prompt", "player_handout", *INSERT_FIELDS),
    "npc": ("name", "role", "motive", "boundary", "tells", "initial_scene", "initial_attitude", *NPC_COMBAT_FIELDS),
    "schedule": ("title", "npc", "expected_origin_scene", "target_scene", "game_day", "hour", "minute", "keeper_note"),
    "timed": ("title", "scene", "game_day", "hour", "minute", "keeper_note", "clock_checkpoint", "individual_narration",
              "decision_group", "additional_decision_scenes", "memory_question", *TIMED_BRANCH_FIELDS, *TIMED_SHARED_FIELDS),
    "search": ("title", "npc", "partner", "scene", "clue", "assignment", "skill", "skill_value", "difficulty", "dice_modifier",
               "duration_minutes", "requires_witnessed_promise", "briefing_clue", "briefing_routes",
               "guarded_reply", "ready_reply", "midway_message", "approach_line", "approach_wait_minutes",
               "approach_personal_stance", "approach_requires_kept_pledge", "previous_search", "after_result",
               "earliest_day", "earliest_time", "latest_day", "latest_time", "reply_delay_minutes"),
    "result": ("title", "scene", "keeper_note", "first_steps", "reporter_npc", "deadline_timed_event", "required_clues", "ruled_out_by", "anywhere", "requires_player_declaration",
               "requires_all_player_declarations", "requires_scene_player_declarations", "personal_ending_group"),
    "ending": ("title", "outcome", "recommendation_priority", "epilogue", "personal_afterwords",
               "follow_up", "keeper_notes", "required_clues", "required_timed_events",
               "required_outcomes", "alternative_outcome_routes", "excluded_outcomes",
               "simultaneous_outcomes", "joint_outcome", "joint_successes", "joint_failures"),
    "track": ("title", "maximum", "initial", "keeper_note"),
    "shared": ("title", "maximum", "initial", "keeper_note", "public"),
    "tie": ("title", "motivation", "prior_knowledge", "keeper_note", "track_key", "initial", "repeatable"),
}
# Field names and empty rows take room too, so a full-length story must still fit as a draft.
MAX_WORKCOPY_BYTES = 2 * MAX_CONTENT_BYTES


def workcopy_field_limits() -> dict[str, int]:
    limits = {"title": 120, "hook": 1200, "keeper_truth": 4000,
              "suggested_campaign_era": max(map(len, CampaignEra)), "suggested_opening_time": 5, "suggested_opening_date": 10,
              "suggested_investigation_rule": max(map(len, InvestigationRule)),
              "suggested_companion_rest": max(map(len, CompanionRestRule)),
              "travel_estimates_text": MAX_TRAVEL_ESTIMATES_TEXT}
    field_limits = {"title": 120, "name": 80, "role": 200, "objective": 400,
                    "primary_method": 400, "alternate_method": 400, "motive": 600,
                    "additional_sources": MAX_ADDITIONAL_CLUE_SOURCES_TEXT,
                    "revisit_scene": 2, "revisit_prompt": 240, "moments": MAX_MOMENT_LINES,
                    "player_handout": MAX_CLUE_HANDOUT_LENGTH, **INSERT_FIELDS,
                    "boundary": 600, "tells": 600, "fail_forward": 600, "follow_up": 600,
                    "primary_scene": 2, "alternate_scene": 2, "initial_scene": 2, "initial_attitude": 120,
                    "outcome": 16, "entry_policy": 16, "required_clues": 256, "core_clue_flag": 5, "known_at_start": 5,
                    "required_timed_events": MAX_TIMED_EVENT_REFERENCES_TEXT,
                    "required_outcomes": MAX_OUTCOME_REFERENCES_TEXT,
                    "simultaneous_outcomes": MAX_OUTCOME_REFERENCES_TEXT,
                    "recommendation_priority": len(str(ROW_LIMITS["ending"])),
                    "personal_afterwords": MAX_AFTERWORDS_TEXT,
                    "joint_outcome": len(str(ROW_LIMITS["result"])),
                    "joint_successes": MAX_OUTCOME_REFERENCES_TEXT, "joint_failures": MAX_OUTCOME_REFERENCES_TEXT,
                    "excluded_outcomes": MAX_OUTCOME_REFERENCES_TEXT, "ruled_out_by": MAX_OUTCOME_REFERENCES_TEXT, "anywhere": 5, "first_steps": MAX_FIRST_STEPS,
                    "alternative_outcome_routes": MAX_ENDING_OUTCOME_ROUTES_TEXT,
                    "alternative_clue_routes": MAX_SCENE_CLUE_ROUTES_TEXT,
                    "npc": 2, "reporter_npc": 2, "requires_player_declaration": 5, "requires_all_player_declarations": 5,
                    "requires_scene_player_declarations": 5, "deadline_timed_event": len(str(ROW_LIMITS["timed"])),
                    "personal_ending_group": MAX_PERSONAL_ENDING_GROUP, "decision_group": MAX_PERSONAL_ENDING_GROUP,
                    "memory_question": 240, "additional_decision_scenes": 160,
                    "expected_origin_scene": 2, "target_scene": 2, "game_day": 4,
                    "hour": 2, "minute": 2, "keeper_note": 600, "scene": 5, "clue": 2, "assignment": 600,
                    "skill": 80, "skill_value": 2, "difficulty": 7, "dice_modifier": 2, "duration_minutes": 4,
                    "maximum": 3, "initial": 3, "clock_checkpoint": 5, "individual_narration": 5,
                    "track_key": 1, "threshold": 3, "below_note": 400, "reached_note": 400, "public": 5,
                    "requires_witnessed_promise": 5, "briefing_clue": len(str(ROW_LIMITS["clue"])),
                    "partner": len(str(ROW_LIMITS["npc"])),
                    "briefing_routes": MAX_SCENE_CLUE_ROUTES_TEXT, "guarded_reply": 600, "ready_reply": 600,
                    "midway_message": 400,
                    "approach_line": 600, "approach_wait_minutes": 5, "approach_personal_stance": 120,
                    "approach_requires_kept_pledge": 5,
                    "previous_search": len(str(ROW_LIMITS["search"])), "after_result": 6,
                    "earliest_day": 4, "earliest_time": 5, "latest_day": 4, "latest_time": 5, "reply_delay_minutes": 5}
    field_limits.update(NPC_COMBAT_LIMITS)
    field_limits.update(motivation=400, prior_knowledge=600, repeatable=4)
    field_limits.update({"shared_" + field: field_limits[field] for field in TIMED_BRANCH_FIELDS})
    for kind, fields in ROW_FIELDS.items():
        limits[f"{kind}_order"] = max(64, len(",".join(map(str, range(1, ROW_LIMITS[kind] + 1)))))
        for index in range(1, ROW_LIMITS[kind] + 1):
            for field in fields:
                limits[f"{kind}_{index}_{field}"] = (
                    2000 if kind == "scene" and field == "keeper_notes" else field_limits.get(field, 1200)
                )
    return limits


class ScenarioWorkCopy(BaseModel):
    """Incomplete writing content, deliberately excluding party and session identity."""

    model_config = ConfigDict(extra="forbid")
    format: Literal["coc-scenario-workcopy/v1"] = "coc-scenario-workcopy/v1"
    fields: dict[str, StrictStr]

    @field_validator("fields")
    @classmethod
    def normalize_handout_fields(cls, fields: dict[str, str]) -> dict[str, str]:
        return {key: normalize_clue_handout(value)
                if key == "travel_estimates_text" or key.startswith("clue_") and (
                    key.endswith("_player_handout") or "_insert_" in key and key.endswith("_text"))
                or key.startswith("timed_") and key.endswith(("_below_note", "_reached_note", "_memory_question"))
                else value for key, value in fields.items()}

    @model_validator(mode="after")
    def bounded_content_only(self) -> Self:
        limits = workcopy_field_limits()
        if any(key not in limits or len(value) > limits[key] for key, value in self.fields.items()):
            raise ValueError("草稿里有写得太长的内容，或不是剧本的内容。")
        if (era := self.fields.get("suggested_campaign_era")) and era not in CampaignEra:
            raise ValueError("故事时代读不出来，请重新选。")
        if (rule := self.fields.get("suggested_investigation_rule")) and rule not in InvestigationRule:
            raise ValueError("大成功和大失败的设置读不出来，请重新选。")
        if (rest := self.fields.get("suggested_companion_rest")) and rest not in CompanionRestRule:
            raise ValueError("同伴休息的设置读不出来，请重新选。")
        if len(self.model_dump_json().encode("utf-8")) > MAX_WORKCOPY_BYTES:
            raise ValueError("草稿太长了，请缩短一些。")
        for kind, maximum in ROW_LIMITS.items():
            try:
                order = [int(part.strip()) for part in self.fields.get(f"{kind}_order", "").split(',') if part.strip()]
            except ValueError as exc:
                raise ValueError("草稿的条目顺序读不出来。") from exc
            if len(order) != len(set(order)) or any(not 1 <= key <= maximum for key in order):
                raise ValueError("草稿的条目顺序读不出来。")
        return self


class SavedScenarioWorkCopy(BaseModel):
    draft_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    revision: int = Field(ge=1)
    content: ScenarioWorkCopy
    created_at: datetime
    updated_at: datetime

    @property
    def title(self) -> str:
        return self.content.fields.get("title", "").strip() or "未命名剧本草稿"
