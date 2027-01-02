"""The scenario editor: one form in tabs. Numbers that point at other entries are picked by title, never typed."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from html import escape
from typing import Any
from urllib.parse import quote

from fastapi.responses import HTMLResponse

from coc_runner.api.scenario_form import (
    KIND_LABELS, REFERENCES, Problem, editor_row_keys, last_edition, row_title,
)
from coc_runner.api.web_app_layout import PageTab, local_time, render_tabs, render_web_app_shell
from coc_runner.api.web_campaign_roster import render_follow_up_roster, render_follow_up_time_notice
from coc_runner.api.web_campaign_settings import WIDE_LABEL, investigation_rule_label
from coc_runner.api.web_companion_care import rest_rule_options
from coc_runner.api.web_navigation import render_keeper_sidebar, render_table_sidebar
from coc_runner.api.web_scenario_manual import render_run_sheet
from coc_runner.api.web_scenario_npc_profile import render_npc_profile_editor
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.scenario_authoring_limits import (
    EXTRA_EDITIONS, INSERT_FIELDS, MAX_ADDITIONAL_CLUE_SOURCES, MAX_CLUE_HANDOUT_LENGTH,
    MAX_ENDING_AFTERWORDS, MAX_PERSONAL_ENDING_GROUP, MAX_SCENE_MOMENTS,
)
from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACK_VALUE
from coc_runner.domain.scenario_workcopy import ROW_FIELDS, ROW_LIMITS, SavedScenarioWorkCopy, workcopy_field_limits
from coc_runner.domain.travel_timing import MAX_TRAVEL_ESTIMATES


# Same-origin forms need an Origin/Referer proof; never send a referrer externally.
NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "same-origin"}
LIBRARY = "/app/scenarios/workcopies"
_LIMITS = workcopy_field_limits()


def editor_prefix(source: SessionState | None) -> str:
    return f'/app/sessions/{quote(source.session_id, safe="")}/keeper/follow-up/scenario' if source else "/app/scenarios"


def library_href(source: SessionState | None) -> str:
    return LIBRARY + (f'?session_id={quote(source.session_id, safe="")}' if source else "")


def scenario_shell(body: str, *, title: str = "编写剧本", status: int = 200, source: SessionState | None = None) -> HTMLResponse:
    sidebar = (render_keeper_sidebar(source.model_dump(mode="json"), active_section="scenarios") if source
               else render_table_sidebar(active_section="scenarios"))
    page = render_web_app_shell(title=title, sidebar_html=sidebar, body_html=body, status_code=status)
    page.headers.update(NO_STORE)
    return page


def _more(title: str, body: str, *, opened: bool) -> str:
    return f'<details class="row-more"{" open" if opened else ""}><summary>{title}</summary><div class="form-stack">{body}</div></details>'


def _pair(*fields: str) -> str:
    return f'<div class="field-grid">{"".join(fields)}</div>'


class _Fields:
    """Controls for one entry (or, with no kind, for the scenario itself)."""

    def __init__(self, values: Mapping[str, str], rows: Mapping[str, list[int]], kind: str = "", number: int = 0) -> None:
        self.values, self.rows, self.kind, self.number = values, rows, kind, number
        self.prefix = f"{kind}_{number}_" if kind else ""

    def get(self, field: str, default: str = "") -> str:
        return self.values.get(self.prefix + field, default)

    def any(self, *fields: str) -> bool:
        return any(self.get(field) for field in fields)

    def _label(self, label: str, control: str, hint: str) -> str:
        note = f'<span class="helper">{hint}</span>' if hint else ""
        return f"<label>{label}{control}{note}</label>"

    def text(self, field: str, label: str, *, large: bool = False, rows: int = 3, hint: str = "", example: str = "",
             attributes: str = "", default: str = "") -> str:
        name = self.prefix + field
        extra = f' placeholder="{escape(example, quote=True)}"' if example else ""
        extra += f' maxlength="{_LIMITS.get(name, 1200)}"{attributes}'
        value = escape(self.get(field, default), quote=True)
        return self._label(label, f'<textarea name="{name}" rows="{rows}"{extra}>{value}</textarea>' if large
                           else f'<input name="{name}" value="{value}"{extra} />', hint)

    def number_box(self, field: str, label: str, low: int, high: int, *, default: str = "", hint: str = "") -> str:
        return self._label(label, f'<input type="number" name="{self.prefix}{field}" min="{low}" max="{high}" '
                           f'value="{escape(self.get(field, default), quote=True)}" />', hint)

    def clock(self, field: str, label: str) -> str:
        return self._label(label, f'<input type="time" name="{self.prefix}{field}" step="60" '
                           f'value="{escape(self.get(field), quote=True)}" />', "")

    def moment(self, *, hour: str = "8") -> str:
        """Three small boxes that read as one sentence."""
        return ('<div class="when"><span>第</span>' + "".join(
            f'<label><input type="number" name="{self.prefix}{field}" min="{low}" max="{high}" '
            f'value="{escape(self.get(field, default), quote=True)}" aria-label="{name}" /><span>{name}</span></label>'
            for field, name, low, high, default in (("game_day", "天", 1, 9999, "1"), ("hour", "点", 0, 23, hour), ("minute", "分", 0, 59, "0"))
        ) + "</div>")

    def tick(self, field: str, label: str, *, hint: str = "") -> str:
        checked = " checked" if self.get(field) == "true" else ""
        note = f'<br><span class="helper">{hint}</span>' if hint else ""
        return (f'<label class="checkbox-row"><input type="checkbox" name="{self.prefix}{field}" value="true"{checked} />'
                f"<span>{label}{note}</span></label>")

    def choose(self, field: str, label: str, options: Mapping[str, str], *, default: str = "", hint: str = "", names: str = "") -> str:
        chosen = self.get(field, default)
        if chosen and chosen not in options:
            options = {**options, chosen: "（已删掉，请重新选）"}
        marks = f' data-names="{names}"' if names else ""
        return self._label(label, f'<select name="{self.prefix}{field}"{marks}>' + "".join(
            f'<option value="{escape(key, quote=True)}"{" selected" if key == chosen else ""}>{escape(text)}</option>'
            for key, text in options.items()) + "</select>", hint)

    def pick(self, field: str, label: str, *, empty: str = "请选择", default: str = "", hint: str = "",
             extra: Mapping[str, str] | None = None) -> str:
        """Choose one other entry by its title."""
        kind, _ = REFERENCES[(self.kind, field)]
        same = self.number if kind == self.kind else 0
        options = {"": empty, **{str(key): f"{key} · {row_title(self.values, kind, key) or '还没起名'}"
                                 for key in self.rows[kind] if key != same}, **(extra or {})}
        return self.choose(field, label, options, default=default, hint=hint, names=kind)

    def refs(self, field: str, label: str, *, hint: str = "") -> str:
        """Choose any number of other entries. Without scripts it is a box for their numbers."""
        kind, shape = REFERENCES[(self.kind, field)]
        example = "2,3；4 表示要 2 和 3，或者只要 4" if shape == "routes" else "填编号，用逗号分开"
        return self.text(field, label, hint=hint, example=example, attributes=f' data-refs="{kind}" data-shape="{shape}"')

    def lines(self, field: str, label: str, columns: str, *, most: int, separator: str = "｜", hint: str = "", example: str = "") -> str:
        """Small tables kept as one line per row. ``columns`` tells the script which controls to draw."""
        return self.text(field, label, large=True, rows=2, hint=hint, example=example,
                         attributes=f' data-lines="{columns}" data-most="{most}" data-separator="{separator}"')


# ---------------------------------------------------------------- one entry of each kind
def _scene(row: _Fields, prefix: str) -> str:
    return (
        row.text("title", "名字", example="例如：旧钟楼外侧广场")
        + row.text("summary", "走进来时念给玩家听的描述", large=True, rows=4)
        + row.text("objective", "玩家来这里要弄清什么", large=True, rows=2)
        + row.text("keeper_notes", "只给主持人的提示", large=True)
        + row.choose("entry_policy", "什么时候能去", {
            "keeper": "由主持人临场决定", "open": "开场就能去", "clues": "拿到指定线索后能去"}, default="keeper")
        + _more("需要哪些线索才能去", row.refs("required_clues", "这些线索都要拿到")
                + row.refs("alternative_clue_routes", "再加上：下面任意一组", hint="上面选了“拿到指定线索后能去”才起作用。"),
                opened=row.any("required_clues", "alternative_clue_routes") or row.get("entry_policy") == "clues")
        + _more("随时间变化的现场", row.lines(
            "moments", "到了这个时间，在场的人会看到什么", "day,time,text", most=MAX_SCENE_MOMENTS,
            example="1｜17:20｜退潮后，桥墩露出一道白线。",
            hint="到时间后由主持人确认再发。关键线索不要只写在这里。"), opened=row.any("moments"))
        + row.tick("known_at_start", "一开场就让全桌知道有这个地方", hint="名字和描述会出现在玩家的“已知地点”里。")
    )


def _clue(row: _Fields, prefix: str) -> str:
    number = row.number
    last = last_edition(row.values, number)
    editions = "".join(
        _pair(row.number_box(f"insert_v{n}_day", f"第 {n} 版从第几天起", 1, 9999), row.clock(f"insert_v{n}_time", "几点起"))
        + row.text(f"insert_v{n}_text", f"第 {n} 版的内容", large=True) for n in range(3, last + 1))
    if last + 1 in EXTRA_EDITIONS:
        editions += (f'<button class="button-button ghost" type="submit" name="add_row" value="edition-{number}" '
                     f'formaction="{prefix}/expand#authoring-clue-{number}" formnovalidate>再加一版</button>')
    language = _more("外文资料（要翻译才看得懂）", _pair(
        row.text("insert_language", "是什么语言", example="例如：英语"),
        row.number_box("insert_minimum", "技能到多少能自己读懂", 1, 100),
    ) + row.refs("insert_interpreters", "哪些人物能帮忙翻译") + _pair(
        row.pick("insert_study_scene", "去哪里能查字典", empty="没有这种地方"),
        row.number_box("insert_study_minutes", "要查多少分钟", 1, 1440),
        row.choose("insert_study_difficulty", "查完要不要掷图书馆使用",
                   {"": "不用掷", "regular": "常规", "hard": "困难", "extreme": "极难"}),
        row.number_box("insert_study_extra_minutes", "没掷过时再查多少分钟", 1, 1440),
    ), opened=row.any("insert_language", "insert_minimum", "insert_interpreters", "insert_study_scene"))
    versions = _more("内容会变（值班表、公告牌）", _pair(
        row.number_box("insert_day", "新版从第几天起", 1, 9999), row.clock("insert_time", "几点起"))
        + row.text("insert_revised_text", "新版的内容", large=True)
        + row.pick("insert_observation_scene", "能回哪里再看", empty="每人只给一次",
                   hint="选了地点，换版后玩家可以回去再看一次，旧版也还在。") + editions,
        opened=row.any("insert_day", "insert_time", "insert_revised_text", "insert_observation_scene") or last > 2)
    insert = _more("夹在里面、要另外发现的一页", row.text("insert_title", "这一页叫什么", example="例如：日记夹层")
                   + row.text("insert_text", "这一页的内容", large=True)
                   + row.pick("insert_requires_clue", "还要先知道哪条线索", empty="不需要") + versions + language,
                   opened=row.any(*INSERT_FIELDS))
    return (
        row.text("title", "名字", example="例如：潮痕验票夹")
        + row.text("text", "发现后告诉玩家的内容", large=True, rows=4)
        + row.choose("core_clue_flag", "有多重要", {
            "true": "核心线索：没有它故事走不下去", "false": "普通线索：找不到也没关系"}, default="true",
            hint="核心线索要能在两个地方找到，免得卡关。")
        + _pair(row.pick("primary_scene", "在哪里能找到", default="1"),
                row.pick("alternate_scene", "另一个能找到的地方", empty="没有（只有普通线索可以）", default="2"))
        + _pair(row.text("primary_method", "怎么找到", large=True, rows=2, example="例如：检查验票夹的铅封"),
                row.text("alternate_method", "在那里怎么找到", large=True, rows=2, example="例如：问夜班管理员"))
        + row.text("fail_forward", "掷骰失败时怎么办", large=True, rows=2,
                   hint="失败也要给出方向，可以附带代价。", example="例如：还是找到了，但惊动了看守。")
        + _more("更多找到它的办法", row.lines("additional_sources", "还能在哪里、怎么找到", "scene,text",
                                              most=MAX_ADDITIONAL_CLUE_SOURCES, example="3｜询问夜班管理员"),
                opened=row.any("additional_sources"))
        + _more("交给玩家的原文（信件、抄本）", row.text(
            "player_handout", "玩家能反复翻看的内容", large=True, rows=5,
            hint=f"完整拿到线索的人会收到。最多 {MAX_CLUE_HANDOUT_LENGTH} 字。") + insert,
            opened=row.any("player_handout", *INSERT_FIELDS))
        + _more("让玩家回现场再查一次", row.pick("revisit_scene", "回哪里", empty="不需要")
                + row.text("revisit_prompt", "提醒玩家的问题", example="例如：风停时，玻璃背面还会起雾吗？",
                           hint="拿到这条线索、又知道那个地方的玩家才看得到。"),
                opened=row.any("revisit_scene", "revisit_prompt"))
    )


def _npc(row: _Fields, prefix: str) -> str:
    return (
        _pair(row.text("name", "名字"), row.text("role", "对外身份", example="例如：旅店账房"))
        + row.text("motive", "想要什么、知道什么（只给主持人）", large=True)
        + row.text("boundary", "不会轻易承认的事（只给主持人）", large=True, rows=2)
        + row.text("tells", "有人问就肯说的话（一行一句）", large=True, rows=3, example="例如：账本从不离开柜台，钥匙只有掌柜有。",
                   hint="AI 主持照这里回答，人物就不会一问三不知。别写秘密。")
        + _pair(row.pick("initial_scene", "一开始在哪里", empty="开团后由主持人安排",
                         hint="只是安排位置，要由主持人介绍后玩家才认识。"),
                row.text("initial_attitude", "表面上的态度（玩家看得到）", example="例如：客气但防备"))
        + render_npc_profile_editor(dict(row.values), row.number)
    )


def _schedule(row: _Fields, prefix: str) -> str:
    return (
        row.text("title", "这一步叫什么（只给主持人）", example="例如：账房去码头对账") + row.pick("npc", "谁")
        + _pair(row.pick("expected_origin_scene", "从哪里出发", empty="还没安排在场景里"), row.pick("target_scene", "去哪里"))
        + row.moment()
        + row.text("keeper_note", "为什么去、情况变了怎么办（只给主持人）", large=True, rows=2)
    )


def _branch(row: _Fields, kind: str, field_prefix: str) -> str:
    names = [field_prefix + name for name in ("track_key", "threshold", "below_note", "reached_note")]
    if not row.rows[kind] and not row.any(*names):
        return ""
    label = KIND_LABELS[kind]
    return _more(f"按{label}给主持人不同提示", _pair(
        row.pick(names[0], label, empty="不分"), row.number_box(names[1], "达到多少算到", 1, MAX_INVESTIGATOR_TRACK_VALUE))
        + row.text(names[2], "没到时提示", large=True, rows=2) + row.text(names[3], "到了时提示", large=True, rows=2),
        opened=row.any(*names))


def _timed(row: _Fields, prefix: str) -> str:
    personal = _more("私下问每个人的抉择", row.text(
        "memory_question", "开场时先问角色一件小事", large=True, rows=2, example="例如：你最后一次听见母亲叫你名字，是在哪里？",
        hint="玩家可以不答。发生这件事时，主持人决定要不要重新提起。整个剧本只能问一次。")
        + row.text("decision_group", "对应哪一组个人结局", hint="填“重大结果”里写的个人结局组名。",
                   attributes=f' list="ending-groups" data-group-limit="{MAX_PERSONAL_ENDING_GROUP}"')
        + row.refs("additional_decision_scenes", "分头行动时，还有哪些地点的人也会被问到"),
        opened=row.any("memory_question", "decision_group", "additional_decision_scenes"))
    return (
        row.text("title", "发生了什么（只给主持人）", example="例如：末班车进站")
        + row.moment(hour="0")
        + row.pick("scene", "在哪里发生", empty="请选择", extra={"table": "不限地点，全桌都会知道"})
        + row.text("keeper_note", "发生的条件、怎么描述（只给主持人）", large=True)
        + row.tick("clock_checkpoint", "到点先停下，处理完才能继续推进时间")
        + row.tick("individual_narration", "一个一个私下告诉在场的人")
        + personal + _branch(row, "track", "") + _branch(row, "shared", "shared_")
    )


def _search(row: _Fields, prefix: str) -> str:
    talk = _more("答应之前要先看到什么", row.pick("briefing_clue", "要先给他看", empty="不需要")
                 + row.refs("briefing_routes", "再加上：下面任意一组", hint="看过材料不等于答应，仍由主持人决定。")
                 + row.text("guarded_reply", "材料不够时他怎么说", large=True, rows=2)
                 + row.text("ready_reply", "材料够了他怎么说", large=True, rows=2)
                 + row.tick("requires_witnessed_promise", "要当面答应了才去",
                            hint="受托帮忙的人要勾选；他自己想去就不用。"),
                 opened=row.any("briefing_clue", "briefing_routes", "guarded_reply", "ready_reply", "requires_witnessed_promise"))
    approach = _more("他会主动来找玩家", row.text("approach_line", "开口第一句", large=True, rows=2)
                     + _pair(row.number_box("approach_wait_minutes", "条件齐了多少分钟后来找", 0, 10080),
                             row.text("approach_personal_stance", "只对有这种态度的人", example="可不填"))
                     + row.tick("approach_requires_kept_pledge", "只找对他守过约的调查员"),
                     opened=row.any("approach_line", "approach_wait_minutes", "approach_personal_stance", "approach_requires_kept_pledge"))
    when = _more("出发时间与回信", _pair(
        row.number_box("earliest_day", "最早第几天", 1, 9999), row.clock("earliest_time", "几点"),
        row.number_box("latest_day", "最晚第几天", 1, 9999), row.clock("latest_time", "几点"))
        + row.number_box("reply_delay_minutes", "办完后多少分钟才有回信", 0, 43200, hint="例如寄信等 18 小时，填 1080。")
        + row.text("midway_message", "路上捎回来的一句话", large=True, rows=2),
        opened=row.any("earliest_day", "earliest_time", "latest_day", "latest_time", "reply_delay_minutes", "midway_message"))
    chain = _more("接在另一次查访后面", _pair(
        row.pick("previous_search", "接在哪次后面", empty="不接"),
        row.choose("after_result", "那次怎样了才去", {
            "": "不限", "met": "那次查到了", "missed": "那次没查到", "either": "查完就去，不管结果"})),
        opened=row.any("previous_search", "after_result"))
    return (
        row.text("title", "名字", example="例如：账房去查旧账") + _pair(row.pick("npc", "谁去"), row.pick("partner", "谁陪着", empty="一个人去"))
        + _pair(row.pick("scene", "去哪里"), row.pick("clue", "查哪条线索", empty="不对应线索"))
        + row.text("assignment", "去做什么、什么情况下会去（只给主持人）", large=True)
        + _pair(row.text("skill", "掷什么技能", example="例如：图书馆使用"), row.number_box("skill_value", "技能值", 1, 99),
                row.choose("difficulty", "难度", {"regular": "常规", "hard": "困难", "extreme": "极难"}, default="regular"),
                row.choose("dice_modifier", "奖励骰或惩罚骰", {"0": "没有", "1": "奖励 1", "2": "奖励 2", "-1": "惩罚 1", "-2": "惩罚 2"}, default="0"),
                row.number_box("duration_minutes", "要多少分钟", 1, 1440, default="30"))
        + talk + when + chain + approach
    )


def _result(row: _Fields, prefix: str) -> str:
    consent = _more("要玩家自己说了算", row.tick("requires_player_declaration", "要有一名在场玩家亲口决定", hint="例如告别、离队。")
                    + row.tick("requires_scene_player_declarations", "要在场的每个人都亲口决定", hint="分头行动时，只问这个地点的人。")
                    + row.tick("requires_all_player_declarations", "要全队每个人都亲口决定", hint="例如一起乘船离开。只能勾其中一项。")
                    + row.text("personal_ending_group", "个人结局组", example="例如：潮边抉择",
                               hint="同组的几个结果，每位玩家选一个，只发给本人。", attributes=' data-ending-group'),
                    opened=row.any("requires_player_declaration", "requires_scene_player_declarations",
                                   "requires_all_player_declarations", "personal_ending_group"))
    return (
        row.text("title", "发生了什么", example="例如：救出守夜人") + row.pick("scene", "在哪里")
        + row.tick("anywhere", "在别处做成也算", hint="例如烧掉一封信。大家当时在哪儿，就在哪儿算。")
        + row.text("keeper_note", "看到什么才算（只给主持人）", large=True)
        + row.text("first_steps", "先要做到的事", large=True, rows=2, example="例如：让他想起等的是谁：小满、红头绳。他朝楼上喊了一声，小满从楼上走下来。",
                   hint="一行一件，没有就空着。冒号前面的话玩家会看到；后面列几个词，有人在那里说出或用上其中一个，就算做到。句号后面可以再写一句，做到的时候当场念给大家听。没做到以前，这件大事办不成。")
        + row.refs("required_clues", "确认前，在场的人要知道哪些线索")
        + _pair(row.pick("deadline_timed_event", "要赶在哪件事之前", empty="不限时间"),
                row.pick("reporter_npc", "谁能事后来报信", empty="只有亲眼看到才算"))
        + row.refs("ruled_out_by", "这些做成了，这一件就办不成")
        + consent
    )


def _track(row: _Fields, prefix: str) -> str:
    shared = row.kind == "shared"
    return (
        row.text("title", "名字", example="例如：警戒" if shared else "例如：潮引")
        + _pair(row.number_box("initial", "一开始是多少", 0, MAX_INVESTIGATOR_TRACK_VALUE, default="0"),
                row.number_box("maximum", "最多到多少", 1, MAX_INVESTIGATOR_TRACK_VALUE))
        + row.text("keeper_note", "什么时候加、满了会怎样（只给主持人）", large=True, rows=2)
        + (row.tick("public", "玩家也看得到", hint="不勾就只有主持人知道。") if shared else "")
    )


def _tie(row: _Fields, prefix: str) -> str:
    return (
        row.text("title", "名字", example="例如：失约的旧友")
        + row.text("motivation", "为什么来（发给本人）", large=True)
        + row.text("prior_knowledge", "本人早就知道的事（发给本人）", large=True)
        + row.text("keeper_note", "后面怎么回应（只给主持人）", large=True, rows=2)
        + _more("让个人计数从别的数字开始", _pair(
            row.pick("track_key", "哪一项", empty="不改"), row.number_box("initial", "从多少开始", 0, MAX_INVESTIGATOR_TRACK_VALUE)),
            opened=row.any("track_key", "initial"))
        + row.tick("repeatable", "可以好几个人一起选", hint="例如都是同校旧友。")
    )


def _ending(row: _Fields, prefix: str) -> str:
    split = _more("分头行动才能达成", row.refs("simultaneous_outcomes", "这几组结果要同时揭晓", hint="选 2–4 个，地点要不同。")
                  + row.pick("joint_outcome", "或者：现场这组做决定时", empty="不用")
                  + row.refs("joint_successes", "这些查访要查到") + row.refs("joint_failures", "这些查访要没查到"),
                  opened=row.any("simultaneous_outcomes", "joint_outcome", "joint_successes", "joint_failures"))
    return (
        _pair(row.text("title", "名字"), row.choose("outcome", "算什么结果", {
            "resolved": "解决了", "partial": "解决了一部分", "failed": "失败了", "abandoned": "主动放弃"}, default="resolved"))
        + row.text("epilogue", "念给玩家听的尾声", large=True, rows=5)
        + row.refs("required_clues", "要拿到哪些线索") + row.refs("required_outcomes", "要发生哪些重大结果")
        + _more("更多条件", row.refs("alternative_outcome_routes", "再加上：下面任意一组重大结果")
                + row.refs("excluded_outcomes", "发生了这些就不能用这个结局")
                + row.refs("required_timed_events", "这些定时事件要发生过")
                + row.number_box("recommendation_priority", "几个结局都符合时，排第几", 1, ROW_LIMITS["ending"], hint="数字小的先推荐。"),
                opened=row.any("alternative_outcome_routes", "excluded_outcomes", "required_timed_events", "recommendation_priority"))
        + split
        + _more("个人后日谈与下一场的引子", row.lines(
            "personal_afterwords", "给做过某个决定的人单独一段", "result,text", most=MAX_ENDING_AFTERWORDS,
            example="2｜次日，你收到那封迟来的回信。", hint="主持人选用后才会发给本人。")
            + row.text("follow_up", "下一场的引子", large=True, rows=2)
            + row.text("keeper_notes", "只给主持人的话", large=True, rows=2),
            opened=row.any("personal_afterwords", "follow_up", "keeper_notes"))
    )


_ROWS = {"scene": _scene, "clue": _clue, "npc": _npc, "schedule": _schedule, "timed": _timed, "search": _search,
         "result": _result, "track": _track, "shared": _track, "tie": _tie, "ending": _ending}
_COUNTED = {"clue": "条", "npc": "位", "schedule": "段", "timed": "件", "search": "次", "tie": "份"}
_INTRO = {
    "scene": "至少两个。排在最前面的是开场地点。",
    "clue": "玩家靠线索往前走。核心线索要能在两个地方找到。",
    "npc": "谁在这个故事里，想要什么，不肯说什么。",
    "ending": "写几种可能的收尾。到时候由主持人挑。",
    "schedule": "人物几点从哪里去哪里。到点会提醒主持人，不会自己动。",
    "timed": "到了某个时间会发生的事。到点会提醒主持人，由主持人决定要不要发布。",
    "search": "玩家可以托人物去查一件事，由他掷骰，查完回来报信。",
    "result": "会影响结局的大事，例如救出某人。由主持人确认发生了才算。",
    "track": "每位调查员各记各的数，例如“潮引”。只有本人看得到。",
    "shared": "整桌共用的一个数，例如“警戒”。",
    "tie": "每位玩家可以选一份只有自己知道的来历。",
}


def _group(kind: str, values: Mapping[str, str], rows: Mapping[str, list[int]], prefix: str, opened: tuple[str, int] | None) -> str:
    label, numbers, cards, blank_open = KIND_LABELS[kind], rows[kind], [], False
    for number in numbers:
        row = _Fields(values, rows, kind, number)
        title = row_title(values, kind, number)
        blank = not title and not any(values.get(f"{kind}_{number}_{field}") for field in ROW_FIELDS[kind])
        show = opened == (kind, number) or (blank and not blank_open and kind in {"scene", "clue", "npc", "ending"})
        blank_open = blank_open or blank
        first = kind == "scene" and number == numbers[0]
        tools = ("" if first or kind != "scene" else
                 f'<button class="button-button ghost" type="submit" name="add_row" value="first-scene-{number}" '
                 f'formaction="{prefix}/expand#authoring-scene-{number}" formnovalidate>改成开场地点</button>')
        tools += (f'<button class="button-button danger" type="submit" name="add_row" value="drop-{kind}-{number}" '
                  f'formaction="{prefix}/expand#authoring-{kind}" formnovalidate'
                  f'{"" if blank else " data-confirm"}>删掉这条</button>')
        cards.append(
            f'<details class="keeper-tool scenario-row" id="authoring-{kind}-{number}"{" open" if show else ""}>'
            f'<summary><span class="row-number">{number}</span><strong data-title-of="{kind}-{number}">{escape(title or "还没起名")}</strong>'
            + ('<span class="tag">开场地点</span>' if first else "")
            + f'</summary><div class="keeper-tool-body form-stack">{_ROWS[kind](row, prefix)}<div class="toolbar">{tools}</div></div></details>')
    spare = next((key for key in range(1, ROW_LIMITS[kind] + 1) if key not in numbers), None)
    add = (f'<button class="button-button secondary" type="submit" name="add_row" value="{kind}" '
           f'formaction="{prefix}/expand#authoring-{kind}-{spare}" formnovalidate>＋ 加一{_COUNTED.get(kind, "个")}{label}</button>' if spare
           else f'<p class="helper">最多 {ROW_LIMITS[kind]} 个，已经加满了。</p>')
    return (f'<section class="scenario-group" id="authoring-{kind}"><h2>{label}</h2><p class="helper">{_INTRO[kind]}</p>'
            f'{"".join(cards)}{add}</section>')


def _story(values: Mapping[str, str], rows: Mapping[str, list[int]]) -> str:
    field = _Fields(values, rows)
    eras = {"": "不建议", **{era.value: label for era, label in CAMPAIGN_ERA_LABELS.items()}}
    rules = {"": "不建议", InvestigationRule.STANDARD.value: investigation_rule_label(InvestigationRule.STANDARD),
             InvestigationRule.WIDE.value: WIDE_LABEL}
    rest = ('<label>同伴轻伤后要不要休息<select name="suggested_companion_rest"><option value="">不建议</option>'
            + rest_rule_options(values.get("suggested_companion_rest", "")) + "</select></label>")
    calendar = (f'<label>第 1 天是哪天<input type="date" name="suggested_opening_date" '
                f'value="{escape(values.get("suggested_opening_date", ""), quote=True)}" /></label>')
    suggested = ("suggested_campaign_era", "suggested_investigation_rule", "suggested_companion_rest",
                 "suggested_opening_date", "suggested_opening_time")
    return (
        '<section class="surface form-stack" id="authoring-details">'
        + field.text("title", "剧本名字", example="例如：最后一班空车")
        + field.text("hook", "开场时念给玩家听的委托", large=True, rows=5, hint="玩家一进来就会看到这段。")
        + field.text("keeper_truth", "真相：到底发生了什么（只给主持人）", large=True, rows=8)
        + _more("建议的开团设置", _pair(
            field.choose("suggested_campaign_era", "故事时代", eras), calendar, field.clock("suggested_opening_time", "几点开场"),
            field.choose("suggested_investigation_rule", "大成功和大失败怎么算", rules), rest)
            + '<p class="helper">开团时会按这里预填，主持人可以改。</p>', opened=field.any(*suggested))
        + "</section>"
    )


def _travel(values: Mapping[str, str], rows: Mapping[str, list[int]]) -> str:
    field = _Fields(values, rows)
    return ('<section class="surface">' + _more("路上要多久", field.lines(
        "travel_estimates_text", "从哪里到哪里，大约多少分钟", "scene,scene,minutes", most=MAX_TRAVEL_ESTIMATES, separator=",",
        example="1,2,25", hint="只算单程，回程要另填。主持人推进时间时会用来参考。"), opened=field.any("travel_estimates_text"))
        + "</section>")


def _problems(problems: list[Problem]) -> str:
    if not problems:
        return ""
    items = "".join(f'<li>{escape(item.text)}'
                    + (f' <a href="#{item.anchor}">去改</a>' if item.anchor else "") + "</li>" for item in problems)
    return f'<section class="detail-error" role="alert"><h2>还差一点</h2><ul>{items}</ul></section>'


def _follow_up_tab(source: SessionState, values: dict[str, str], cards: list[dict[str, Any]], prefix: str) -> str:
    return (
        '<section class="surface form-stack" id="authoring-party"><h2>谁参加下一场</h2>'
        '<p class="helper">人物卡、伤势、物品和成长都从上一场带过来。时代和检定约定也沿用上一场。</p>'
        + render_follow_up_roster(source, imported_cards=cards, form_values=values) + render_follow_up_time_notice(source)
        + '<input type="hidden" name="carryover_confirmed" value="true" />'
        + f'<button class="button-button large" type="submit" formaction="{prefix}/create">用这个剧本开下一场</button></section>'
    )


def render_editor(
    values: dict[str, str], cards: list[dict[str, Any]], *, preview: ScenarioScaffold | None = None,
    problems: list[Problem] | None = None, status: int = 200, follow_up_source: SessionState | None = None, notice: str = "",
    expanded_row: tuple[str, int] | None = None,
) -> HTMLResponse:
    prefix = editor_prefix(follow_up_source)
    rows: dict[str, list[int]] = {}
    for kind in ROW_FIELDS:
        try:
            rows[kind] = editor_row_keys(kind, values)
        except ValueError:
            rows[kind] = editor_row_keys(kind, {**values, f"{kind}_order": ""})

    def groups(*kinds: str) -> str:
        return "".join(_group(kind, values, rows, prefix, expanded_row) for kind in kinds)

    def filled(*kinds: str) -> int:
        return sum(bool(row_title(values, kind, number)) for kind in kinds for number in rows[kind])

    tabs = [
        PageTab("story", "故事", _story(values, rows)),
        PageTab("scenes", f"场景 {filled('scene') or ''}".strip(), groups("scene") + _travel(values, rows)),
        PageTab("clues", f"线索 {filled('clue') or ''}".strip(), groups("clue")),
        PageTab("people", f"人物 {filled('npc') or ''}".strip(), groups("npc")),
        PageTab("endings", f"结局 {filled('ending') or ''}".strip(), groups("ending")),
        PageTab("time", f"时间线 {filled('schedule', 'timed', 'search') or ''}".strip(), groups("timed", "schedule", "search")),
        PageTab("extras", f"进阶 {filled('result', 'track', 'shared', 'tie') or ''}".strip(), groups("result", "tie", "track", "shared")),
    ]
    if follow_up_source is not None:
        tabs.append(PageTab("party", "队伍与开场", _follow_up_tab(follow_up_source, values, cards, prefix)))
    if preview is not None:
        tabs.append(PageTab("manual", "主持手册", render_run_sheet(preview)))
    hidden = {
        "workcopy_id": values.get("workcopy_id", ""), "workcopy_revision": values.get("workcopy_revision", "0"),
        **({"expected_state_version": values.get("expected_state_version", str(follow_up_source.state_version))}
           if follow_up_source else {"start_request_id": values.get("start_request_id", "")}),
        **{f"{kind}_order": ",".join(map(str, numbers)) for kind, numbers in rows.items()},
    }
    title = values.get("title", "").strip()
    saved = values.get("workcopy_revision", "0") != "0"
    query = f'?session_id={quote(follow_up_source.session_id, safe="")}' if follow_up_source else ""
    start = ("" if follow_up_source is not None else
             f'<button type="submit" class="button-button" formaction="{prefix}/start" formnovalidate>用它开团</button>')
    context = (f'接在《{escape(follow_up_source.scenario.title)}》后面的一场。' if follow_up_source else "")
    body = (
        f'<header class="page-head"><h1>{escape(title or "新剧本")}</h1>'
        f'<p>{context}写到哪算哪，会自动存成草稿。写完点“检查并预览”，会告诉你还差什么。</p></header>'
        + (f'<section class="notice-panel success" data-flash><p>{escape(notice)}</p></section>' if notice else "")
        + _problems(problems or [])
        + f'<form class="scenario-form" id="scenario-form" action="{prefix}/preview#manual" method="post" novalidate '
        f'data-no-draft data-autosave="{prefix}/workcopies/save" data-autosave-id="workcopy_id" '
        f'data-autosave-revision="workcopy_revision" data-autosave-home="{LIBRARY}/" data-autosave-query="{escape(query, quote=True)}">'
        + "".join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}" />' for name, value in hidden.items())
        + '<datalist id="ending-groups"></datalist>'
        '<div class="scenario-bar">'
        '<button class="button-button secondary" type="submit" formnovalidate>检查并预览</button>' + start
        + f'<button type="submit" class="button-button ghost" formaction="{prefix}/workcopies/save" formnovalidate>保存草稿</button>'
        f'<button type="submit" class="button-button ghost" formaction="{prefix}/workcopies/copy" formnovalidate>另存一份</button>'
        f'<button type="submit" class="button-button ghost" formaction="{prefix}/export" formnovalidate data-full-load>下载剧本文件</button>'
        f'<a class="button-link ghost" href="{escape(library_href(follow_up_source), quote=True)}">我的剧本</a>'
        f'<span class="helper" id="autosave-status" role="status">{"草稿已保存" if saved else "开始写就会自动保存"}</span></div>'
        + render_tabs(tabs, group_id="scenario-tabs", label="剧本分区", default="manual" if preview is not None else "story")
        + "</form>"
    )
    return scenario_shell(body, title=title or "新剧本", status=status, source=follow_up_source)


def render_library(items: list[SavedScenarioWorkCopy], *, source: SessionState | None, shelf: str, error: str = "", status: int = 200, reading: str = "") -> HTMLResponse:
    prefix, suffix = editor_prefix(source), f'?session_id={quote(source.session_id, safe="")}' if source else ""

    def when(value: datetime) -> str:
        return local_time(value.isoformat())

    drafts = "".join(
        f'<article class="list-card"><div class="list-head"><h3>{escape(item.title)}</h3><span class="list-meta">{when(item.updated_at)}</span></div>'
        f'<div class="toolbar"><a class="button-link" href="{LIBRARY}/{item.draft_id}{suffix}">继续写</a>'
        + ("" if source else f'<a class="button-link secondary" href="/app/setup?scenario_template=draft:{item.draft_id}">用它开团</a>')
        + f'<a class="button-link ghost" href="{LIBRARY}/{item.draft_id}/export" download>下载备份</a>'
        f'<form method="post" action="{LIBRARY}/{item.draft_id}/delete{suffix}">'
        '<button class="button-button ghost" type="submit" data-confirm>删掉</button></form></div></article>'
        for item in items)
    samples = "" if source else (
        '<section class="surface"><h2>从现成的剧本改起</h2><p class="helper">打开后是你自己的一份，怎么改都不影响原来的。</p><div class="toolbar">'
        + "".join(f'<a class="button-link secondary" href="/app/scenarios/examples/{key}">{name}</a>' for key, name in (
            ("last-empty-car", "最后一班空车"), ("missing-rainfall", "缺席的雨量"),
            ("three-minute-tide", "逆流三分钟"), ("last-goodnight", "同一声晚安"), ("sixty-second-slippers", "第六十二双拖鞋"), ("cold-store-three", "三号冷库"))) + "</div></section>")
    context = f'<p>给《{escape(source.scenario.title)}》写下一场。</p>' if source else "<p>自己写剧本，或拿现成的改。写好就能开团。</p>"
    body = (
        f'<header class="page-head"><h1>我的剧本</h1>{context}'
        f'<div class="toolbar"><a class="button-link" href="{prefix + ("/new" if source is None else "")}">写一个新的</a></div></header>'
        + (f'<section class="detail-error" role="alert"><h2>没有导入</h2><p>{escape(error)}</p></section>' if error else "")
        + '<section class="surface"><h2>你写的</h2><div class="card-list">'
        + (drafts or '<p class="empty">还没有剧本。开始写之后会自动出现在这里。</p>') + "</div></section>" + reading + samples
        + '<section class="surface"><h2>导入剧本文件</h2>'
        f'<form class="form-stack" method="post" action="{prefix}/import" enctype="multipart/form-data">'
        '<label>从这里下载过的剧本（.json 或 .cocdraft）<input type="file" name="scenario_file" accept=".json,.cocdraft,application/json" required /></label>'
        '<button class="button-button secondary" type="submit">导入</button></form>'
        f'<p class="helper">剧本里有真相，别发给玩家。{shelf}</p></section>'
    )
    return scenario_shell(body, title="我的剧本", status=status, source=source)
