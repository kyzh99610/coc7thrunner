"""A hero from the Excel card many Chinese groups fill in (“dnd5e人物卡模板”). Read only: nothing is ever written back.

Values are found by the words beside them, not by fixed addresses, so small changes between versions of the card do no harm.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from io import BytesIO
from xml.etree import ElementTree as ET

from coc_runner.dnd.cards import known_spell, make_hero, refresh_ac
from coc_runner.dnd.models import LONG_TEXT, Attack, Feature, Hero, Item, Slots, Spell
from coc_runner.dnd.rules import ABILITIES, ARMOR, CALLINGS, DAMAGE_TYPES, PEOPLES, SKILLS, WEAPONS, Refusal, modifier, proficiency, read_amount

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_OTHER_NAMES = {"圣骑士": "圣武士", "盗贼": "游荡者", "诗人": "吟游诗人", "契术师": "邪术师", "半身人（霍比特人）": "半身人"}
_OTHER_SPELLS = {"魔法飞弹": "飞弹术", "法术反制": "反制法术", "次级幻影": "次级幻象", "不谐低语": "嘶声低语"}
_OTHER_DAMAGE = {"暗蚀": "黯蚀", "死灵": "黯蚀", "寒冷": "冷冻", "冰冷": "冷冻", "酸蚀": "强酸", "酸性": "强酸", "毒性": "毒素", "雷电": "闪电", "精神": "心灵"}
_EMPTY = frozenset({"", "-", "x", "X", "×", "╳", "无", ">", "<", "/", "+"})
_TITLES = frozenset({"账本笔记", "次元袋/载具", "次元袋/载具重量", "属性值加成", "属性值提升"})
_ABILITY = {name: key for key, name in ABILITIES.items()}


class Sheet:
    def __init__(self, cells: dict[tuple[int, int], str]) -> None:
        self.cells = cells
        self.last = max((row for row, _ in cells), default=0)

    def at(self, row: int, column: int) -> str:
        return self.cells.get((row, column), "")

    def places(self, label: str) -> Iterator[tuple[int, int]]:
        return (place for place, text in sorted(self.cells.items()) if text == label)

    def beside(self, label: str, *, within: int = 6, nth: int = 1) -> str:
        """The first value to the right of a label, past the little arrows the card draws between them."""
        for row, column in self.places(label):
            found = [text for step in range(1, within + 1) if (text := self.at(row, column + step)) not in {"", ">", "<", "/", "+"}]
            if len(found) >= nth:
                return found[nth - 1]
        return ""

    def number(self, label: str, *, within: int = 6) -> str:
        """The first number to the right of a label. The same word may also stand elsewhere on the card as a value."""
        return next((text for row, column in self.places(label) for step in range(1, within + 1)
                     if re.fullmatch(r"-?\d+(\.\d+)?", text := self.at(row, column + step))), "")

    def under(self, label: str) -> str:
        return next((self.at(row + 1, column) for row, column in self.places(label)), "")


def read_sheets(content: bytes, wanted: tuple[str, ...]) -> dict[str, Sheet]:
    with zipfile.ZipFile(BytesIO(content)) as book:
        names = set(book.namelist())
        shared = [] if "xl/sharedStrings.xml" not in names else [
            "".join(text.text or "" for text in one.iter(f"{_MAIN}t")) for one in ET.fromstring(book.read("xl/sharedStrings.xml")).findall(f"{_MAIN}si")]
        targets = {one.get("Id"): one.get("Target", "") for one in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        sheets = {}
        for one in ET.fromstring(book.read("xl/workbook.xml")).iter(f"{_MAIN}sheet"):
            path = targets.get(one.get(_LINK), "").lstrip("/")
            path = path if path.startswith("xl/") else f"xl/{path}"
            name = one.get("name", "").strip()
            if name in wanted and path in names:
                sheets[name] = Sheet(dict(_cells(ET.fromstring(book.read(path)), shared)))
        return sheets


def _cells(sheet: ET.Element, shared: list[str]) -> Iterator[tuple[tuple[int, int], str]]:
    for cell in sheet.iter(f"{_MAIN}c"):
        place = re.fullmatch(r"([A-Z]{1,3})(\d{1,7})", cell.get("r", ""))
        if place is None:
            continue
        value = cell.findtext(f"{_MAIN}v") or ""
        if cell.get("t") == "s":
            value = shared[int(value)] if value.isdigit() and int(value) < len(shared) else ""
        elif cell.get("t") == "inlineStr":
            value = "".join(text.text or "" for text in cell.iter(f"{_MAIN}t"))
        elif cell.get("t") == "e":
            value = ""
        if value.strip():
            column = 0
            for letter in place[1]:
                column = column * 26 + ord(letter) - 64
            yield (int(place[2]), column), value.strip()


def _whole(text: str, low: int, high: int, otherwise: int) -> int:
    try:
        return max(low, min(high, round(float(text))))
    except (ValueError, OverflowError):
        return otherwise


def _short(text: str, most: int = 200) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else f"{text[:most - 1]}…"


def hero_from_card(content: bytes, *, hero_id: str, player: str, edition: str = "2014") -> Hero:
    try:
        sheets = read_sheets(content, ("主要情况", "角色", "背包", "施法"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError, NotImplementedError, RuntimeError) as exc:
        raise Refusal("这个表格读不出来。用 Excel 打开，另存一份 .xlsx 再试。") from exc
    main = sheets.get("主要情况")
    if main is None or not main.beside("主职业") or not all(main.number(name) for name in ABILITIES.values()):
        raise Refusal("只认得“dnd5e人物卡模板”那种表格。别的卡，请在页面上选职业和种族，再照着改数字。")
    who, bag, casting = (sheets.get(name) or Sheet({}) for name in ("角色", "背包", "施法"))
    job = main.beside("主职业")
    calling = _OTHER_NAMES.get(job, job)
    kin = who.beside("种族")
    people = _OTHER_NAMES.get(kin, kin)
    level = _whole(main.under("等级"), 1, 20, 1)
    hero = make_hero(name=_short(main.beside("角色名"), 40) or player or "没有名字的人", calling=calling if calling in CALLINGS else "战士",
                     people=people if people in PEOPLES else "人类", level=level, edition=edition, hero_id=hero_id, player=player)
    if calling not in CALLINGS:
        hero.casting, hero.spell_ability, hero.spells, hero.resources, hero.features = "none", "", [], [], hero.features[:1]
        hero.path = _short(job, 40)
    elif job := main.beside("兼职"):
        hero.path = _short(job, 40)
    if people not in PEOPLES and people:
        hero.people, hero.features, hero.halves = _short(people, 40), [one for one in hero.features if one.name != "人类血统"], []
    hero.background = _short(who.beside("背景"), 40)
    hero.xp = _whole(main.beside("经验值"), 0, 999999, 0)
    _numbers(hero, main)
    _skills(hero, main)
    if weapons := list(_weapons(hero, main)):
        hero.attacks = weapons[:12]
    _belongings(hero, main, bag)
    _magic(hero, main, casting)
    _words(hero, main, who)
    return hero


def _numbers(hero: Hero, main: Sheet) -> None:
    hero.scores = {key: _whole(main.number(name), 1, 30, 10) for key, name in ABILITIES.items()}
    hero.max_hp = _whole(main.beside("HP", within=9, nth=2), 1, 9999, hero.max_hp)
    hero.hp = _whole(main.beside("HP"), 0, hero.max_hp, hero.max_hp)
    hero.hit_dice_left = _whole(main.beside("生命骰数量"), 0, hero.level, hero.level)
    if (die := re.search(r"d(6|8|10|12)\b", main.beside("生命值成长"))) is not None:
        hero.hit_die = int(die[1])  # type: ignore[assignment]
    hero.speed = _whole(main.beside("速度"), 0, 200, hero.speed)
    hero.initiative_bonus = _whole(main.beside("先攻"), -10, 40, hero.modifier("dex")) - hero.modifier("dex")
    worn = next((name for name in ARMOR if name in {main.beside(kind, nth=place) for kind in ("无甲", "轻甲", "中甲", "重甲") for place in (1, 2)}), "无甲")
    hero.armor, hero.shield, hero.ac_bonus = worn, main.beside("装备盾牌") == "是", 0
    refresh_ac(hero)
    if target := _whole(main.beside("AC"), 1, 40, 0):  # magic, feats and unarmoured defence: whatever the card adds up to
        hero.ac_bonus = max(-20, min(40, target - hero.ac))
        refresh_ac(hero)
    resisted = main.beside("抗性/免疫")
    hero.halves = [kind for kind in DAMAGE_TYPES if kind in resisted or any(old in resisted for old, new in _OTHER_DAMAGE.items() if new == kind)] or hero.halves


def _marked(sheet: Sheet, label: str) -> bool:
    return any(sheet.at(row, column - 1).upper() in {"O", "○", "●", "√", "0"} for row, column in sheet.places(label))


def _skills(hero: Hero, main: Sheet) -> None:
    hero.saves = [key for key, name in ABILITIES.items() if _marked(main, name)]  # type: ignore[misc]
    better, skills = proficiency(hero.level), {}
    for key, (name, ability) in SKILLS.items():
        if _marked(main, name):
            total = _whole(main.beside(name, within=7), -20, 40, 0)
            skills[key] = 2 if total - hero.modifier(ability) >= 2 * better else 1
    hero.skills = skills


def _header(sheet: Sheet, row: int) -> dict[str, int]:
    """Where each column of a table is. Several tables stand side by side, so the first one of a name counts."""
    columns: dict[str, int] = {}
    for (line, column), text in sorted(sheet.cells.items()):
        if line == row:
            columns.setdefault(text, column)
    return columns


def _weapons(hero: Hero, main: Sheet) -> Iterator[Attack]:
    row, _ = next(main.places("武器"), (0, 0))
    columns = _header(main, row)
    if not {"名称", "使用属性", "武器伤害"} <= set(columns):
        return
    for line in range(row + 1, row + 8):
        name, harm = main.at(line, columns["名称"]), main.at(line, columns["武器伤害"])
        if name == "名称":
            break
        if name in _EMPTY:
            continue
        traits = " ".join(main.at(line, column) for column in range(columns["名称"] + 1, columns["使用属性"])
                          if main.at(line, column) not in _EMPTY).strip()
        known = WEAPONS.get(name)
        light = "弹药" in traits or "灵巧" in traits or bool(known and (known.ranged or known.finesse))
        ability = _ABILITY.get(main.at(line, columns["使用属性"]), "dex" if light and hero.scores["dex"] >= hero.scores["str"] else "str")
        try:
            harm_read = read_amount(harm.replace(" ", ""))
        except Refusal:
            harm_read = read_amount("1")
        hit = next((main.at(line, column) for column in range(columns.get("攻击命中加值", 0) + 1, columns["武器伤害"])
                    if re.fullmatch(r"-?\d+(\.0)?", main.at(line, column))), "") if "攻击命中加值" in columns else ""
        kind = main.at(line, columns["伤害类型"]) if "伤害类型" in columns else ""
        base = modifier(hero.scores[ability])
        bonus = _whole(hit, -20, 40, base + hero.proficiency) - base - hero.proficiency
        proficient = bonus > -hero.proficiency  # without practice the hit is lower by exactly that much
        bonus = max(-20, bonus if proficient else bonus + hero.proficiency)
        plain = bool(base) and harm_read.flat == bonus  # some things do not add the ability to the damage
        flat = harm_read.flat - bonus - (0 if plain else base)
        dice = str(harm_read).split("+")[0].split("-")[0]
        far = re.search(r"射程\s*(\d+/\d+)", traits)
        yield Attack(
            name=_short(name, 40), ability=ability, proficient=proficient, bonus=bonus, dice=dice if not flat else f"{dice}{flat:+d}",  # type: ignore[arg-type]
            add_ability=not plain, both_hands=known.both_hands if known else "", kind=_OTHER_DAMAGE.get(kind, kind) if kind not in _EMPTY else known.kind if known else "挥砍",
            ranged="弹药" in traits or bool(known and known.ranged), reach=known.reach if known else f"{far[1]} 尺" if far else "5 尺", note=_short(traits),
        )


def _belongings(hero: Hero, main: Sheet, bag: Sheet) -> None:
    items: dict[str, Item] = {}
    for row, column in bag.places("名称"):
        end = next((step for step in range(column + 1, column + 30) if bag.at(row, step) == "名称"), column + 30)
        amount = next((step for step in range(column + 1, end) if bag.at(row, step) == "数量"), 0)
        about = next((step for step in range(column + 1, end) if bag.at(row, step) == "描述"), 0)
        for line in range(row + 1, row + 40):
            name = bag.at(line, column)
            if name == "名称" or bag.at(line + 1, column) == "名称":
                break
            if name not in _EMPTY and name not in _TITLES and not name.isdigit() and len(items) < 60:
                items.setdefault(name, Item(name=_short(name, 40), count=_whole(bag.at(line, amount), 1, 9999, 1), note=_short(bag.at(line, about))))
    row, column = next(main.places("头部"), (0, 0))
    for line in range(row, row + 10 if row else 0):  # what is worn, piece by piece
        worn = next((text for step in range(1, 6) if (text := main.at(line, column + step)) not in _EMPTY), "")
        if worn and worn not in items:
            items[worn] = Item(name=_short(worn, 40), note=f"穿戴在{main.at(line, column)}")
    if items:
        hero.items = list(items.values())
    coins = {name: _whole(main.beside(name), 0, 999999, 0) for name in ("铂金币", "金币", "银金币", "银币", "铜币")}
    hero.gold = min(999999, coins["铂金币"] * 10 + coins["金币"])
    hero.silver, hero.copper = min(999999, coins["银金币"] * 5 + coins["银币"]), min(999999, coins["铜币"])


def _casting_time(text: str) -> tuple[str, str]:
    """“1反应，有人打中你时可用” is a reaction; when it may be used goes in front of the note."""
    quick = re.fullmatch(r"1?(附赠动作|动作|反应)[，,：:]?(.*)", text, re.DOTALL)
    if quick is None:
        return _short(text, 40) or "动作", ""
    return quick[1], f"{quick[2].strip('。 ')}。" if quick[2].strip() else ""


def _magic(hero: Hero, main: Sheet, casting: Sheet) -> None:
    head = next(casting.places("法术名"), None)
    spells: dict[str, Spell] = {}
    if head is not None:
        columns = _header(casting, head[0])
        for line in range(head[0] + 1, casting.last + 1):
            name, ring = casting.at(line, head[1]), casting.at(line, columns.get("LV", 0))
            if name in _EMPTY or name == "法术名" or not re.fullmatch(r"\d(\.0)?", ring) or name in spells or len(spells) >= 80:
                continue
            here = {label: casting.at(line, column) for label, column in columns.items()}
            known = _OTHER_SPELLS.get(name, name)
            try:
                spells[name] = known_spell(known)
            except KeyError:
                cast, when = _casting_time(here.get("施法时间", ""))
                spells[name] = Spell(name=_short(name, 40), level=int(float(ring)), cast=cast, reach=_short(here.get("施法距离", ""), 60),
                                     concentration="专注" in here.get("持续时间", ""), note=_short(when + here.get("法术效果", "").lstrip("· ")))
    if spells:
        hero.spells = list(spells.values())
    slots = {}
    row, column = next(main.places("环阶"), (0, 0))
    for line in range(row + 1, row + 10 if row else 0):
        ring = _whole(main.at(line, column), 0, 9, 0)
        numbers = [text for step in range(1, 7) if re.fullmatch(r"\d+(\.0)?", text := main.at(line, column + step))]
        if ring and len(numbers) >= 2 and (most := _whole(numbers[1], 0, 20, 0)):
            slots[ring] = Slots(most=most, left=min(most, _whole(numbers[0], 0, 20, most)))
    if hero.spells and (ability := _ABILITY.get(main.beside("关键属性"))):
        hero.spell_ability = ability  # type: ignore[assignment]
    if slots:
        hero.slots = slots


def _words(hero: Hero, main: Sheet, who: Sheet) -> None:
    have = {one.name for one in hero.features}
    for row, column in main.places("描述"):
        named = next((step for step in range(column - 1, max(0, column - 8), -1) if main.at(row, step) == "名称"), 0)
        for line in range(row + 1, row + 40 if named else 0):
            name, text = main.at(line, named), main.at(line, column)
            if name in {"名称", "LV"}:
                break
            if name and text and not name.isdigit() and name not in have and name not in _TITLES and len(hero.features) < 60:
                have.add(name)
                hero.features.append(Feature(name=_short(name), note=text[:LONG_TEXT]))
    known = [f"{label}：{text}" for label in ("武器", "护甲", "工具", "语言")
             if (text := next((found for row, column in main.places(label) if (found := main.at(row, column + 4)) not in _EMPTY and main.at(row, column + 3) == ""), ""))]
    hero.proficiencies = "\n".join(known)[:LONG_TEXT]
    looks = [f"{label} {text}" for label in ("性别", "年龄", "身高", "体重", "发色", "肤色", "瞳色") if (text := who.beside(label)) not in _EMPTY]
    outside = who.beside("角色外貌", within=10)
    hero.look = "\n".join(one for one in ("，".join(looks), outside) if one)[:LONG_TEXT]
    inside = [f"{label.removeprefix('所选')}：{text}" for label in ("所选特点", "所选理想", "所选牵绊", "所选缺点") if (text := who.beside(label)) not in _EMPTY]
    past = who.under("背景故事")
    hero.story = "\n".join([*inside, *([past] if past not in _EMPTY else [])])[:LONG_TEXT]
