from __future__ import annotations

from html import escape
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.session_role_start import prepare_session_role_start
from coc_runner.api.web_campaign_settings import CAMPAIGN_FORM_FIELDS, render_campaign_settings_form
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.campaign_settings import CampaignSettings
from coc_runner.api.routes.playtest_shared import (
    _normalize_form_text,
    _read_form_payload,
    _render_detail,
    _render_knowledge_index_link,
    _render_playtest_exception,
    _render_session_index_link,
    _render_shell,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.scenario_examples import (
    blackout_clinic_payload,
    fog_harbor_bells_payload,
    midnight_archive_payload,
    whispering_guesthouse_payload,
)
from coc_runner.domain.models import ScenarioScaffold, SessionStartRequest
from coc_runner.error_details import build_structured_error_detail
from knowledge.schemas import KnowledgeSourceKind


router = APIRouter()


PLAYTEST_CHARACTER_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第三章（PDF p23-28 / 印刷页15-20）"
)
PLAYTEST_CHARACTER_TEMPLATE_REFERENCE = "COC七版规则空白卡.xlsx"


def _playtest_investigator_profiles() -> list[dict[str, Any]]:
    """Return original quick-start profiles; these are presets, not a point calculator."""

    return [
        {
            "profile_id": "field_investigator",
            "label": "现场调查员",
            "occupation": "现场调查员",
            "age": 30,
            "summary": "擅长搜索现场、听取动静与应对突发危险。",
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
            "summary": "擅长文献、历史与证言交叉核对。",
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
            for profile in _playtest_investigator_profiles()
            if profile["profile_id"] == profile_id
        ),
        None,
    )


def _default_playtest_investigator_profile_ids() -> list[str]:
    return [
        "field_investigator",
        "archive_researcher",
        "field_medic",
        "mechanic_driver",
    ]


def _list_playtest_imported_character_options(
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


def _playtest_scenario_templates() -> list[dict[str, Any]]:
    return [
        {
            "template_id": "fog_harbor_bells",
            "title": "雾港钟声",
            "summary": "退潮钟声、失踪守夜人与三名证人的矛盾，把码头、旅店和旧钟楼连成一场可连续推进的调查。",
            "experience_hint": "推荐的受监督游玩循环",
            "recommended_party": "推荐 1-4 名调查员",
            "builder": fog_harbor_bells_payload,
        },
        {
            "template_id": "whispering_guesthouse",
            "title": "雾港旅店的低语",
            "summary": "沿旧图纸、搬运副联与传声管的回应追查低语；可以在后院联络，不必潜入账房或强拆地窖，由 Keeper 确认处置与结局。",
            "experience_hint": "四场景旅店调查 · 双路径联络 · 三种结局",
            "recommended_party": "推荐 1-4 名调查员",
            "builder": whispering_guesthouse_payload,
        },
        {
            "template_id": "midnight_archive",
            "title": "雨夜档案馆",
            "summary": "在阅览室、地下楼梯、保管间与后院核对夜间借阅、卷宗副本和设备来源；不必下楼，也能保全证据并由 Keeper 确认结案。",
            "experience_hint": "四场景文书调查 · 双路径核验 · 三种结局",
            "recommended_party": "推荐 1-4 名调查员",
            "builder": midnight_archive_payload,
        },
        {
            "template_id": "blackout_clinic",
            "title": "停电诊所",
            "summary": "沿封箱、设备维修单与交接副联核对停电夜的移柜疑点；不必打开患者病历，也能保全证据并由 Keeper 确认结案。",
            "experience_hint": "四场景诊所调查 · 双路径核验 · 三种结局",
            "recommended_party": "推荐 1-4 名调查员",
            "builder": blackout_clinic_payload,
        },
    ]


def _get_playtest_scenario_template(template_id: str) -> dict[str, Any] | None:
    for template in _playtest_scenario_templates():
        if template["template_id"] == template_id:
            return template
    return None


def _default_playtest_setup_form_values() -> dict[str, Any]:
    return {
        "start_request_id": "",
        "keeper_name": "",
        "playtest_group": "",
        "scenario_template": "whispering_guesthouse",
        "investigator_names": ["", "", "", ""],
        "investigator_luck": ["50", "50", "50", "50"],
        "investigator_profiles": _default_playtest_investigator_profile_ids(),
        "investigator_source_ids": ["", "", "", ""],
        "investigator_inventory": ["", "", "", ""],
        "investigator_weapon_profiles": ["", "", "", ""],
        "starting_inventory_confirmed": "",
    }


def _normalize_playtest_setup_form_values(form: dict[str, str]) -> dict[str, Any]:
    values = _default_playtest_setup_form_values()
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
    default_profiles = _default_playtest_investigator_profile_ids()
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
    values["starting_inventory_confirmed"] = form.get("starting_inventory_confirmed", "")
    return values


def _render_starting_inventory_input(
    index: int, values: dict[str, Any], *, prefix: Literal["investigator", "replacement"] = "investigator",
) -> str:
    inventories = values.get(f"{prefix}_inventory") or ["", "", "", ""]
    value = str(inventories[index - 1] if index <= len(inventories) else "")
    label = "入团随身物品" if prefix == "replacement" else "开局随身物品"
    return f"""
      <label>{label}（快速人物卡，可选）
        <textarea name="{prefix}_{index}_inventory" rows="3" maxlength="7320"
          placeholder="手电&#10;记录本">{escape(value)}</textarea>
      </label>
      <p class="helper">每行一项，数量写在同一项中；留空不发放默认装备。最多 60 项，每项 120 字；填写后须由 Keeper 在下方确认。
      导入卡请在原人物卡中复核装备，这里留空。</p>
    """


def _render_starting_inventory_confirmation(
    values: dict[str, Any], *, prefix: Literal["investigator", "replacement"] = "investigator",
) -> str:
    field = "replacement_inventory_confirmed" if prefix == "replacement" else "starting_inventory_confirmed"
    label = "新调查员入团物品" if prefix == "replacement" else "开局物品"
    checked = ' checked' if values.get(field) == "true" else ""
    return f"""
      <label class="checkbox-row"><input type="checkbox" name="{field}"
        value="true"{checked} /> Keeper 已核对以上{label}的归属、时代和取得依据；
        仅登记物品，不代替购买、武器或规则数值确认。</label>
    """


def _render_starting_weapon_input(
    index: int, values: dict[str, Any], *, prefix: Literal["investigator", "replacement"] = "investigator",
) -> str:
    selections = values.get(f"{prefix}_weapon_profiles") or []
    selected = str(selections[index - 1] if index <= len(selections) else "")
    options = ['<option value="">不携带预设武器（默认）</option>']
    for profile in _playtest_investigator_profiles():
        weapons = profile.get("weapons") or []
        if not weapons:
            continue
        loadout = "；".join(
            f'{weapon["name"]} · 装填 {weapon["magazine_capacity"]} · 备用 {weapon["starting_reserve_ammo"]}'
            for weapon in weapons
        )
        checked = " selected" if selected == profile["profile_id"] else ""
        options.append(
            f'<option value="{escape(str(profile["profile_id"]), quote=True)}"{checked}>'
            f'{escape(str(profile["label"]))}：{escape(loadout)}</option>'
        )
    return (
        '<label>可选武器（快速人物卡）'
        f'<select name="{prefix}_{index}_weapon_profile">{"".join(options)}</select></label>'
        '<p class="helper">默认不发放武器或弹药。选择预设武器表示 Keeper 已核对时代、取得依据与上述初始弹药，'
        '且必须匹配所选人物定位。导入卡使用原卡武器，请勿叠加预设；随身物品中的文字不会自动变成可用武器。</p>'
    )


def _build_playtest_setup_error_detail(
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


def _build_playtest_setup_character(
    name: str,
    *,
    starting_luck: int = 50,
    profile_id: str = "field_investigator",
    include_preset_weapons: bool = False,
) -> dict[str, Any]:
    profile = _get_playtest_investigator_profile(profile_id)
    if profile is None:
        raise ValueError(
            _build_playtest_setup_error_detail(
                message=f"未知的快速人物卡预设 {profile_id}。",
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


def _build_playtest_setup_request(
    form_values: dict[str, Any], *, scenario: ScenarioScaffold | None = None,
) -> SessionStartRequest:
    campaign_settings = None
    if any(key in form_values for key in CAMPAIGN_FORM_FIELDS):
        if ("confirmed_investigation_rule" in form_values
                and form_values["confirmed_investigation_rule"] != InvestigationRule.WIDE):
            raise ValueError(_build_playtest_setup_error_detail(message="请重新核对本团的调查检定约定。"))
        if (form_values.get("campaign_settings_version") != "1"
                or not form_values.get("campaign_era")
                or not form_values.get("financial_reference")
                or form_values.get("campaign_era_review_confirmed") != "true"):
            raise ValueError(_build_playtest_setup_error_detail(
                message="请选择故事时代与财务参考表，并由 Keeper 确认场景、职业、装备和知识背景已适配。",
            ))
        campaign_settings = CampaignSettings.model_validate({
            "era": form_values["campaign_era"],
            "financial_reference": form_values["financial_reference"],
            "keeper_review_confirmed": True,
            "confirmed_investigation_rule": form_values.get("confirmed_investigation_rule", InvestigationRule.STANDARD),
        })
    scenario_template = str(form_values.get("scenario_template") or "whispering_guesthouse")
    template = _get_playtest_scenario_template(scenario_template)
    if template is None:
        raise ValueError(
            _build_playtest_setup_error_detail(
                message=f"未找到会话模板 {scenario_template}",
                scenario_template=scenario_template,
            )
        )
    investigator_names = [
        _normalize_form_text(str(value))
        for value in form_values.get("investigator_names") or []
    ]
    raw_luck_values = list(form_values.get("investigator_luck") or [])
    raw_profile_values = list(
        form_values.get("investigator_profiles")
        or _default_playtest_investigator_profile_ids()
    )
    raw_source_values = list(form_values.get("investigator_source_ids") or [])
    raw_inventory_values = list(form_values.get("investigator_inventory") or [])
    raw_weapon_values = list(form_values.get("investigator_weapon_profiles") or [])
    investigator_rows: list[tuple[str, int, str, str, list[str], bool]] = []
    selected_source_ids: set[str] = set()
    for index in range(4):
        name = investigator_names[index] if index < len(investigator_names) else ""
        source_id = _normalize_form_text(
            str(raw_source_values[index] if index < len(raw_source_values) else "")
        ) or ""
        inventory = [line.strip() for line in str(
            raw_inventory_values[index] if index < len(raw_inventory_values) else ""
        ).splitlines() if line.strip()]
        weapon_profile = _normalize_form_text(str(
            raw_weapon_values[index] if index < len(raw_weapon_values) else ""
        )) or ""
        if not name and not source_id:
            if inventory or weapon_profile:
                raise ValueError(_build_playtest_setup_error_detail(
                    message=f"调查员 {index + 1} 的席位为空，不能为此席位登记开局物品或武器。",
                ))
            continue
        profile_id = _normalize_form_text(
            str(
                raw_profile_values[index]
                if index < len(raw_profile_values)
                else _default_playtest_investigator_profile_ids()[index]
            )
        ) or _default_playtest_investigator_profile_ids()[index]
        if _get_playtest_investigator_profile(profile_id) is None:
            raise ValueError(
                _build_playtest_setup_error_detail(
                    message=f"调查员 {index + 1} 使用了未知的快速人物卡预设 {profile_id}。",
                    scenario_template=scenario_template,
                )
            )
        if weapon_profile and (
            source_id or weapon_profile != profile_id
            or not (_get_playtest_investigator_profile(profile_id) or {}).get("weapons")
        ):
            raise ValueError(_build_playtest_setup_error_detail(
                message=f"调查员 {index + 1} 的预设武器须匹配快速人物定位，且不能叠加到导入卡。请重新核对武器选择。",
                scenario_template=scenario_template,
            ))
        if source_id:
            if source_id in selected_source_ids:
                raise ValueError(
                    _build_playtest_setup_error_detail(
                        message=f"人物卡来源 {source_id} 不能分配给多名调查员。",
                        scenario_template=scenario_template,
                    )
                )
            selected_source_ids.add(source_id)
        raw_luck = str(raw_luck_values[index] if index < len(raw_luck_values) else "50")
        try:
            starting_luck = int(raw_luck)
        except ValueError as exc:
            raise ValueError(
                _build_playtest_setup_error_detail(
                    message=f"调查员 {index + 1} 的初始幸运必须是 0 到 99 的整数。",
                    scenario_template=scenario_template,
                )
            ) from exc
        if not 0 <= starting_luck <= 99:
            raise ValueError(
                _build_playtest_setup_error_detail(
                    message=f"调查员 {index + 1} 的初始幸运必须是 0 到 99 的整数。",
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
            _build_playtest_setup_error_detail(
                message="至少需要填写 1 名调查员。",
                scenario_template=scenario_template,
            )
        )
    participants: list[dict[str, Any]] = []
    for index, (name, starting_luck, profile_id, source_id, inventory, include_weapons) in enumerate(
        investigator_rows,
        start=1,
    ):
        actor_id = f"investigator-{index}"
        character = _build_playtest_setup_character(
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
            participant["provisional_setup_card"] = True
        if inventory:
            participant["starting_inventory"] = inventory
            participant["starting_inventory_confirmed"] = (
                form_values.get("starting_inventory_confirmed") == "true"
            )
        participants.append(participant)
    start_request_id = _normalize_form_text(
        str(form_values.get("start_request_id") or "")
    )
    if start_request_id and (
        len(start_request_id) != 32
        or any(character not in "0123456789abcdef" for character in start_request_id)
    ):
        raise ValueError(
            _build_playtest_setup_error_detail(
                message="建局请求标识无效，请刷新 setup 页面后重试。",
                scenario_template=scenario_template,
            )
        )
    payload = {
        "session_id": (
            f"session-web-{start_request_id}" if start_request_id else None
        ),
        "keeper_name": str(form_values.get("keeper_name") or ""),
        "playtest_group": _normalize_form_text(
            str(form_values.get("playtest_group") or "")
        ),
        "scenario": scenario if scenario is not None else template["builder"](),
        "participants": participants,
        "campaign_settings": campaign_settings,
    }
    try:
        return SessionStartRequest.model_validate(payload)
    except ValidationError as exc:
        messages: list[str] = []
        for error in exc.errors(include_input=False, include_url=False):
            message = error["msg"].removeprefix("Value error, ")
            if "starting_inventory" in error["loc"] and error["type"] == "too_long":
                message = "开局物品最多 60 项，请合并同类物品的数量。"
            if message not in messages:
                messages.append(message)
        raise ValueError(_build_playtest_setup_error_detail(
            message="请检查开场配置：" + "；".join(messages),
            scenario_template=scenario_template,
        )) from exc


def _render_playtest_session_create_page(
    *,
    form_values: dict[str, Any] | None = None,
    imported_character_options: list[dict[str, Any]] | None = None,
    detail: dict[str, Any] | str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    values = form_values or _default_playtest_setup_form_values()
    imported_character_options = imported_character_options or []
    selected_template = str(values.get("scenario_template") or "whispering_guesthouse")
    selected_template_meta = _get_playtest_scenario_template(
        selected_template
    ) or _playtest_scenario_templates()[0]
    template_cards = "".join(
        f"""
        <label class="attention-card">
          <input
            type="radio"
            name="scenario_template"
            value="{escape(str(template["template_id"]))}"
            {"checked" if template["template_id"] == selected_template else ""}
          />
          <h3>{escape(str(template["title"]))}</h3>
          <p>{escape(str(template["summary"]))}</p>
          <p class="meta-line">
            {escape(str(template["experience_hint"]))}
            · {escape(str(template["recommended_party"]))}
          </p>
          {
              '<p class="meta-line"><strong>当前选择</strong></p>'
              if template["template_id"] == selected_template
              else ''
          }
        </label>
        """
        for template in _playtest_scenario_templates()
    )
    investigator_names = list(values.get("investigator_names") or ["", "", "", ""])
    investigator_luck = list(values.get("investigator_luck") or ["50", "50", "50", "50"])
    investigator_profiles = list(
        values.get("investigator_profiles")
        or _default_playtest_investigator_profile_ids()
    )
    investigator_source_ids = list(
        values.get("investigator_source_ids") or ["", "", "", ""]
    )
    investigator_inputs = "".join(
        f"""
        <article class="summary-card">
          <h3>调查员 {index}</h3>
          <label>
            姓名（使用导入卡时可留空）
            <input
              type="text"
              name="investigator_{index}_name"
              value="{escape(str(investigator_names[index - 1] or ''))}"
            />
          </label>
          <label>
            快速人物定位
            <select name="investigator_{index}_profile">
              {
                  ''.join(
                      f'<option value="{escape(str(profile["profile_id"]), quote=True)}" '
                      f'{"selected" if profile["profile_id"] == investigator_profiles[index - 1] else ""}>'
                      f'{escape(str(profile["label"]))} · {escape(str(profile["summary"]))}</option>'
                      for profile in _playtest_investigator_profiles()
                  )
              }
            </select>
          </label>
          <label>
            已提取人物卡（可选，优先于快速人物定位）
            <select name="investigator_{index}_source_id">
              <option value="">不使用导入卡</option>
              {
                  ''.join(
                      f'<option value="{escape(str(option["source_id"]), quote=True)}" '
                      f'{"selected" if option["source_id"] == investigator_source_ids[index - 1] else ""}>'
                      f'{escape(str(option["investigator_name"]))} · '
                      f'{escape(str(option["occupation"]))} · '
                      f'{escape(str(option["skill_count"]))} 项技能'
                      f'{" · 待人工复核" if option["manual_review_required"] else ""}'
                      f'</option>'
                      for option in imported_character_options
                  )
              }
            </select>
          </label>
          <label>
            初始幸运（快速人物卡）
            <input
              type="number"
              name="investigator_{index}_luck"
              min="0"
              max="99"
              value="{escape(str(investigator_luck[index - 1] or '50'))}"
            />
          </label>
          {_render_starting_inventory_input(index, values)}
          {_render_starting_weapon_input(index, values)}
        </article>
        """
        for index in range(1, 5)
    )
    body = f"""
      <section class="hero">
        <h1>创建新局</h1>
        <div class="hero-meta">
          <span>复用内置剧本模板创建 session，不提供 scenario 原始 JSON 编辑。</span>
        </div>
        <div class="nav-links">
          {_render_session_index_link()}
          {_render_knowledge_index_link("先看准备资料")}
        </div>
      </section>
      {_render_detail(detail)}
      <section class="panel">
        <h2>最小 setup</h2>
        <form method="post" action="/playtest/sessions/create" data-submit-label="创建中...">
          <label>
            keeper_name
            <input type="text" name="keeper_name" value="{escape(str(values.get('keeper_name') or ''))}" required />
          </label>
          <label>
            playtest_group（可选）
            <input type="text" name="playtest_group" value="{escape(str(values.get('playtest_group') or ''))}" placeholder="例如：旅店线压力测试" />
          </label>
          <p class="help">可用来标识同一轮测试、同一批 session 或同一主题实验。</p>
          {render_campaign_settings_form(values)}
          <fieldset>
            <legend>scenario_template</legend>
            <div class="attention-grid">
              {template_cards}
            </div>
          </fieldset>
          <article class="summary-card">
            <h3>当前选中模板</h3>
            <p><strong>当前选择：{escape(str(selected_template_meta["title"]))}</strong></p>
            <p>{escape(str(selected_template_meta["summary"]))}</p>
            <p class="meta-line">
              {escape(str(selected_template_meta["experience_hint"]))}
              · {escape(str(selected_template_meta["recommended_party"]))}
            </p>
          </article>
          <fieldset>
            <legend>调查员编成（1-4 人）</legend>
            <p class="help">
              快速人物定位依据 {escape(PLAYTEST_CHARACTER_RULE_REFERENCE)} 的属性、职业与技能步骤制作；
              它们是原创开局预设，不是完整点数计算器。完整人物请填写 {escape(PLAYTEST_CHARACTER_TEMPLATE_REFERENCE)}，
              在准备资料页扫描并提取后从下拉框选择。
            </p>
            <p class="help">
              当前有 {escape(str(len(imported_character_options)))} 张已提取调查员卡可选；
              导入卡会覆盖姓名、职业、属性、技能与 Luck，并保留人工复核标记。
            </p>
          <div class="summary-grid">
            {investigator_inputs}
          </div>
          {_render_starting_inventory_confirmation(values)}
          </fieldset>
          <p class="help">至少填写 1 名调查员。创建成功后会直接进入 launcher。</p>
          <button type="submit">创建新局</button>
        </form>
      </section>
    """
    return _render_shell(
        title="创建新局",
        body=body,
        status_code=status_code,
        include_form_script=True,
    )


@router.get("/sessions/create", response_class=HTMLResponse)
async def view_playtest_session_create_page(
    playtest_group: str | None = None,
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    form_values = _default_playtest_setup_form_values()
    normalized_group = _normalize_form_text(playtest_group)
    if normalized_group:
        form_values["playtest_group"] = normalized_group
    return _render_playtest_session_create_page(
        form_values=form_values,
        imported_character_options=_list_playtest_imported_character_options(
            knowledge_service
        ),
    )


@router.post("/sessions/create", response_class=HTMLResponse)
async def create_playtest_session(
    request: Request,
    service: SessionService = Depends(get_session_service),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    form = _normalize_playtest_setup_form_values(await _read_form_payload(request, unique=CAMPAIGN_FORM_FIELDS))
    imported_character_options = _list_playtest_imported_character_options(
        knowledge_service
    )
    try:
        start_request = _build_playtest_setup_request(form)
        start_request, protected = prepare_session_role_start(
            request=request, service=service, start_request=start_request
        )
        response = service.start_session(start_request)
        session_id = response.session_id
        page = RedirectResponse(
            url=f"/playtest/sessions/{session_id}/home",
            status_code=status.HTTP_303_SEE_OTHER,
        )
        return (
            set_session_role_cookie(
                page,
                access=request.app.state.session_role_access,
                request=request,
                session_id=session_id,
                role="keeper",
                secure=request.url.scheme == "https",
            )
            if protected
            else page
        )
    except (ValidationError, LookupError, ValueError) as exc:
        return _render_playtest_exception(
            _render_playtest_session_create_page,
            exc=exc,
            form_values=form,
            imported_character_options=imported_character_options,
        )
