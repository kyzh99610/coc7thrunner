"""The character card: made in one go from a few choices, then changed piece by piece."""

from __future__ import annotations

from coc_runner.api.dnd.parts import Forms, card, count, drawer, e, lines, pick, prose, tick, write
from coc_runner.dnd.cards import READY_MADE, STANDARD_ARRAY
from coc_runner.dnd.models import Attack, Hero, Resource, Spell
from coc_runner.dnd.rules import (
    ABILITIES, ARMOR, BACKGROUNDS, CALLINGS, CASTING, CONDITIONS, DAMAGE_TYPES, PEOPLES, SKILLS, WEAPONS, signed,
)
from coc_runner.dnd.spells import SPELLS
from coc_runner.dnd.view import PlayerView

_ABILITY_OPTIONS = tuple(ABILITIES.items())
_KINDS = tuple((one, one) for one in DAMAGE_TYPES)
_CASTS = tuple((one, one) for one in ("动作", "附赠动作", "反应", "1 分钟", "10 分钟"))
_HOWS = (("attack", "掷命中"), ("save", "对方掷豁免"), ("hit", "不用掷，直接命中"), ("heal", "治疗"), ("effect", "别的效果"))
_RANKS = (("0", "不熟练"), ("1", "熟练"), ("2", "专精（熟练加倍）"))
_RESTS = (("short", "短休"), ("long", "长休"), ("", "不会自己恢复"))


# ---------------------------------------------------------------- the first card
def render_first_card(view: PlayerView, forms: Forms) -> str:
    me = view.me
    jobs = "".join(
        f'<label class="scenario-choice"><input type="radio" name="calling" value="{e(job.name)}"{" checked" if job.name == "战士" else ""} />'
        f'<strong>{e(job.name)}</strong><span class="helper">{e(job.about)}</span></label>' for job in CALLINGS.values())
    peoples = [(one.name, f"{one.name}（{one.traits[0]}）") for one in PEOPLES.values()]
    backgrounds = [(name, f"{name}（{'、'.join(SKILLS[skill][0] for skill in skills)}）") for name, skills in BACKGROUNDS.items()]
    array = "、".join(map(str, STANDARD_ARRAY))
    scores = (("array", f"按职业排好：{array}"), ("roll", "掷骰子：每项 4d6 去掉最低的一颗"), ("own", "自己填"))
    own = "".join(count(f"score_{key}", name, 10, low=3, high=18) for key, name in ABILITIES.items())
    build = forms("make", f"""
        <label>名字<input name="name" maxlength="40" required autocomplete="off" value="" /></label>
        <h3>职业</h3><div class="scenario-grid">{jobs}</div>
        <div class="field-grid">{pick("people", "种族", peoples)}{pick("background", "背景", backgrounds, blank="先不选")}</div>
        {pick("scores", "六项属性怎么来", scores, hint="种族的加值会自动加到职业最用得上的两项：一项加 2，一项加 1。")}
        <div data-when="scores=own"><div class="field-grid small">{own}</div><p class="helper">这里填加值之前的数字。</p></div>""",
                  "做好这张卡", look="large")
    ready = "".join(
        forms("ready", f'<strong>{e(one["name"])}</strong><span>{e(one["people"])} {e(one["calling"])}</span><p>{e(one["look"])}</p>', "就用这个人",
              hidden={"place": place}, css="choice-card", look="secondary")
        for place, one in enumerate(READY_MADE))
    hello = f'<p class="notice">{e(me.player or me.name)}，欢迎。先有一个人物才能上桌。</p>'
    return (f"""
      <section class="page-head"><h1>做一张人物卡</h1><p>{e(view.title)} · {me.level} 级开始</p></section>{hello}"""
            + (card("这场冒险", lines(view.hook, "scene-prose")) if view.hook else "")
            + card("选几样，剩下的替你配好", '<p class="helper">武器、技能、生命、法术都会按职业配齐，做好以后每一项都能改。</p>' + build)
            + card("或者用现成的人物", f'<div class="choice-grid">{ready}</div>'))


# ---------------------------------------------------------------- the whole card
def render_card_tab(me: Hero, forms: Forms, *, lobby: bool, owner: bool) -> str:
    again = (drawer("重新做一张", "<p>这张卡会整个换掉。</p>" + forms("remake", "", "重新做", look="danger", confirm="再点一次就重来"))
             if lobby and owner else "")
    return (card("这个人", _basics(me, forms)) + card("属性和技能", _numbers(me, forms))
            + card("武器", _attacks(me, forms)) + card("法术", _spells(me, forms)) + card("能力和次数", _features(me, forms))
            + card("外貌和故事", _story(me, forms)) + again)


def _basics(me: Hero, forms: Forms) -> str:
    armors = [(name, f"{name}（{base}{'+敏捷' if limit else ''}{f'，最多 +{limit}' if 0 < limit < 9 else ''}）") for name, (base, limit, _) in ARMOR.items()]
    if me.armor not in ARMOR:
        armors.insert(0, (me.armor, me.armor))
    callings = [(name, name) for name in CALLINGS] + ([] if me.calling in CALLINGS else [(me.calling, me.calling)])
    return forms("card-basic", f"""
      <div class="field-grid">
        {write("name", "名字", me.name, limit=40, needed=True)}{write("people", "种族", me.people)}
        {pick("calling", "职业", callings, me.calling)}{write("path", "子职业或兼职", me.path, example="例如 勇士，或者 法师 2")}
        {write("background", "背景", me.background)}{count("level", "等级", me.level, low=1, high=20)}
        {count("xp", "经验", me.xp, high=999999)}</div>
      <h3>打起来用的</h3>
      <div class="field-grid small">
        {count("max_hp", "生命上限", me.max_hp, low=1)}{count("speed", "速度（尺）", me.speed, high=500)}
        {pick("hit_die", "生命骰", [(str(one), f"d{one}") for one in (6, 8, 10, 12)], me.hit_die)}
        {count("initiative_bonus", "先攻额外加", me.initiative_bonus, low=-20, high=40)}
        {count("crit_from", "掷出几算重击", me.crit_from, low=15, high=20)}</div>
      <div class="field-grid">
        {pick("armor", "护甲", armors, me.armor)}{count("ac_bonus", "护甲等级额外加", me.ac_bonus, low=-20, high=40, hint=f"现在是 {me.ac}")}
        {write("halves", "哪些伤害减半", "、".join(me.halves), example="例如 火焰、毒素")}{write("ignores", "哪些伤害不受影响", "、".join(me.ignores))}</div>
      {tick("shield", "拿着盾（+2）", on=me.shield)}""", "存下")


def _numbers(me: Hero, forms: Forms) -> str:
    scores = "".join(count(f"score_{key}", f"{name}（{signed(me.modifier(key))}）", me.scores[key], low=1, high=30) for key, name in ABILITIES.items())
    saves = "".join(tick(f"save_{key}", name, on=key in me.saves) for key, name in ABILITIES.items())
    skills = "".join(pick(f"skill_{key}", f"{name} {signed(me.skill_bonus(key, ability))}", _RANKS, me.skills.get(key, 0))
                     for key, (name, ability) in SKILLS.items())
    return forms("card-numbers", f"""
      <div class="field-grid small">{scores}</div>
      <fieldset class="people-choice"><legend>熟练的豁免</legend>{saves}</fieldset>
      <details class="action-extras"><summary>技能熟练</summary><div class="field-grid small" style="margin-top:10px">{skills}</div></details>""", "存下")


def _attack_fields(one: Attack) -> str:
    return f"""
      <div class="field-grid small">{write("name", "名字", one.name, limit=40, needed=True)}{write("dice", "伤害骰", one.dice, limit=20, needed=True)}
        {write("both_hands", "双手伤害", one.both_hands, limit=20)}{pick("kind", "伤害类型", _KINDS, one.kind)}
        {pick("ability", "用哪项属性", _ABILITY_OPTIONS, one.ability)}{count("bonus", "魔法加值", one.bonus, low=-20, high=40)}
        {write("reach", "距离", one.reach)}</div>
      {write("note", "说明", one.note)}
      <fieldset class="people-choice"><legend>其他</legend>{tick("proficient", "加熟练加值", on=one.proficient)}{tick("add_ability", "伤害加属性", on=one.add_ability)}
        {tick("ranged", "远程", on=one.ranged)}</fieldset>"""


def _attacks(me: Hero, forms: Forms) -> str:
    rows = "".join(
        drawer(one.name, forms("card-attack", _attack_fields(one), "存下", hidden={"attack_id": one.attack_id})
               + forms("card-attack-drop", "", "去掉", hidden={"attack_id": one.attack_id}, look="danger", confirm="再点一次就去掉"),
               hint=f"命中 {signed(me.attack_bonus(one))} · {one.dice} {one.kind} · {one.reach}")
        for one in me.attacks)
    known = [(name, f"{name}（{one.damage} {one.kind}{'，远程' if one.ranged else ''}）") for name, one in WEAPONS.items()]
    add = forms("card-attack-add", pick("weapon", "从常见武器里选", known), "加上", css="form-line")
    own = drawer("自己写一件", forms("card-attack", _attack_fields(Attack(name="新武器").model_copy(update={"name": ""})), "加上"))
    return rows + add + own


def _spell_fields(one: Spell) -> str:
    return f"""
      <div class="field-grid small">{write("name", "名字", one.name, limit=40, needed=True)}
        {pick("level", "几环", [("0", "戏法"), *((str(ring), f"{ring} 环") for ring in range(1, 10))], one.level)}
        {pick("how", "怎么算", _HOWS, one.how)}{pick("cast", "施放要用", _CASTS if any(one.cast == key for key, _ in _CASTS) else (*_CASTS, (one.cast, one.cast)), one.cast)}
        {write("reach", "距离和范围", one.reach)}{write("dice", "骰子", one.dice, limit=20, example="例如 8d6")}
        {pick("kind", "伤害类型", _KINDS, one.kind, blank="没有")}{pick("save", "哪项豁免", _ABILITY_OPTIONS, one.save or "dex", when="how=save")}
        {write("more", "每高一环多", one.more, limit=20)}{count("shots", "打几下", one.shots, low=1, high=12)}
        {count("more_shots", "每高一环多打几下", one.more_shots, high=4)}
        {pick("condition", "失败会陷入", [(key, key) for key in CONDITIONS], one.condition, blank="没有")}</div>
      {prose("note", "说明", one.note, rows=2, limit=200)}
      <fieldset class="people-choice"><legend>其他</legend>{tick("concentration", "要专注", on=one.concentration)}{tick("half", "豁免成功还受一半", on=one.half)}
        {tick("add_ability", "加施法属性", on=one.add_ability)}{tick("grows", "戏法随等级变强", on=bool(one.grows))}</fieldset>"""


def _spells(me: Hero, forms: Forms) -> str:
    base = forms("card-casting", '<div class="field-grid">' + pick("casting", "法术位怎么算", tuple(CASTING.items()), me.casting)
                 + pick("spell_ability", "施法用哪项属性", _ABILITY_OPTIONS, me.spell_ability or "int", when="casting!=none") + "</div>", "存下")
    if me.casting == "none" and not me.spells:
        return '<p class="helper">这个职业不会施法。以后学会了，在这里改。</p>' + drawer("改成会施法", base)
    have = {one.name for one in me.spells}
    rows = "".join(
        drawer(one.name, forms("card-spell", _spell_fields(one), "存下", hidden={"spell_id": one.spell_id})
               + forms("card-spell-drop", "", "去掉", hidden={"spell_id": one.spell_id}, look="danger", confirm="再点一次就去掉"),
               hint="戏法" if not one.level else f"{one.level} 环")
        for one in sorted(me.spells, key=lambda spell: (spell.level, spell.name)))
    groups = "".join(
        f'<optgroup label="{"戏法" if not level else f"{level} 环"}">'
        + "".join(f'<option value="{e(one.name)}">{e(one.name)}</option>' for one in SPELLS.values() if one.level == level and one.name not in have)
        + "</optgroup>" for level in range(0, 4))
    add = forms("card-spell-add", f'<label>从常见法术里选<select name="spell" required><option value="">选一个</option>{groups}</select></label>', "加上", css="form-line")
    own = drawer("自己写一个", forms("card-spell", _spell_fields(Spell(name="新法术").model_copy(update={"name": ""})), "加上"))
    slots = "".join(f"<li><span>{ring} 环</span>" + forms("card-slot", f'<input type="number" name="left" value="{slot.left}" min="0" max="{slot.most}" aria-label="还剩几个 {ring} 环法术位" />',
                                                        "改", hidden={"ring": ring}, css="toolbar", look="ghost") + f"<small>/{slot.most}</small></li>"
                    for ring, slot in sorted(me.slots.items()))
    return rows + add + own + (drawer("改剩下的法术位", f'<ul class="score-list">{slots}</ul>') if slots else "") + drawer("施法方式", base)


def _resource_fields(one: Resource) -> str:
    return ('<div class="field-grid small">' + write("name", "名字", one.name, limit=40, needed=True) + count("most", "一共几次", one.most, low=1)
            + count("left", "还剩几次", one.left) + pick("rest", "怎么恢复", _RESTS, one.rest) + "</div>")


def _features(me: Hero, forms: Forms) -> str:
    rows = "".join(
        drawer(one.name, lines(one.note) + forms("card-feature", write("name", "名字", one.name, needed=True) + prose("note", "说明", one.note), "存下", hidden={"place": place})
               + forms("card-feature-drop", "", "去掉", hidden={"place": place}, look="danger", confirm="再点一次就去掉"))
        for place, one in enumerate(me.features))
    counters = "".join(
        drawer(f"{one.name}：剩 {one.left}/{one.most}", forms("card-resource", _resource_fields(one), "存下", hidden={"resource_id": one.resource_id})
               + forms("card-resource-drop", "", "去掉", hidden={"resource_id": one.resource_id}, look="danger", confirm="再点一次就去掉"))
        for one in me.resources)
    return ("<h3>能力</h3>" + rows + drawer("加一项能力或专长", forms("card-feature", write("name", "名字", needed=True) + prose("note", "说明"), "加上"))
            + "<h3>有次数的</h3>" + counters
            + drawer("加一项要数次数的", forms("card-resource", _resource_fields(Resource(name="新").model_copy(update={"name": ""})), "加上"))
            + "<h3>会用什么，会说什么</h3>"
            + forms("card-proficiencies", prose("proficiencies", "武器、护甲、工具、语言", me.proficiencies, rows=2), "存下"))


def _story(me: Hero, forms: Forms) -> str:
    return forms("card-story", prose("look", "外貌（大家都看得到）", me.look, rows=3)
                 + prose("story", "背景和秘密（只有你和主持人看得到）", me.story, rows=6,
                         example="信念、重要的人、想要什么、怕什么、瞒着什么……"), "存下")
