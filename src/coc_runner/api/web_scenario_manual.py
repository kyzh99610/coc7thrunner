"""The Keeper's manual: a whole scenario on one page, in the order it is needed at the table."""
from __future__ import annotations

from collections.abc import Iterable
from html import escape

from coc_runner.api.web_authored_npc_investigation import render_npc_investigation_run_sheet
from coc_runner.api.web_authored_npc_schedule import render_schedule_run_sheet
from coc_runner.api.web_campaign_settings import investigation_rule_label
from coc_runner.api.web_case_ties import render_case_tie_options
from coc_runner.api.web_clue_handouts import render_clue_handout, render_insert_preview
from coc_runner.api.web_companion_care import REST_LABELS
from coc_runner.api.web_scenario_npc_profile import render_npc_profile_summary
from coc_runner.api.web_timed_plot import render_timed_plot_run_sheet
from coc_runner.application.scenario_playability import playability
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS
from coc_runner.domain.models import ScenarioClue, ScenarioConclusion, ScenarioNPC, ScenarioScaffold, ScenarioScene
from coc_runner.domain.scenario_handouts import authored_clue_handouts, authored_inserts
from coc_runner.domain.scenario_resolution import unconditional_first_choice
from coc_runner.domain.what_it_takes import first_steps


OUTCOMES = {"resolved": "解决了", "partial": "解决了一部分", "failed": "失败了", "abandoned": "主动放弃"}


def _facts(rows: Iterable[tuple[str, str]]) -> str:
    body = "".join(f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>" for label, value in rows if value)
    return f'<dl class="manual-facts">{body}</dl>' if body else ""


def _names(ids: Iterable[str], titles: dict[str, str]) -> str:
    return "、".join(titles.get(key, key) for key in ids)


def _any_of(routes: Iterable[Iterable[str]], titles: dict[str, str]) -> str:
    return " 或 ".join(f"（{_names(route, titles)}）" for route in routes)


def _scene_entry(scenario: ScenarioScaffold, scene: ScenarioScene, clue_titles: dict[str, str]) -> str:
    if scene.scene_id == scenario.start_scene_id:
        return "开场就在这里"
    if scene.revealed:
        return "玩家已经知道，随时能去"
    if scene.entry_policy == "open":
        return "开场就能去"
    ways = []
    if scene.entry_clue_ids or scene.entry_clue_routes:
        need = [f"拿到{_names(scene.entry_clue_ids, clue_titles)}"] if scene.entry_clue_ids else []
        if scene.entry_clue_routes:
            need.append(f"拿到任意一组：{_any_of(scene.entry_clue_routes, clue_titles)}")
        ways.append("，并且".join(need))
    ways += [f"“{beat.title}”完成之后" for beat in scenario.beats
             if any((reveal.scene_id or reveal.scene_ref) == scene.scene_id
                    for consequence in beat.consequences for reveal in consequence.reveal_scenes)]
    return "；或者".join(ways) or "由你决定"


def _clue_card(clue: ScenarioClue, sources: str, extras: str) -> str:
    kind = ('<span class="tag warn">核心线索</span>' if clue.core_clue_flag else '<span class="tag">普通线索</span>')
    return (
        f'<article class="list-card"><div class="list-head"><h4>{escape(clue.title)}</h4>{kind}</div><p>{escape(clue.text)}</p>{extras}'
        + _facts([("怎么找到", sources), ("检定没过怎么办", clue.fail_forward_text or ("" if clue.core_clue_flag else "由你决定，不影响故事往前走"))])
        + "</article>"
    )


def _npc_card(npc: ScenarioNPC, places: dict[str, str]) -> str:
    return (
        f'<article class="list-card"><h4>{escape(npc.name)}</h4><p class="helper">{escape(npc.role or "")}</p>'
        + _facts([("一开始在", places.get(npc.initial_scene_id or "", "由你安排")),
                  ("表面态度", "" if npc.initial_attitude == "neutral" else npc.initial_attitude)])
        + "".join(f'<p class="keeper-only">{escape(note)}</p>' for note in npc.keeper_notes)
        + (f'<p class="keeper-only">有人问就肯说：{escape("".join(f"“{line}”" for line in npc.tells))}</p>' if npc.tells else "")
        + (render_npc_profile_summary(npc.combat_profile) if npc.combat_profile else "") + "</article>"
    )


def _ending_card(
    ending: ScenarioConclusion, clues: dict[str, str], results: dict[str, str], events: dict[str, str], searches: dict[str, str],
) -> str:
    split = f"{_names(ending.simultaneous_beat_ids, results)}（分头行动，同时揭晓）" if ending.simultaneous_beat_ids else ""
    fronts = ""
    if ending.joint_fronts:
        others = "、".join(f"{searches[key]}{'要查到' if result == 'met' else '要没查到'}" for key, result in ending.joint_fronts.searches.items())
        fronts = f"确认“{results[ending.joint_fronts.scene_beat_id]}”的同时，{others}"
    needs = _facts([
        ("要拿到", _names(ending.required_discovered_clue_ids, clues)), ("要发生", _names(ending.required_completed_beat_ids, results)),
        ("还要任意一组", _any_of(ending.alternative_keeper_outcome_routes, results)), ("分头达成", split), ("两边同时", fronts),
        ("要发生过的定时事件", _names(ending.required_narrated_timed_plot_ids, events)),
        ("发生了就不能用", _names(ending.excluded_keeper_outcome_ids, results)),
        ("推荐顺序", f"第 {ending.recommendation_priority}" if ending.recommendation_priority else ""),
        ("下一场的引子", ending.public_follow_up_hook or ""),
    ]) or '<p class="helper">没有前提，随时能选。</p>'
    return (
        f'<article class="list-card"><div class="list-head"><h4>{escape(ending.title)}</h4><span class="tag">{OUTCOMES[ending.outcome.value]}</span></div>'
        f'<p class="read-aloud">{escape(ending.public_epilogue)}</p>{needs}'
        + "".join(f'<p class="keeper-only">只给选了“{escape(results[key])}”的人：{escape(text)}</p>' for key, text in ending.afterword_by_beat_id.items())
        + "".join(f'<p class="keeper-only">{escape(note)}</p>' for note in ending.keeper_notes) + "</article>"
    )


def _results(scenario: ScenarioScaffold, places: dict[str, str], clues: dict[str, str]) -> str:
    people = {npc.npc_id: npc.name for npc in scenario.npcs}
    plans = {plan.plan_id: plan for plan in scenario.timed_plot}
    cards = []
    for beat in scenario.beats:
        if (outcome := beat.keeper_outcome) is None:
            continue
        deadline = plans.get(outcome.deadline_timed_plot_id or "")
        shut = {one.beat_status_is.beat_id for one in (beat.block_conditions.any_of if beat.block_conditions else []) if one.beat_status_is}
        consent = ("全队每个人都要亲口决定" if outcome.requires_all_player_declarations
                   else "在场的每个人都要亲口决定" if outcome.requires_scene_player_declarations
                   else "要有一名在场玩家亲口决定" if outcome.requires_player_declaration else "")
        cards.append(
            f'<article class="list-card"><h4>{escape(beat.title)}</h4><p class="keeper-only">{escape(outcome.keeper_note)}</p>'
            + _facts([
                ("在哪里", f"在哪儿都算，多半是{places[outcome.scene_id]}" if outcome.anywhere else places[outcome.scene_id]), ("在场的人要知道", _names(outcome.required_evidence_clue_ids, clues)),
                ("先要做到", "；".join(f"{step.what}（{'、'.join(step.words)}）{f'，{step.then}' if step.then else ''}".rstrip("。") for step in first_steps(outcome.first_steps))),
                ("要赶在", f"“{deadline.title}”之前（第 {deadline.game_day} 天 {deadline.minute_of_day // 60:02d}:{deadline.minute_of_day % 60:02d}）" if deadline else ""),
                ("谁说了算", consent),
                ("这些做成了就办不成", "、".join(one.title for one in scenario.beats if shut and one.beat_id in shut)),
                ("个人结局组", f"{outcome.personal_ending_group}（每人各选各的）" if outcome.personal_ending_group else ""),
                ("能事后报信", people.get(outcome.reporter_npc_id or "", "")),
            ]) + "</article>")
    return "".join(cards)


def render_run_sheet(scenario: ScenarioScaffold, *, session_id: str | None = None) -> str:
    draft = scenario.authoring_source
    places = {scene.scene_id: scene.title for scene in scenario.scenes}
    clues = {clue.clue_id: clue.title for clue in scenario.clues}
    results = {beat.beat_id: beat.title for beat in scenario.beats}
    events = {plan.plan_id: plan.title for plan in scenario.timed_plot}
    searches = {plan.plan_id: plan.title for plan in scenario.npc_investigation_plans}
    handouts, inserts = authored_clue_handouts(scenario), authored_inserts(scenario)
    sources, moments, revisits = {}, {}, {}
    truth = draft.keeper_truth if draft else ""
    if draft:
        titles = {scene.key: scene.title for scene in draft.scenes}
        sources = {f"{scenario.scenario_id}.clue.{clue.key}": "；".join(f"{titles[key]}：{method}" for key, method in clue.source_pairs)
                   for clue in draft.clues}
        moments = {f"{scenario.scenario_id}.scene.{place.key}": "".join(
            f"<li>第 {m.starts.day} 天 {m.starts.time} 起：{escape(m.description)}</li>" for m in place.moments)
            for place in draft.scenes if place.moments}
        for clue in draft.clues:
            if clue.revisit_scene:
                revisits.setdefault(f"{scenario.scenario_id}.scene.{clue.revisit_scene}", []).append(
                    f"<p>拿到“{escape(clue.title)}”的人可以回来再查：{escape(clue.revisit_prompt)}</p>")

    sections: list[tuple[str, str, str]] = []

    def add(key: str, title: str, body: str) -> None:
        if body:
            sections.append((key, title, body))

    suggested = _facts([
        ("时代", CAMPAIGN_ERA_LABELS[draft.suggested_campaign_era] if draft and draft.suggested_campaign_era else ""),
        ("第 1 天", " ".join(part for part in (draft.suggested_opening_date, draft.suggested_opening_time) if part) if draft else ""),
        ("大成功和大失败", investigation_rule_label(draft.suggested_investigation_rule) if draft and draft.suggested_investigation_rule else ""),
        ("同伴轻伤休息", REST_LABELS[draft.suggested_companion_rest] if draft and draft.suggested_companion_rest else ""),
    ])
    add("opening", "开场", f'<h3>念给玩家听</h3><p class="read-aloud">{escape(scenario.hook)}</p>'
        + (f'<h3>真相</h3><p class="keeper-only">{escape(truth)}</p>' if truth else "")
        + (f"<h3>建议的设置</h3>{suggested}" if suggested else ""))
    if draft and draft.case_ties:
        add("ties", "每个人的来历", '<p class="helper">开始前让玩家各挑一份，只有本人看得到。</p>' + render_case_tie_options(draft))
    if draft and not session_id and (advice := playability(draft)):
        add("advice", f"开团前看一眼（{len(advice)} 处）", '<p class="helper">不改也能玩。改了，玩家少卡壳，AI 主持也少现编。</p><ul>'
            + "".join(f"<li><strong>{escape(one.where)}</strong>：{escape(one.what)}</li>" for one in advice) + "</ul>")
    for index, scene in enumerate(scenario.scenes, 1):
        residents = "、".join(npc.name for npc in scenario.npcs if npc.initial_scene_id == scene.scene_id)
        cards = "".join(
            _clue_card(clue, sources.get(clue.clue_id, "；".join(clue.alternate_paths)),
                       render_clue_handout(handouts.get(clue.clue_id), keeper_preview=True) + render_insert_preview(inserts.get(clue.clue_id)))
            for clue in scenario.clues if clue.clue_id in scene.linked_clue_ids)
        add(f"scene-{index}", scene.title,
            f'<p class="read-aloud">{escape(scene.summary)}</p>'
            + _facts([("什么时候能来", _scene_entry(scenario, scene, clues)),
                      ("要弄清", "；".join(item.text for item in scene.scene_objectives)), ("这里有谁", residents)])
            + "".join(f'<p class="keeper-only">{escape(note)}</p>' for note in scene.keeper_notes if note and note != truth)
            + (f"<h4>随时间变化</h4><ul>{moments[scene.scene_id]}</ul>" if scene.scene_id in moments else "")
            + "".join(revisits.get(scene.scene_id, []))
            + (f'<div class="card-list">{cards}</div>' if cards else ""))
    add("people", "人物", '<div class="card-list">' + "".join(_npc_card(npc, places) for npc in scenario.npcs) + "</div>" if scenario.npcs else "")
    travel = ""
    if draft and draft.travel_estimates:
        titles = {scene.key: scene.title for scene in draft.scenes}
        travel = "<h3>路上要多久</h3><ul>" + "".join(
            f"<li>{escape(titles[row.origin_scene])} → {escape(titles[row.destination_scene])}：{row.estimated_minutes} 分钟</li>"
            for row in draft.travel_estimates) + "</ul>"
    add("time", "时间线", render_timed_plot_run_sheet(scenario) + render_schedule_run_sheet(scenario)
        + render_npc_investigation_run_sheet(scenario, session_id=session_id) + travel)
    counters = ""
    if draft:
        for title, tracks, note in (("个人计数", draft.investigator_tracks, "只有本人看得到"), ("全桌计数", draft.shared_tracks, "")):
            if tracks:
                counters += f"<h3>{title}</h3><ul>" + "".join(
                    f"<li><strong>{escape(track.title)}</strong> {track.initial} / {track.maximum}"
                    f" · {note or ('玩家看得到' if getattr(track, 'public', False) else '只有你看得到')}"
                    + (f'<p class="keeper-only">{escape(track.keeper_note)}</p>' if track.keeper_note else "") + "</li>"
                    for track in tracks) + "</ul>"
    add("counters", "计数", counters)
    outcome_cards = _results(scenario, places, clues)
    add("results", "重大结果", f'<div class="card-list">{outcome_cards}</div>' if outcome_cards else "")
    shadow = unconditional_first_choice(scenario.conclusions)
    warning = (f'<p class="notice warn">“{escape(shadow.title)}”没有任何前提，排在它后面的结局永远轮不到推荐。把它排到最后，或者不排顺序。</p>' if shadow else "")
    add("endings", "结局", warning + '<div class="card-list">' + "".join(
        _ending_card(ending, clues, results, events, searches) for ending in scenario.conclusions) + "</div>" if scenario.conclusions else "")
    contents = "".join(f'<a href="#manual-{key}">{escape(title)}</a>' for key, title, _ in sections)
    return (f'<div class="manual"><nav class="manual-contents" aria-label="手册目录">{contents}</nav><div class="manual-body">'
            + "".join(f'<section class="surface" id="manual-{key}"><h2>{escape(title)}</h2>{body}</section>' for key, title, body in sections)
            + "</div></div>")
