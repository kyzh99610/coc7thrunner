"""Reading a filled-in Excel card. The workbook is made here, with the labels where such cards have them."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from io import BytesIO
from pathlib import Path
import zipfile

import pytest

from coc_runner.config import Settings
from coc_runner.dnd.card_file import hero_from_card
from coc_runner.dnd.models import Hero
from coc_runner.dnd.rules import ABILITIES, SKILLS, Refusal
from tests.dnd_party import Evening

Cells = Mapping[str, str | int]


def workbook(sheets: Mapping[str, Cells]) -> bytes:
    file = BytesIO()
    with zipfile.ZipFile(file, "w") as book:
        book.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        names = "".join(f'<sheet name="{escape(name)}" sheetId="{n}" r:id="r{n}"/>' for n, name in enumerate(sheets, 1))
        book.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                      f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{names}</sheets></workbook>')
        links = "".join(f'<Relationship Id="r{n}" Type="worksheet" Target="worksheets/s{n}.xml"/>' for n in range(1, len(sheets) + 1))
        book.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{links}</Relationships>')
        for n, cells in enumerate(sheets.values(), 1):
            rows = "".join(f'<c r="{place}"><v>{value}</v></c>' if isinstance(value, int) else f'<c r="{place}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
                           for place, value in cells.items())
            book.writestr(f"xl/worksheets/s{n}.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row>{rows}</row></sheetData></worksheet>')
    return file.getvalue()


def _filled() -> dict[str, dict[str, str | int]]:
    """A third-level elf wizard who dabbles in archery."""
    main: dict[str, str | int] = {
        "A1": "角色名", "B1": "苇声", "D1": "主职业", "E1": "法师", "G1": "等级", "G2": 3, "I1": "经验值", "J1": 1200,
        "A3": "HP", "B3": 11, "C3": "/", "D3": 17, "F3": "AC", "G3": 14, "I3": "速度", "J3": 35, "L3": "先攻", "M3": 4,
        "A4": "生命骰数量", "B4": 2, "D4": "生命值成长", "E4": "1d6", "G4": "抗性/免疫", "H4": "火焰、死灵",
        "K1": "金币", "L1": 45, "N1": "银币", "O1": 7, "K2": "铂金币", "L2": 2,
    }
    scores = dict(zip(ABILITIES.values(), (8, 16, 14, 17, 12, 10), strict=True))
    for row, (name, score) in enumerate(scores.items(), 6):
        main |= {f"B{row}": name, f"C{row}": score}
    main |= {"A9": "O", "A10": "O"}  # practised in intelligence and wisdom saves
    for row, (name, _) in enumerate(SKILLS.values(), 14):
        main[f"B{row}"] = name
        main[f"F{row}"] = 0
    row_of = {main[f"B{row}"]: row for row in range(14, 14 + len(SKILLS))}
    for name, total in (("奥秘", 5), ("察觉", 5)):  # 3 + 2, and 1 + twice 2
        main |= {f"A{row_of[name]}": "O", f"F{row_of[name]}": total}
    main |= {"A40": "武器", "B40": "名称", "E40": "使用属性", "G40": "攻击命中加值", "J40": "武器伤害", "K40": "伤害类型",
             "B41": "短弓", "C41": "弹药，射程80/320", "E41": "敏捷", "H41": 6, "J41": "1d6+4", "K41": "穿刺", "B42": "-", "B43": "名称"}
    casting: dict[str, str | int] = {
        "A1": "法术名", "C1": "LV", "D1": "施法时间", "E1": "施法距离", "F1": "持续时间", "G1": "法术效果",
        "A2": "火焰箭", "C2": 0, "A3": "魔法飞弹", "C3": 1,
        "A4": "雾中鹿影", "C4": 2, "D4": "1附赠动作", "E4": "自身", "F4": "专注，1分钟", "G4": "化成一头看不清的鹿。",
    }
    return {
        "主要情况": main, "施法 ": casting,
        "角色": {"A1": "种族", "B1": "精灵", "A2": "背景", "B2": "贤者", "A3": "年龄", "B3": 120, "A5": "背景故事", "A6": "从沼泽里走出来，不肯说为什么。"},
        "背包": {"A1": "名称", "D1": "数量", "E1": "描述", "A2": "墨水", "D2": 3, "E2": "快干了", "A3": "旧地图", "A4": "次元袋/载具"},
    }


def _read(sheets: Mapping[str, Cells], **more: str) -> Hero:
    return hero_from_card(workbook(sheets), hero_id="hero-seat", player="小周", **more)


def test_a_filled_in_card_becomes_the_same_hero() -> None:
    hero = _read(_filled())
    assert (hero.hero_id, hero.player, hero.name, hero.people, hero.calling, hero.level, hero.xp) == ("hero-seat", "小周", "苇声", "精灵", "法师", 3, 1200)
    assert (hero.hp, hero.max_hp, hero.ac, hero.speed, hero.initiative, hero.hit_dice_left) == (11, 17, 14, 35, 4, 2)
    assert hero.scores == {"str": 8, "dex": 16, "con": 14, "int": 17, "wis": 12, "cha": 10} and hero.saves == ["int", "wis"]
    assert hero.skills == {"arcana": 1, "perception": 2} and hero.skill_bonus("perception", "wis") == 5
    bow, = hero.attacks
    assert (bow.name, hero.attack_bonus(bow), bow.ranged, bow.kind) == ("短弓", 6, True, "穿刺") and bow.bonus == 1
    assert {one.name: (one.level, one.how, one.cast, one.concentration) for one in hero.spells} == {
        "火焰箭": (0, "attack", "动作", False), "飞弹术": (1, "hit", "动作", False), "雾中鹿影": (2, "effect", "附赠动作", True)}
    assert (hero.gold, hero.silver) == (45 + 20, 7) and [(one.name, one.count, one.note) for one in hero.items] == [("墨水", 3, "快干了"), ("旧地图", 1, "")]
    assert "火焰" in hero.halves and "黯蚀" in hero.halves and "沼泽" in hero.story


def test_homemade_classes_and_peoples_keep_their_names() -> None:
    sheets = _filled()
    sheets["主要情况"]["E1"], sheets["角色"]["B1"] = "机关师", "沼民"
    hero = _read(sheets)
    assert hero.path == "机关师" and hero.people == "沼民" and hero.casting == "none" and hero.made


def test_other_tables_are_refused_in_plain_words() -> None:
    with pytest.raises(Refusal, match="人物卡模板"):
        _read({"人物卡": {"A1": "姓名", "B1": "林舟"}})
    with pytest.raises(Refusal, match="人物卡模板"):
        _read({"主要情况": {"A1": "主职业"}})
    for broken in (b"PK\x03\x04", b"hello", workbook(_filled())[:900]):
        with pytest.raises(Refusal, match="读不出来"):
            hero_from_card(broken, hero_id="hero-seat", player="")


def test_nonsense_in_the_cells_never_makes_an_impossible_hero() -> None:
    sheets = _filled()
    sheets["主要情况"] |= {"G2": 99, "C6": 400, "D3": -5, "B3": 10**9, "G3": 900, "J41": "很多", "L1": 10**12, "B1": "长" * 300, "M3": 999}
    sheets["背包"] |= {"D2": -4, "A3": "旧" * 500}
    hero = _read(sheets)
    assert hero.level == 20 and hero.scores["str"] == 30 and hero.hp <= hero.max_hp and hero.gold == 999999 and len(hero.name) == 40
    assert Hero.model_validate_json(hero.model_dump_json()) == hero


def test_the_dm_seats_an_imported_card(tmp_path: Path) -> None:
    with Evening(Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}")) as evening:
        one, two = evening.table().heroes
        page = evening.desk()
        form = page.form("/import-card")
        assert "file" not in form.names and one.hero_id in next(one for one in form.controls if one.name == "hero").options

        def send(content: bytes, *, hero: str = one.hero_id, name: str = "苇声.xlsx") -> tuple[int, str]:
            answer = evening.dm.browser.post(f"{evening.base}/import-card", data={"hero": hero}, headers={"origin": "http://127.0.0.1:8765"},
                                             files={"file": (name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
            return answer.status_code, answer.text

        for content, name, why in ((b"", "空.xlsx", "文件"), (b"hello", "苇声.xlsx", "xlsx"), (workbook(_filled()), "苇声.pdf", "xlsx"),
                                   (workbook({"人物卡": {"A1": "姓名"}}), "别的.xlsx", "人物卡模板")):
            status, text = send(content, name=name)
            assert status == 409 and why in text and "{&#x27;" not in text and not any(hero.made for hero in evening.table().heroes), name
        status, text = send(workbook(_filled()))
        assert status == 200 and "苇声" in text and evening.table().hero(one.hero_id).player == "阿岚"
        send(workbook(_filled()), hero=two.hero_id)
        evening.desk()
        evening.dm.press("/do/start")
        status, text = send(workbook(_filled()))
        assert status == 409 and "不能整张换卡" in text
