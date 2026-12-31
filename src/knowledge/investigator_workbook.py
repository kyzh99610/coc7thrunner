"""Read an investigator from the CoC 7e workbook most Chinese tables fill in (「人物卡」).

People move rows about between versions of it and write what they like in the
boxes, so details are found by their label, and whatever cannot be used as it
stands is reported instead of refused.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from coc_runner.domain.combat import parse_melee_damage_profile
from coc_runner.domain.dice import compute_damage_bonus_expression
from coc_runner.domain.firearm_profiles import parse_firearm_damage_profile
from coc_runner.domain.models import CharacterMeleeWeaponProfile, CharacterWeaponProfile
from knowledge.schemas import CharacterSheetExtraction, ImportFieldProvenance

WORKBOOK_PROFILE = "coc7th_integrated_workbook_v1"
MAIN_SHEET = "人物卡"
SUMMARY_SHEETS = ("简化卡 骰娘导入", "简化卡")
_ANCHORS = {"B3": "姓名", "S3": "力量", "Y3": "敏捷", "AE3": "意志", "S5": "体质", "F15": "技能名称", "AB15": "技能名称"}
_ATTRIBUTES = {
    "strength": ("U3", "力量"), "dexterity": ("AA3", "敏捷"), "power": ("AG3", "意志"),
    "constitution": ("U5", "体质"), "appearance": ("AA5", "外貌"), "education": ("AG5", "教育"),
    "size": ("U7", "体型"), "intelligence": ("AA7", "智力"),
}
_DERIVED = {
    "hp": "E10", "hp_max": "G10", "san": "N10", "san_max": "P10", "mp": "W10", "mp_max": "Y10",
    "mov": "AF10", "armor": "AN10", "major_wound_threshold": "D12", "luck": "AG7",
}
_IDENTITY = {
    "姓名": "investigator_name", "玩家": "player_name", "时代": "era", "职业序号": "occupation_sequence_id",
    "职业": "occupation", "年龄": "age", "性别": "sex", "住地": "residence", "故乡": "hometown", "国籍": "hometown",
}
# What the workbook calls each part of a background, and what we call it.
_BACKGROUND = (
    (("个人描述", "形象描述"), "描述", "personal_description"),
    (("思想与信念",), "信仰", "ideology_and_beliefs"),
    (("重要之人",), "重要人", "significant_people"),
    (("意义非凡之地",), "重要地", "meaningful_locations"),
    (("宝贵之物",), "宝物", "treasured_possessions"),
    (("特质",), "特质", "traits"),
    (("伤口和疤痕",), "伤疤", "fears_and_weaknesses"),
    (("恐惧症和狂躁症", "恐惧症和躁狂症"), "恐惧", "fears_and_weaknesses"),
)
_SECRET_LABELS = ("难言之隐",)
_SUMMARY_BACKGROUND = {"描述": "C28", "信仰": "C29", "重要人": "C30", "重要地": "C31", "宝物": "C32", "特质": "C33", "伤疤": "C35", "恐惧": "C36"}
_SUMMARY_INVENTORY = [f"{column}{row}" for row in range(22, 27) for column in ("B", "E", "H", "K")]
_EMPTY = {"", "0", "#N/A", "#REF!", "#VALUE!", "#NAME?"}
_NONE_WORDS = {"无", "没有", "无护甲", "—", "——", "-", "/"}
NOTES_LIMIT = 12000


class UnreadableInvestigator(ValueError):
    """The message is written for the person who uploaded the card."""


@dataclass(slots=True)
class XlsxCellSnapshot:
    value: str
    formula: str | None = None


@dataclass(slots=True)
class XlsxSheetSnapshot:
    name: str
    cells: dict[str, XlsxCellSnapshot]
    merged_ranges: list[str]

    def raw(self, reference: str) -> str:
        cell = self.cells.get(reference)
        return "" if cell is None else cell.value.strip()

    def text(self, reference: str) -> str:
        value = self.raw(reference)
        return "" if value in _EMPTY else value

    def line(self, reference: str) -> str:
        """One line without the marks our own lists are written with."""
        return re.sub(r"\s+", " ", self.text(reference)).replace("|", "／").replace("=", "＝")

    def number(self, reference: str) -> int | None:
        value = self.raw(reference)
        return int(value) if re.fullmatch(r"-?[0-9]{1,6}", value) else None


def is_investigator_workbook(main: XlsxSheetSnapshot | None) -> bool:
    return main is not None and all(label in main.raw(cell) for cell, label in _ANCHORS.items())


@dataclass(slots=True)
class _Reading:
    """What was found, where, and what somebody should look at."""

    workbook: str
    notes: list[str] = field(default_factory=list)
    provenance: dict[str, ImportFieldProvenance] = field(default_factory=dict)

    def found(self, name: str, sheet: XlsxSheetSnapshot, anchor: str) -> None:
        self.provenance[name] = ImportFieldProvenance(source_workbook=self.workbook, source_sheet=sheet.name, source_anchor=anchor)

    def capped(self, label: str, written: int, most: int) -> int:
        if written <= most:
            return written
        self.notes.append(f"value_capped:{label}:{written}:{most}")
        return most


def read_investigator_workbook(
    main: XlsxSheetSnapshot, summary: XlsxSheetSnapshot | None, *, character_id: str, workbook_name: str,
) -> CharacterSheetExtraction:
    reading = _Reading(workbook_name)
    identity = _read_identity(main, reading)
    attributes = _read_attributes(main, reading, named="investigator_name" in identity)
    skills = _read_skills(main, reading)
    derived = _read_derived(main, reading, attributes, skills)
    firearms, melee = read_weapons(main, reading, attributes)
    background, secrets = _read_background(main, summary, reading)
    age = identity.pop("age", "")
    for name, anchor in _DERIVED.items():
        if name != "armor" and (cell := main.cells.get(anchor)) is not None and cell.formula is not None and not cell.value.strip():
            reading.notes.append(f"formula_without_cached:{name}:{main.name}!{anchor}")
    return CharacterSheetExtraction(
        character_id=character_id, **identity, age=int(age) if age.isdigit() else None,
        core_stats=attributes, derived_stats=derived, skills=skills, weapons=firearms, melee_weapons=melee,
        starting_inventory=_read_inventory(main, summary, reading),
        background_traits="\n".join(background) or None, secrets=secrets or None,
        campaign_notes=_read_history(main, summary, reading) or None,
        template_profile=WORKBOOK_PROFILE,
        source_metadata={"xlsx_import_mode": "integrated_template", "main_sheet_name": main.name,
                         "summary_sheet_name": summary.name if summary is not None else ""},
        field_provenance=reading.provenance, extraction_confidence=0.95 if not reading.notes else 0.9,
        ambiguous_fields=list(dict.fromkeys(reading.notes)),
    )


def _read_identity(main: XlsxSheetSnapshot, reading: _Reading) -> dict[str, str]:
    found: dict[str, str] = {}
    for row in range(3, 9):
        for label_column, value_column in (("B", "E"), ("J", "M")):
            label = re.split(r"[/：:（(\s]", main.raw(f"{label_column}{row}"))[0]
            name = _IDENTITY.get(label)
            value = main.text(f"{value_column}{row}")
            if name and value and (name not in found or label == "故乡"):
                found[name] = value
                reading.found(name, main, f"{value_column}{row}")
    found.setdefault("era", "1920s")
    return found


def _read_attributes(main: XlsxSheetSnapshot, reading: _Reading, *, named: bool) -> dict[str, int]:
    values = {name: main.number(cell) for name, (cell, _) in _ATTRIBUTES.items()}
    missing = ([] if named else ["姓名"]) + [_ATTRIBUTES[name][1] for name, value in values.items() if not value or value < 0]
    if len(missing) > 8:
        raise UnreadableInvestigator("这张卡还是空白的。填好姓名和八项属性，在 Excel 里保存，再传一次。")
    if missing:
        raise UnreadableInvestigator(f"卡上还没写{'、'.join(missing)}。补好后在 Excel 里保存，再传一次。")
    attributes = {}
    for name, (cell, label) in _ATTRIBUTES.items():
        attributes[name] = reading.capped(label, values[name] or 0, 99)
        reading.found(f"core_stats.{name}", main, cell)
    return attributes


def _read_derived(
    main: XlsxSheetSnapshot, reading: _Reading, attributes: Mapping[str, int], skills: Mapping[str, int],
) -> dict[str, int | str]:
    derived: dict[str, int | str] = {}
    for name, cell in _DERIVED.items():
        value = main.number(cell)
        if name == "armor":
            written = main.text(cell)
            if value is None and written and written not in _NONE_WORDS and "请看" not in written:
                reading.notes.append(f"armor_unread:{written[:60]}")
            value = max(0, value or 0)
        if value is None:
            continue
        derived[name] = value
        reading.found(f"derived_stats.{name}", main, cell)
    # A Keeper may have granted hit points beyond the rule; nothing else goes over its own limit.
    rule = max(1, (attributes["constitution"] + attributes["size"]) // 10)
    derived["hp_max"] = max(rule, min(99, int(derived.get("hp_max") or 0)))
    limits = {
        "hp": ("生命", int(derived["hp_max"])), "mp": ("魔法", max(1, attributes["power"] // 5)),
        "san": ("理智", max(0, 99 - max(0, skills.get("克苏鲁神话", 0)))), "luck": ("幸运", 99), "armor": ("护甲", 99),
    }
    derived.update(mp_max=limits["mp"][1], san_max=limits["san"][1])
    for name, (label, most) in limits.items():
        if name in derived:
            derived[name] = max(0, reading.capped(label, int(derived[name]), most))
    return derived


def _read_skills(main: XlsxSheetSnapshot, reading: _Reading) -> dict[str, int]:
    skills: dict[str, int] = {}
    for row in range(16, 50):
        for base, detail, spent, total in (
            (f"F{row}", f"H{row}", ("L", "N", "P"), f"R{row}"), (f"AB{row}", f"AD{row}", ("AH", "AJ", "AL"), f"AN{row}"),
        ):
            label = main.line(base)
            name = main.line(detail)
            score = main.number(total)
            if not label or score is None:
                continue
            slot = label.endswith(("：", ":", "①", "②", "③", "④", "⑤")) or label == "自定义技能"
            if slot and not name:
                # An unused line of the form is not a question; points without a name are.
                if any((main.number(f"{column}{row}") or 0) > 0 for column in spent):
                    reading.notes.append(f"skill_placeholder:{label.rstrip('：:')}:{score}")
                continue
            name = name or label
            score = reading.capped(name, max(0, score), 100)
            if score >= skills.get(name, 0):
                skills[name] = score
                reading.found(f"skills.{name}", main, f"{base}/{total}")
    return skills


def read_weapons(
    main: XlsxSheetSnapshot, reading: _Reading | None = None, attributes: Mapping[str, int] | None = None,
) -> tuple[list[CharacterWeaponProfile], list[CharacterMeleeWeaponProfile]]:
    reading = reading or _Reading("")
    firearms: list[CharacterWeaponProfile] = []
    melee: list[CharacterMeleeWeaponProfile] = []
    for row in range(54, 60):
        name = main.line(f"B{row}")
        if name == "资产":
            break
        if not name or name in _NONE_WORDS or not main.text(f"M{row}"):
            continue
        anchor = f"{main.name}!B{row}:AJ{row}"
        written = main.text(f"W{row}").replace(" ", "")
        damage, dropped = _plain_damage(written)
        reach = main.raw(f"AA{row}")
        common = {"name": name, "skill_name": main.line(f"M{row}"), "impaling": _pierces(main.raw(f"AC{row}")), "source_anchor": anchor}
        try:
            common["card_skill_value"] = min(100, _positive(main.raw(f"Q{row}")))
            if _is_melee(damage, reach):
                profile = parse_melee_damage_profile(damage)
                melee.append(CharacterMeleeWeaponProfile(
                    weapon_id=f"melee-weapon-sheet-row-{row}", damage_expression=profile.damage_expression,
                    damage_bonus_mode=profile.damage_bonus_mode, **common))
                reading.found(f"melee_weapons.melee-weapon-sheet-row-{row}", main, f"B{row}:AJ{row}")
            else:
                bow = damage.casefold().endswith("db")
                if bow:
                    damage, reach = _thrown(damage, reach, attributes or {})
                shot = parse_firearm_damage_profile(damage_notation=damage, range_notation=reach)
                firearms.append(CharacterWeaponProfile(
                    weapon_id=f"weapon-sheet-row-{row}", damage_expression=shot.damage_expression,
                    base_range_yards=shot.base_range_yards, range_damage_bands=list(shot.range_damage_bands),
                    attacks_per_round=main.text(f"AE{row}") or ("1" if bow else ""),
                    magazine_capacity=1 if bow else _positive(main.raw(f"AG{row}")),
                    malfunction_threshold=100 if bow else _positive(main.raw(f"AJ{row}")), starting_reserve_ammo=0, **common))
                reading.found(f"weapons.weapon-sheet-row-{row}", main, f"B{row}:AJ{row}")
                if bow:
                    reading.notes.append(f"weapon_bonus_counted:{name}:{damage}")
            if dropped:
                reading.notes.append(f"weapon_effect:{name}:{'、'.join(dropped)}")
        except (TypeError, ValueError):
            reading.notes.append(f"weapon_unread:{name}（伤害 {written or '没写'}，射程 {main.raw(f'AA{row}') or '没写'}）")
    return firearms, melee


def _plain_damage(written: str) -> tuple[str, list[str]]:
    """「1D6+腐蚀+D3+DB」 is 1D6+1D3+DB and something the Keeper describes."""
    terms = re.sub(r"半\s*DB", "1/2DB", written, flags=re.IGNORECASE).split("+")
    words = [term for term in terms if re.fullmatch(r"[\u4e00-\u9fff]+", term)]
    kept = [re.sub(r"^[dD](?=\d)", "1D", term) for term in terms if term not in words]
    return ("+".join(kept) if kept else written), words if kept else []


def _thrown(damage: str, reach: str, attributes: Mapping[str, int]) -> tuple[str, str]:
    """Bows and thrown weapons add the arm behind them; here that is this person's own, so it can be written out."""
    strength = attributes["strength"] if "strength" in attributes else 50
    bonus = compute_damage_bonus_expression(strength=strength, size=attributes.get("size", 50))
    base, half, _ = re.match(r"(.+?)\+(1/2)?(DB)$", damage, re.IGNORECASE).groups()  # type: ignore[union-attr]
    if half:
        bonus = {"1d4": "1d2", "1d6": "1d3", "2d6": "1d6", "-2": "-1", "-1": "0"}.get(bonus, "0" if bonus == "0" else "2d6")
    if bonus != "0":
        base += bonus if bonus.startswith("-") else f"+{bonus}"
    by_strength = re.match(r"(?:STR|力量)\s*/\s*(\d+)", reach, re.IGNORECASE)
    return base, str(max(1, strength // int(by_strength[1]))) if by_strength else re.sub(r"\s*(码|yards?)$", "", reach)


def _is_melee(damage: str, reach: str) -> bool:
    reach = re.sub(r"\s+", "", reach).casefold()
    if reach in {"接触", "touch", "0"} or "英尺" in reach or reach.endswith("feet"):
        return True
    return not reach and damage.casefold().endswith(("+db", "+半db", "+1/2db"))


def _positive(value: str) -> int:
    match = re.search(r"\d+", value)
    if match is None or int(match.group()) <= 0:
        raise ValueError("not a positive number")
    return int(match.group())


def _pierces(value: str) -> bool:
    return value.casefold() in {"√", "✓", "是", "yes", "true", "1"}


def _read_background(
    main: XlsxSheetSnapshot, summary: XlsxSheetSnapshot | None, reading: _Reading,
) -> tuple[list[str], str]:
    written = {main.raw(f"W{row}"): main.text(f"AA{row}") for row in range(61, 79) if main.raw(f"W{row}")}
    parts: list[str] = []
    for labels, short, _ in _BACKGROUND:
        value = next((text for label, text in written.items() if text and label.startswith(labels)), "")
        if value:
            reading.found("background_traits", main, "W61:AA77")
        elif summary is not None and (value := summary.text(_SUMMARY_BACKGROUND[short])):
            reading.found("background_traits", summary, "C28:C36")
        if value:
            parts.append(f"{short}：{value}")
    secret = next((text for label, text in written.items() if text and label.startswith(_SECRET_LABELS)), "")
    if secret:
        reading.found("secrets", main, "W61:AA77")
    elif summary is not None and (secret := summary.text("C34")):
        reading.found("secrets", summary, "C34")
    return parts, f"小秘密：{secret}" if secret else ""


def background_sections(text: str | None) -> dict[str, str]:
    """The parts of a background written as 「重要人：…」, by the names our own cards use."""
    sections: dict[str, list[str]] = {}
    current = "personal_description"
    names = {short: section for _, short, section in _BACKGROUND}
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        label, mark, rest = line.partition("：")
        if mark and label in names:
            current, line = names[label], rest
        if line.strip():
            sections.setdefault(current, []).append(line.strip())
    return {name: "\n".join(lines) for name, lines in sections.items()}


def _read_inventory(main: XlsxSheetSnapshot, summary: XlsxSheetSnapshot | None, reading: _Reading) -> list[str]:
    top = next((row for row in range(70, 90) if main.raw(f"F{row}") == "物品名称"), None)
    items: list[str] = []
    if top is not None:
        end = next((row for row in range(top + 1, top + 40) if main.raw(f"B{row}") == "调查员经历"), top + 16)
        items = [main.text(f"{column}{row}") for column in ("F", "N") for row in range(top + 1, end)]
        reading.found("starting_inventory", main, f"F{top + 1}:N{end - 1}")
    if not any(items) and summary is not None:
        items = [summary.text(cell) for cell in _SUMMARY_INVENTORY]
        reading.found("starting_inventory", summary, "B22:K26")
    items = list(dict.fromkeys(re.sub(r"\s+", " ", item)[:200] for item in items if item))
    if not items:
        reading.provenance.pop("starting_inventory", None)
    return items[:60]


def _rows(main: XlsxSheetSnapshot, column: str, title: str, header: str, stop: tuple[str, ...]) -> Iterator[int]:
    """The filled lines under a table's own header, up to the next table."""
    start = next((row for row in range(90, 140) if main.raw(f"{column}{row}").startswith(title)), None)
    if start is None:
        return
    first = next((row for row in range(start, start + 4) if main.raw(f"{column}{row}") == header), None)
    for row in range((first or start) + 1, start + 45):
        if main.raw(f"{column}{row}").startswith(stop):
            return
        yield row


def _read_history(main: XlsxSheetSnapshot, summary: XlsxSheetSnapshot | None, reading: _Reading) -> str:
    """The life story, past modules, encounters, spells and companions: what a long campaign lives on."""
    def line(name: str, *more: str) -> str:
        rest = "，".join(re.sub(r"\s+", " ", text) for text in more if text)
        return f"· {name}" + (f"：{rest}" if rest else "")

    parts: list[str] = []
    story = summary.text("H28") if summary is not None else ""
    if story:
        reading.found("campaign_notes", summary, "H28")  # type: ignore[arg-type]
    else:
        story = next((text for row in range(78, 94) if len(text := main.text(f"W{row}")) > 1), "")
        if story:
            reading.found("campaign_notes", main, "W79")
    if story:
        parts.append(story)
    tables = {
        "经历过的剧本": [line(main.text(f"B{row}"), main.text(f"J{row}"))
                   for row in _rows(main, "B", "调查员经历", "经历模组", ("有故事的", "快速参考")) if main.text(f"B{row}")],
        "接触过的神话": [line(main.text(f"W{row}"), main.text(f"AA{row}"), main.text(f"AK{row}"),
                         f"累计 {main.text(f'AR{row}')}" if main.text(f"AR{row}") else "")
                   for row in _rows(main, "W", "神话相关", "遇到了", ("法术",)) if main.text(f"W{row}")],
        "会的法术": [line(main.text(f"Y{row}"), main.text(f"AC{row}"))
                 for row in _rows(main, "W", "法术一览", "编号", ("调查员伙伴",)) if main.text(f"Y{row}")],
        "同伴": [line(main.text(f"W{row}"), main.text(f"AD{row}"), main.text(f"AL{row}"))
               for row in _rows(main, "W", "调查员伙伴", "姓名", ("恐惧",)) if main.text(f"W{row}")],
    }
    for title, lines in tables.items():
        if lines:
            parts.append(f"{title}：\n" + "\n".join(lines))
    text = "\n\n".join(parts)
    if len(text) > NOTES_LIMIT:
        reading.notes.append("notes_cut")
        text = text[:NOTES_LIMIT - 1] + "…"
    return text
