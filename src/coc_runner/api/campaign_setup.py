"""Turn the new-campaign form into a session start request."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from coc_runner.api.setup_scenarios import find_setup_scenario
from coc_runner.api.web_campaign_settings import CAMPAIGN_FORM_FIELDS
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.campaign_settings import CampaignSettings
from coc_runner.api.web_forms import normalize_form_text
from coc_runner.api.web_problems import field_message
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.domain.models import ScenarioScaffold, SessionStartRequest
from coc_runner.error_details import build_structured_error_detail
from knowledge.schemas import KnowledgeSourceKind


PLAYTEST_CHARACTER_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第三章（PDF p23-28 / 印刷页15-20）"
)
PLAYTEST_CHARACTER_TEMPLATE_REFERENCE = "COC七版规则空白卡.xlsx"


def setup_investigator_profiles() -> list[dict[str, Any]]:
    """Return original quick-start profiles; these are presets, not a point calculator."""

    return [
        {
            "profile_id": "field_investigator",
            "label": "现场调查员",
            "occupation": "现场调查员",
            "age": 30,
            "summary": "擅长搜索现场、听取动静与应对突发危险。",
            "kit": ["手电筒", "笔记本和铅笔", "旧照相机"],
            "credit_rating_range": {
                "minimum": 9,
                "maximum": 30,
                "reference_occupation": "记者 / 私家侦探参考",
            },
            "attributes": {
                "strength": 50,
                "constitution": 55,
                "size": 60,
                "dexterity": 65,
                "appearance": 45,
                "intelligence": 70,
                "power": 60,
                "education": 75,
            },
            "skills": {
                "图书馆使用": 70,
                "侦查": 70,
                "聆听": 60,
                "心理学": 50,
                "话术": 50,
                "闪避": 50,
                "格斗（斗殴）": 45,
                "急救": 40,
                "信用评级": 20,
            },
            "weapons": [
                {
                    "weapon_id": "quickstart-32-revolver",
                    "name": ".32 左轮手枪",
                    "skill_name": "射击（手枪）",
                    "card_skill_value": 20,
                    "damage_expression": "1d8",
                    "base_range_yards": 15,
                    "impaling": True,
                    "attacks_per_round": "1(3)",
                    "magazine_capacity": 6,
                    "malfunction_threshold": 100,
                    "starting_reserve_ammo": 6,
                    "source_anchor": "COC七版规则空白卡.xlsx 武器列表 .32左轮手枪",
                }
            ],
        },
        {
            "profile_id": "archive_researcher",
            "label": "档案研究员",
            "occupation": "档案研究员",
            "age": 36,
            "summary": "擅长文献、历史与证言交叉比对。",
            "kit": ["放大镜", "一叠索引卡和钢笔", "图书馆借书证"],
            "credit_rating_range": {
                "minimum": 20,
                "maximum": 70,
                "reference_occupation": "教授参考",
            },
            "attributes": {
                "strength": 40,
                "constitution": 50,
                "size": 55,
                "dexterity": 50,
                "appearance": 45,
                "intelligence": 80,
                "power": 60,
                "education": 80,
            },
            "skills": {
                "图书馆使用": 70,
                "历史": 70,
                "心理学": 60,
                "侦查": 55,
                "母语": 80,
                "说服": 45,
                "神秘学": 40,
                "信用评级": 30,
            },
        },
        {
            "profile_id": "field_medic",
            "label": "急救医师",
            "occupation": "急救医师",
            "age": 34,
            "summary": "擅长稳定伤势、医学判断与照护同伴。",
            "kit": ["急救包", "听诊器", "小手电"],
            "credit_rating_range": {
                "minimum": 30,
                "maximum": 80,
                "reference_occupation": "医生参考",
            },
            "attributes": {
                "strength": 45,
                "constitution": 60,
                "size": 55,
                "dexterity": 65,
                "appearance": 55,
                "intelligence": 70,
                "power": 65,
                "education": 80,
            },
            "skills": {
                "图书馆使用": 70,
                "急救": 80,
                "医学": 75,
                "心理学": 55,
                "侦查": 50,
                "聆听": 50,
                "说服": 45,
                "科学（生物学）": 40,
                "信用评级": 40,
            },
        },
        {
            "profile_id": "mechanic_driver",
            "label": "机械技师",
            "occupation": "机械技师",
            "age": 31,
            "summary": "擅长机械、电气、驾驶与危险环境行动。",
            "kit": ["工具箱", "手电筒", "一卷麻绳"],
            "credit_rating_range": {
                "minimum": 30,
                "maximum": 60,
                "reference_occupation": "工程师参考",
            },
            "attributes": {
                "strength": 65,
                "constitution": 65,
                "size": 60,
                "dexterity": 65,
                "appearance": 40,
                "intelligence": 65,
                "power": 50,
                "education": 60,
            },
            "skills": {
                "图书馆使用": 70,
                "机械维修": 75,
                "电气维修": 60,
                "驾驶（汽车）": 65,
                "侦查": 55,
                "聆听": 50,
                "格斗（斗殴）": 45,
                "攀爬": 45,
                "信用评级": 30,
            },
        },
    ]


def _get_playtest_investigator_profile(profile_id: str) -> dict[str, Any] | None:
    return next(
        (
            profile
            for profile in setup_investigator_profiles()
            if profile["profile_id"] == profile_id
        ),
        None,
    )


def _default_profile_ids() -> list[str]:
    return [
        "field_investigator",
        "archive_researcher",
        "field_medic",
        "mechanic_driver",
    ]


def list_imported_character_options(
    knowledge_service: KnowledgeService,
) -> list[dict[str, Any]]:
    """Expose only public-safe card metadata needed by the setup selector."""

    options: list[dict[str, Any]] = []
    for source in knowledge_service.list_sources():
        if source.source_kind != KnowledgeSourceKind.CHARACTER_SHEET:
            continue
        if source.source_metadata.get("card_category") == "owned_npc":
            continue
        extraction = source.character_sheet_extraction
        if extraction is None:
            continue
        review = source.character_sheet_review
        options.append(
            {
                "source_id": source.source_id,
                "investigator_name": extraction.investigator_name,
                "occupation": extraction.occupation or "未标注职业",
                "skill_count": len(extraction.skills),
                "manual_review_required": bool(
                    review is not None and review.manual_review_required
                ),
            }
        )
    return sorted(
        options,
        key=lambda item: (
            str(item["investigator_name"]),
            str(item["source_id"]),
        ),
    )


def default_setup_form_values() -> dict[str, Any]:
    return {
        "start_request_id": "",
        "keeper_name": "",
        "playtest_group": "",
        "scenario_template": "whispering_guesthouse",
        "investigator_names": ["", "", "", ""],
        "investigator_luck": ["50", "50", "50", "50"],
        "investigator_profiles": _default_profile_ids(),
        "investigator_source_ids": ["", "", "", ""],
        "investigator_inventory": ["", "", "", ""],
        "investigator_weapon_profiles": ["", "", "", ""],
        "starting_inventory_confirmed": "",
        "ai_keeper": False,
        "ai_seats": [],
    }


def normalize_setup_form_values(form: dict[str, str]) -> dict[str, Any]:
    values = default_setup_form_values()
    values["start_request_id"] = form.get("start_request_id", "")
    values["keeper_name"] = form.get("keeper_name", "")
    values["playtest_group"] = form.get("playtest_group", "")
    # A legacy request with no settings remains unconfigured, never guessed.
    for key in CAMPAIGN_FORM_FIELDS:
        if key in form:
            values[key] = form[key]
    values["scenario_template"] = form.get(
        "scenario_template",
        values["scenario_template"],
    )
    values["investigator_names"] = [
        form.get(f"investigator_{index}_name", "")
        for index in range(1, 5)
    ]
    values["investigator_luck"] = [
        form.get(f"investigator_{index}_luck", "50")
        for index in range(1, 5)
    ]
    default_profiles = _default_profile_ids()
    values["investigator_profiles"] = [
        form.get(f"investigator_{index}_profile", default_profiles[index - 1])
        for index in range(1, 5)
    ]
    values["investigator_source_ids"] = [
        form.get(f"investigator_{index}_source_id", "")
        for index in range(1, 5)
    ]
    values["investigator_inventory"] = [
        form.get(f"investigator_{index}_inventory", "") for index in range(1, 5)
    ]
    values["investigator_weapon_profiles"] = [
        form.get(f"investigator_{index}_weapon_profile", "") for index in range(1, 5)
    ]
    values["too_many_investigators"] = any(
        value.strip() for key, value in form.items() if key.startswith("investigator_5_"))
    values["starting_inventory_confirmed"] = form.get("starting_inventory_confirmed", "")
    values["ai_keeper"] = form.get("ai_keeper") == "yes"
    values["ai_seats"] = [str(index) for index in range(1, 5) if form.get(f"ai_seat_{index}") == "yes"]
    return values


def _setup_error_detail(
    *,
    message: str,
    scenario_template: str | None = None,
) -> dict[str, Any]:
    detail_kwargs: dict[str, Any] = {}
    if scenario_template:
        detail_kwargs["scenario_template"] = scenario_template
    return build_structured_error_detail(
        code="playtest_session_setup_invalid",
        message=message,
        scope="playtest_session_setup",
        **detail_kwargs,
    )


def build_setup_character(
    name: str,
    *,
    starting_luck: int = 50,
    profile_id: str = "field_investigator",
    include_preset_weapons: bool = False,
) -> dict[str, Any]:
    profile = _get_playtest_investigator_profile(profile_id)
    if profile is None:
        raise ValueError(
            _setup_error_detail(
                message=f"没有这个人物定位 {profile_id}。",
            )
        )
    return {
        "name": name,
        "occupation": profile["occupation"],
        "age": profile["age"],
        "language_preference": "zh-CN",
        "attributes": dict(profile["attributes"]),
        "skills": dict(profile["skills"]),
        "weapons": [dict(weapon) for weapon in profile.get("weapons", [])] if include_preset_weapons else [],
        "starting_luck": starting_luck,
        "notes": (
            f"本地快速人物卡预设：{profile['label']}。"
            f"规则参考：{PLAYTEST_CHARACTER_RULE_REFERENCE}；"
            f"完整卡模板：{PLAYTEST_CHARACTER_TEMPLATE_REFERENCE}。"
            f"信用评级 {profile['skills']['信用评级']}，"
            f"职业范围 {profile['credit_rating_range']['minimum']}–"
            f"{profile['credit_rating_range']['maximum']}（"
            f"{profile['credit_rating_range']['reference_occupation']}）。"
        ),
    }


def build_setup_request(
    form_values: dict[str, Any], *, scenario: ScenarioScaffold | None = None,
) -> SessionStartRequest:
    if form_values.get("too_many_investigators"):
        raise ValueError(_setup_error_detail(message="一桌最多四位调查员。"))
    campaign_settings = None
    if any(key in form_values for key in CAMPAIGN_FORM_FIELDS):
        if ("confirmed_investigation_rule" in form_values
                and form_values["confirmed_investigation_rule"] != InvestigationRule.WIDE):
            raise ValueError(_setup_error_detail(message="请重新选检定的约定。"))
        if (form_values.get("campaign_settings_version") != "1"
                or not form_values.get("campaign_era")
                or not form_values.get("financial_reference")
                or form_values.get("campaign_era_review_confirmed") != "true"):
            raise ValueError(_setup_error_detail(
                message="请选故事时代，再勾选主持人已经看过。",
            ))
        campaign_settings = CampaignSettings.model_validate({
            "era": form_values["campaign_era"],
            "financial_reference": form_values["financial_reference"],
            "keeper_review_confirmed": True,
            "confirmed_investigation_rule": form_values.get("confirmed_investigation_rule", InvestigationRule.STANDARD),
        })
    scenario_template = str(form_values.get("scenario_template") or "whispering_guesthouse")
    chosen = find_setup_scenario(scenario_template)
    if chosen is None and scenario is None:
        raise ValueError(
            _setup_error_detail(
                message="没有找到这个剧本，请重新选。",
                scenario_template=scenario_template,
            )
        )
    investigator_names = [
        normalize_form_text(str(value))
        for value in form_values.get("investigator_names") or []
    ]
    raw_luck_values = list(form_values.get("investigator_luck") or [])
    raw_profile_values = list(
        form_values.get("investigator_profiles")
        or _default_profile_ids()
    )
    raw_source_values = list(form_values.get("investigator_source_ids") or [])
    raw_inventory_values = list(form_values.get("investigator_inventory") or [])
    raw_weapon_values = list(form_values.get("investigator_weapon_profiles") or [])
    investigator_rows: list[tuple[str, int, str, str, list[str], bool]] = []
    selected_source_ids: set[str] = set()
    for index in range(4):
        name = investigator_names[index] if index < len(investigator_names) else ""
        source_id = normalize_form_text(
            str(raw_source_values[index] if index < len(raw_source_values) else "")
        ) or ""
        inventory = [line.strip() for line in str(
            raw_inventory_values[index] if index < len(raw_inventory_values) else ""
        ).splitlines() if line.strip()]
        weapon_profile = normalize_form_text(str(
            raw_weapon_values[index] if index < len(raw_weapon_values) else ""
        )) or ""
        if not name and not source_id:
            if inventory or weapon_profile:
                raise ValueError(_setup_error_detail(
                    message=f"第 {index + 1} 位调查员没有名字，不能只填物品或武器。",
                ))
            continue
        profile_id = normalize_form_text(
            str(
                raw_profile_values[index]
                if index < len(raw_profile_values)
                else _default_profile_ids()[index]
            )
        ) or _default_profile_ids()[index]
        if _get_playtest_investigator_profile(profile_id) is None:
            raise ValueError(
                _setup_error_detail(
                    message=f"请重新选第 {index + 1} 位调查员擅长什么。",
                    scenario_template=scenario_template,
                )
            )
        if weapon_profile and (
            source_id or weapon_profile != profile_id
            or not (_get_playtest_investigator_profile(profile_id) or {}).get("weapons")
        ):
            raise ValueError(_setup_error_detail(
                message=f"第 {index + 1} 位调查员不能带这件武器，请重新选。",
                scenario_template=scenario_template,
            ))
        if source_id:
            if source_id in selected_source_ids:
                raise ValueError(
                    _setup_error_detail(
                        message="同一张人物卡只能给一位调查员用。",
                        scenario_template=scenario_template,
                    )
                )
            selected_source_ids.add(source_id)
        raw_luck = str(raw_luck_values[index] if index < len(raw_luck_values) else "50")
        try:
            starting_luck = int(raw_luck)
        except ValueError as exc:
            raise ValueError(
                _setup_error_detail(
                    message=f"第 {index + 1} 位调查员的幸运要填 0 到 99 的整数。",
                    scenario_template=scenario_template,
                )
            ) from exc
        if not 0 <= starting_luck <= 99:
            raise ValueError(
                _setup_error_detail(
                    message=f"第 {index + 1} 位调查员的幸运要填 0 到 99 的整数。",
                    scenario_template=scenario_template,
                )
            )
        investigator_rows.append(
            (
                name or f"待导入调查员 {index + 1}",
                starting_luck,
                profile_id,
                source_id,
                inventory,
                bool(weapon_profile),
            )
        )
    if not investigator_rows:
        raise ValueError(
            _setup_error_detail(
                message="至少要有 1 位调查员，请写上名字。",
                scenario_template=scenario_template,
            )
        )
    participants: list[dict[str, Any]] = []
    for index, (name, starting_luck, profile_id, source_id, inventory, include_weapons) in enumerate(
        investigator_rows,
        start=1,
    ):
        actor_id = f"investigator-{index}"
        character = build_setup_character(
            name, starting_luck=starting_luck, profile_id=profile_id,
            include_preset_weapons=include_weapons,
        )
        for weapon in character["weapons"]:
            weapon["weapon_id"] = f'{weapon["weapon_id"]}-{actor_id}'
        participant: dict[str, Any] = {
            "actor_id": actor_id,
            "display_name": name,
            "kind": "human",
            "character": character,
        }
        if source_id:
            participant["imported_character_source_id"] = source_id
        elif not inventory and not include_weapons:
            # A stand-in card brings a few everyday things; they go when the player's own card arrives.
            participant |= {"provisional_setup_card": True, "starting_inventory_confirmed": True,
                            "starting_inventory": list((_get_playtest_investigator_profile(profile_id) or {})["kit"])}
        if inventory:
            participant["starting_inventory"] = inventory
            participant["starting_inventory_confirmed"] = (
                form_values.get("starting_inventory_confirmed") == "true"
            )
        participants.append(participant)
    start_request_id = normalize_form_text(
        str(form_values.get("start_request_id") or "")
    )
    if start_request_id and (
        len(start_request_id) != 32
        or any(character not in "0123456789abcdef" for character in start_request_id)
    ):
        raise ValueError(
            _setup_error_detail(
                message="开团页面过期了，请重新打开再试。",
                scenario_template=scenario_template,
            )
        )
    payload = {
        "session_id": (
            f"session-web-{start_request_id}" if start_request_id else None
        ),
        "keeper_name": str(form_values.get("keeper_name") or ""),
        "playtest_group": normalize_form_text(
            str(form_values.get("playtest_group") or "")
        ),
        "scenario": scenario if scenario is not None else chosen.build(start_request_id or uuid4().hex),
        "participants": participants,
        "campaign_settings": campaign_settings,
    }
    try:
        return SessionStartRequest.model_validate(payload)
    except ValidationError as exc:
        messages: list[str] = []
        for error in exc.errors(include_input=False, include_url=False):
            message = field_message(error)
            if "starting_inventory" in error["loc"] and error["type"] == "too_long":
                message = "开局物品最多 60 项，请合并同类物品的数量。"
            if message not in messages:
                messages.append(message)
        raise ValueError(_setup_error_detail(
            message="请检查开场配置：" + "；".join(messages),
            scenario_template=scenario_template,
        )) from exc
