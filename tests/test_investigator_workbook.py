"""Cards as people really fill them in: odd numbers, invented weapons, a life lived over several modules."""

from __future__ import annotations

import pytest

from coc_runner.application.knowledge_service import _import_questions
from knowledge.investigator_workbook import (
    UnreadableInvestigator,
    XlsxCellSnapshot,
    XlsxSheetSnapshot,
    background_sections,
    is_investigator_workbook,
    read_investigator_workbook,
)
from knowledge.schemas import CharacterSheetExtraction

FORM = {
    "B3": "姓名", "B4": "玩家", "J4": "时代", "B5": "职业", "J5": "职业序号", "B6": "年龄", "J6": "性别",
    "B7": "住地", "J7": "故乡", "S3": "力量", "Y3": "敏捷", "AE3": "意志", "S5": "体质", "F15": "技能名称", "AB15": "技能名称",
    "B60": "资产", "W61": "个人描述", "W63": "思想与信念", "W65": "重要之人", "W67": "难言之隐",
    "B78": "状态", "F78": "物品名称", "N78": "背包", "B95": "调查员经历", "B96": "经历模组", "J96": "变化", "B120": "有故事的调查员",
    "W95": "神话相关", "W97": "遇到了", "W112": "法术一览", "W113": "编号", "Y113": "法术名称", "W128": "调查员伙伴",
    "W129": "姓名", "W140": "恐惧症",
}
PERSON = {
    "E3": "许问舟", "E4": "阿乔", "M4": "1920s", "E5": "钟表匠", "E6": "41", "M6": "女", "E7": "临港", "M7": "云州",
    "U3": "50", "AA3": "60", "AG3": "55", "U5": "60", "AA5": "45", "AG5": "70", "U7": "60", "AA7": "65",
    "AG7": "40", "E10": "12", "G10": "12", "N10": "50", "P10": "99", "W10": "11", "Y10": "11", "AF10": "8", "AN10": "0",
}


def _sheet(**cells: str) -> XlsxSheetSnapshot:
    return XlsxSheetSnapshot("人物卡", {key: XlsxCellSnapshot(value) for key, value in (FORM | PERSON | cells).items()}, [])


def _read(sheet: XlsxSheetSnapshot) -> CharacterSheetExtraction:
    assert is_investigator_workbook(sheet)
    return read_investigator_workbook(sheet, None, character_id="card", workbook_name="card.xlsx")


def _weapon(row: int, name: str, damage: str, reach: str, **more: str) -> dict[str, str]:
    return {f"B{row}": name, f"M{row}": "斗殴", f"Q{row}": "45", f"W{row}": damage, f"AA{row}": reach,
            **{f"{column}{row}": value for column, value in more.items()}}


def test_an_ordinary_card_reads_without_questions() -> None:
    card = _read(_sheet())
    assert (card.investigator_name, card.player_name, card.occupation, card.age, card.hometown) == ("许问舟", "阿乔", "钟表匠", 41, "云州")
    assert card.core_stats["power"] == 55 and card.derived_stats["luck"] == 40
    assert card.ambiguous_fields == []


def test_the_older_layout_puts_age_and_player_elsewhere() -> None:
    card = _read(_sheet(J3="玩家", M3="阿乔", B4="年龄", E4="37", B6="性别/性取向", E6="男", J6="国籍", M6="中国", M7=""))
    assert (card.player_name, card.age, card.sex, card.hometown) == ("阿乔", 37, "男", "中国")


@pytest.mark.parametrize(("written", "armor", "asked"), [
    ("无", 0, False), ("", 0, False), ("3", 3, False), ("皮夹克", 0, True),
])
def test_armour_may_be_a_word(written: str, armor: int, asked: bool) -> None:
    card = _read(_sheet(AN10=written))
    assert card.derived_stats["armor"] == armor
    assert any("皮夹克" in question for question in _import_questions(card.ambiguous_fields)) is asked


def test_numbers_over_the_limit_are_brought_down_and_said() -> None:
    card = _read(_sheet(AA7="115", E10="15", F20="话术", R20="104", F21="图书馆使用", R21="130"))
    assert card.core_stats["intelligence"] == 99 and card.derived_stats["hp"] == 12
    assert card.skills == {"话术": 100, "图书馆使用": 100}
    questions = "\n".join(_import_questions(card.ambiguous_fields))
    assert "智力写着 115" in questions and "生命写着 15" in questions
    assert "这些技能超过 100，先都按 100 算：话术 104、图书馆使用 130。" in questions


def test_hit_points_a_keeper_granted_stay() -> None:
    card = _read(_sheet(E10="14", G10="15"))
    assert (card.derived_stats["hp"], card.derived_stats["hp_max"]) == (14, 15)
    assert card.ambiguous_fields == []


def test_every_weapon_line_is_read_or_named() -> None:
    card = _read(_sheet(
        **_weapon(54, "怀表链", "1D3+DB", "接触"), **_weapon(55, "", "1D6", "接触"),
        **_weapon(56, "淬毒短剑", "1D6+毒+DB", "接触"),
        **_weapon(57, "老猎枪", "4D6/2D6/1D6", "10/20/50", AE="1", AG="2", AJ="100"),
    ))
    assert [weapon.name for weapon in card.melee_weapons] == ["怀表链", "淬毒短剑"]
    assert [weapon.name for weapon in card.weapons] == ["老猎枪"]
    assert _import_questions(card.ambiguous_fields) == ["“淬毒短剑”的毒效果没有算进伤害，用到时由主持人决定。"]
    unread = _read(_sheet(**_weapon(54, "怪东西", "看主持人", "接触")))
    assert unread.melee_weapons == [] and unread.weapons == []
    questions = _import_questions(unread.ambiguous_fields)
    assert len(questions) == 1 and "怪东西" in questions[0] and "看主持人" in questions[0]


def test_a_bow_is_drawn_by_this_persons_own_arm() -> None:
    card = _read(_sheet(U3="80", U7="70", **_weapon(54, "猎弓", "1D6+半DB", "30码"), **_weapon(55, "飞刀", "D4+半DB", "STR/5码")))
    assert [(one.name, one.damage_expression, one.base_range_yards, one.magazine_capacity) for one in card.weapons] == [
        ("猎弓", "1d6+1d2", 30, 1), ("飞刀", "1d4+1d2", 16, 1)]
    assert "猎弓”的伤害加值已经算进去了" in "\n".join(_import_questions(card.ambiguous_fields))


def test_odd_marks_do_not_break_our_own_lists() -> None:
    card = _read(_sheet(F20="语言\n（拉丁|希腊）", R20="40", **_weapon(54, "刀|叉", "1D4+DB", "接触")))
    assert card.skills == {"语言 （拉丁／希腊）": 40}
    assert card.melee_weapons[0].name == "刀／叉"


def test_an_unnamed_skill_is_only_asked_about_when_points_were_spent() -> None:
    unused = _read(_sheet(F20="技艺①", J20="5", R20="5", F21="自定义技能", R21="0"))
    assert unused.skills == {} and unused.ambiguous_fields == []
    spent = _read(_sheet(F20="技艺①", J20="5", N20="40", R20="45"))
    assert spent.skills == {} and "技艺①" in _import_questions(spent.ambiguous_fields)[0]
    named = _read(_sheet(F20="技艺①", H20="修表", N20="40", R20="45"))
    assert named.skills == {"修表": 45}


def test_belongings_keep_their_own_words() -> None:
    card = _read(_sheet(F79="父亲留下的 怀表", F80="手电筒", N79="急救包 x2", N93="一封没拆的信"))
    assert card.starting_inventory == ["父亲留下的 怀表", "手电筒", "急救包 x2", "一封没拆的信"]


def test_background_secret_and_history_come_along() -> None:
    card = _read(_sheet(
        AA61="总是低着头", AA63="钟不会说谎", AA65="妹妹许问秋", AA67="调换过一只怀表", W79="她在码头边开了间小铺。",
        B97="灯塔旧事", J97="侦查 +4", W98="海雾里的东西", AA98="理智 -5", AR98="3", Y114="驱雾", AC114="魔法 4", W130="周砚", AD130="船医",
    ))
    assert background_sections(card.background_traits) == {
        "personal_description": "总是低着头", "ideology_and_beliefs": "钟不会说谎", "significant_people": "妹妹许问秋",
    }
    assert card.secrets == "小秘密：调换过一只怀表" and "怀表" not in (card.background_traits or "")
    for text in ("她在码头边开了间小铺。", "· 灯塔旧事：侦查 +4", "· 海雾里的东西：理智 -5，累计 3", "· 驱雾：魔法 4", "· 周砚：船医"):
        assert text in (card.campaign_notes or "")
    assert "调换过" not in (card.campaign_notes or "")


def test_a_card_that_cannot_be_used_says_what_is_missing() -> None:
    with pytest.raises(UnreadableInvestigator, match="还没写姓名、体型。"):
        _read(_sheet(E3="", U7=""))
    blank = XlsxSheetSnapshot("人物卡", {key: XlsxCellSnapshot(value) for key, value in FORM.items()}, [])
    with pytest.raises(UnreadableInvestigator, match="还是空白的"):
        _read(blank)
    assert not is_investigator_workbook(XlsxSheetSnapshot("人物卡", {"B3": XlsxCellSnapshot("角色名")}, []))
