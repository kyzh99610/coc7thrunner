from __future__ import annotations

from collections import Counter, defaultdict
from html import escape

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.auto_table import still_to_do
from coc_runner.domain.investigator_location import (
    can_confirm_local_outcome_during_conflict, investigator_scene, present_investigators_at_scene,
)
from coc_runner.domain.joint_resolution import FrontProgress, assess_fronts
from coc_runner.domain.models import ParticipantKind, SessionState
from coc_runner.domain.personal_decision import ANSWER_TO, matches_decision
from coc_runner.domain.scenario_beat_outcome import (
    KEEPER_OUTCOME_REPORT_KEY,
    action_confirms_beat,
    human_declaration_seats,
    investigator_personal_ending_choices,
    is_authenticated_player_declaration,
    is_ruled_out,
    keeper_confirmed_beat_ids,
    keeper_outcome_deadline,
    keeper_outcome_deadline_blocker,
    outcome_place,
    keeper_outcome_evidence_sources,
    keeper_outcome_reporter_available,
    requires_keeper_outcome,
    scene_human_declaration_seats,
)
from coc_runner.domain.scenario_pressure import scenario_pressure
from coc_runner.domain.what_it_takes import first_steps


def render_joint_progress(
    session: SessionState, progress: tuple[FrontProgress, ...], *, before_ruling: bool = False,
) -> str:
    if not progress:
        return ""
    plans = {plan.plan_id: plan for plan in session.scenario.npc_investigation_plans}
    people = {npc.npc_id: npc.name for npc in session.scenario.npcs}
    places = {scene.scene_id: scene.title for scene in session.scenario.scenes}
    items = []
    for row in progress:
        plan = plans[row.plan_id]
        label = f"{places[plan.scene_id]} · {people[plan.npc_id]} · {plan.title}"
        requirement = "" if before_ruling else ("要掷过，" if row.required_success else "要没掷过，")
        items.append(f"<li>{escape(label)}：{requirement}{escape(row.status)}</li>")
    hint = ("想让同伴一起，要先派他出去，再决定这里的事。"
            if before_ruling else "")
    return (f'<p><strong>同伴在别处查的事也算数。</strong>{hint}</p><ul>{"".join(items)}</ul>'
            '<a href="#keeper-npc-investigation">看同伴查得怎样</a>')


def _joint_reminder(session: SessionState, beat_id: str) -> str:
    rows = {}
    reminders = []
    for ending in session.scenario.conclusions:
        if beat_id in ending.simultaneous_beat_ids:
            reminders.append(f'<p class="helper">想走到「{escape(ending.title)}」，请用「分头同时揭晓」。'
                             '在这里先选了，就不能再和别处一起揭晓。</p>')
        fronts = ending.joint_fronts
        if fronts and fronts.scene_beat_id == beat_id:
            for row in assess_fronts(session, fronts):
                rows.setdefault(row.plan_id, row)
    return "".join(reminders) + render_joint_progress(session, tuple(rows.values()), before_ruling=True)


def render_keeper_beat_outcome_fields(session: SessionState) -> str:
    beats = [beat for beat in session.scenario.beats if requires_keeper_outcome(session, beat)]
    if not beats:
        return ""
    has_scene_outcomes = any(beat.keeper_outcome is not None for beat in beats)
    pending_actions = inspect_player_turn(session).source_actions if has_scene_outcomes else ()
    pending_by_scene = Counter(
        investigator_scene(session, action.actor_id).scene_id
        for action in pending_actions
    )
    confirmed = keeper_confirmed_beat_ids(session)
    personal_choices = investigator_personal_ending_choices(session)
    personal_pending: dict[str, set[str]] = defaultdict(set)
    for action in pending_actions:
        if is_authenticated_player_declaration(session, action) and ANSWER_TO not in action.structured_action:
            personal_pending[investigator_scene(session, action.actor_id).scene_id].add(action.actor_id)
    available = {
        *session.progress_state.unlocked_beats,
        *session.progress_state.completed_beats,
        session.progress_state.current_beat,
    }
    options = ['<option value="">没有，只发叙述</option>']
    ready: list[str] = []
    waiting: list[str] = []
    npc_names = {npc.npc_id: npc.name for npc in session.scenario.npcs}
    clue_titles = {clue.clue_id: clue.title for clue in session.scenario.clues}
    actor_names = {person.actor_id: person.display_name for person in session.participants}
    human_seats = human_declaration_seats(session)
    report_option_present = False
    for beat in beats:
        title = escape(beat.title)
        outcome = beat.keeper_outcome
        if beat.beat_id in confirmed:
            receipt = next((
                report for action in session.authoritative_actions
                if action_confirms_beat(session, action, beat.beat_id)
                and isinstance(report := action.structured_action.get(KEEPER_OUTCOME_REPORT_KEY), dict)
            ), None)
            details = ""
            if receipt is not None:
                reporter = npc_names.get(str(receipt.get("reporter_npc_id") or ""), "某个人物")
                receiver = actor_names.get(str(receipt.get("receiver_actor_id") or ""), "历史接收者")
                note = str(receipt.get("keeper_note") or "")
                details = (f'<p class="keeper-only">{escape(reporter)}告诉了{escape(receiver)}'
                           f" · {escape(note)}</p>")
            waiting.append(f"<li>{title}：已经发生{details}</li>")
            continue
        legacy = beat.beat_id in session.progress_state.completed_beats
        status = "以前标过完成，等你确认" if legacy else "可以选"
        disabled = " disabled" if beat.beat_id not in available or is_ruled_out(session, beat) else ""
        if disabled:
            status = "别的事已经做成，这一件办不成了" if is_ruled_out(session, beat) else "前面的调查还没做完"
        if outcome is not None:
            place = outcome_place(session, outcome)
            scene = next(scene for scene in session.scenario.scenes if scene.scene_id == place)
            reporter_available = keeper_outcome_reporter_available(session, outcome)
            deadline_blocker = keeper_outcome_deadline_blocker(session, outcome)
            report_selectable = outcome.reporter_npc_id is not None and not disabled and deadline_blocker is None
            witnesses = set(present_investigators_at_scene(session, place))
            evidence_groups = (witnesses,)
            if not witnesses:
                if not disabled and reporter_available:
                    status = "没有调查员在场，可以让人物带话回来"
                else:
                    status = "那里没有调查员"
                    disabled = " disabled"
            pending_count = pending_by_scene[place]
            personal_note = ""
            if outcome.requires_scene_player_declarations and not disabled:
                scene_seats = scene_human_declaration_seats(session, place)
                evidence_groups = (scene_seats,)
                missing = scene_seats - personal_pending[place]
                if not scene_seats:
                    status = "等玩家到场"
                    disabled = " disabled"
                elif missing:
                    status = f"等在场的人写行动（{len(scene_seats) - len(missing)}/{len(scene_seats)}）"
                    disabled = " disabled"
                else:
                    status = "每个人都写好了，请勾选他们的行动"
                    pending_note_names = "、".join(escape(actor_names[actor]) for actor in sorted(scene_seats))
                    personal_note = f"<p>告诉：{pending_note_names}</p>"
            elif outcome.requires_all_player_declarations and not disabled:
                evidence_groups = (human_seats,)
                missing = human_seats - (personal_pending[place] & witnesses)
                if not human_seats or missing:
                    status = f"等所有人到场并写下行动（{len(human_seats) - len(missing)}/{len(human_seats)}）"
                    disabled = " disabled"
                else:
                    status = "每个人都同意后，一起勾选他们的行动"
            elif outcome.requires_player_declaration and not disabled:
                group = outcome.personal_ending_group
                candidates = personal_pending[place]
                if group:
                    candidates = {
                        a.actor_id for a in pending_actions
                        if a.actor_id in witnesses and (a.actor_id, group) not in personal_choices
                        and is_authenticated_player_declaration(session, a) and matches_decision(session, a, outcome)
                    }
                    status = "个人结局：只勾他的行动，私下告诉他" if candidates else "还没有人写这个行动"
                    if any(p.decision_group == group for p in session.scenario.timed_plot):
                        status = "等他自己回应"
                        if candidates:
                            status = "可以给这些人：" + "、".join(escape(actor_names[a]) for a in sorted(candidates))
                    disabled = "" if candidates else " disabled"
                elif not personal_pending[place]:
                    status = "等在场的玩家写行动"
                    disabled = " disabled"
                else:
                    status = "要选一条在场玩家的行动"
                evidence_groups = tuple({actor} for actor in candidates)
            evidence_note = ""
            if outcome.required_evidence_clue_ids:
                required = set(outcome.required_evidence_clue_ids)
                local_ready = bool(witnesses) and any(
                    required.issubset(keeper_outcome_evidence_sources(session, outcome, group))
                    for group in evidence_groups
                )
                remote_ready = reporter_available and any(
                    person.actor_id not in witnesses
                    and (where := investigator_scene(session, person.actor_id).scene_id) != place
                    and person.actor_id in present_investigators_at_scene(session, where)
                    and required.issubset(keeper_outcome_evidence_sources(session, outcome, (person.actor_id,)))
                    for person in session.participants if person.kind == ParticipantKind.HUMAN
                )
                report_selectable = report_selectable and remote_ready
                if not local_ready and remote_ready and beat.beat_id in available:
                    status = "在场的人证据不够，可以让人物带话回来"
                    disabled = ""
                elif not disabled and not local_ready and not remote_ready:
                    status = "调查员还没拿齐证据"
                    disabled = " disabled"
                label = escape("、".join(clue_titles[key] for key in outcome.required_evidence_clue_ids))
                evidence_note = f"<p>要有证据：{label}。只有一点眉目的，或还没传过来的，不算。</p>"
            if outcome.first_steps:
                left = still_to_do(session, beat)
                evidence_note += "<p>先要做到：" + "；".join(
                    f"{escape(step.what)}{'（还没有）' if step.what in left else '（已经做到）'}" for step in first_steps(outcome.first_steps)) + "。</p>"
            if deadline_blocker:
                status = deadline_blocker
                disabled = " disabled"
            report_option_present |= report_selectable
            deadline = keeper_outcome_deadline(session, outcome)
            deadline_note = (
                f"<p>要在第 {deadline.game_day} 天 {deadline.minute_of_day // 60:02d}:"
                f"{deadline.minute_of_day % 60:02d}（{escape(deadline.title)}）之前。</p>"
                if deadline is not None else ""
            )
            if outcome.personal_ending_group:
                actors = "、".join(
                    actor_names[person.actor_id] for person in session.participants
                    if (receipt := personal_choices.get((person.actor_id, outcome.personal_ending_group))) is not None
                    and receipt.beat_id == beat.beat_id
                )
                personal_note = f"<p>这是个人结局「{escape(outcome.personal_ending_group)}」，不影响全队的结局。"
                personal_note += f"已经选过：{escape(actors)}。</p>" if actors else "</p>"
            pending_note = f"<p>那里有 {pending_count} 条行动等你处理。</p>" if pending_count else ""
            if outcome.requires_all_player_declarations:
                pending_note += "<p>要每位玩家都同意。有人不同意，就别选这个。</p>"
            if outcome.requires_scene_player_declarations:
                pending_note += "<p>每人勾一条行动，结果只告诉他们。</p>"
                if beat.beat_id not in confirmed:
                    pending_note += _joint_reminder(session, beat.beat_id)
            if outcome.requires_player_declaration and not disabled:
                pending_note += "<p>只勾这一条行动。</p>"
            if not disabled and can_confirm_local_outcome_during_conflict(session, place):
                pending_note += (
                    "<p>另一边还在打。这边的事可以先处理，结局要等那边打完。</p>"
                )
            reporter_note = (
                f"<p>可以由{escape(npc_names[outcome.reporter_npc_id])}带话回来"
                f"{'' if reporter_available else '，但他现在不在那里，或者开不了口'}。</p>"
                if outcome.reporter_npc_id is not None else ""
            )
            (waiting if disabled else ready).append(
                f"<li><strong>{title}</strong> · {escape(scene.title)} · {status}"
                f"{deadline_note}{evidence_note}{pending_note}{personal_note}{reporter_note}"
                f'<p class="keeper-only">{escape(outcome.keeper_note)}</p></li>')
        options.append(
            f'<option value="{escape(beat.beat_id, quote=True)}"{disabled}>'
            f"{title} · {status}</option>"
        )
    controls = ""
    if len(options) > 1:
        controls = f"""
          <label>哪件大事做成了
            <select name="confirmed_beat_id">{''.join(options)}</select>
          </label>
          <p class="helper">真的做成了才选。听到求救，不等于已经救出人。</p>
        """
        if report_option_present:
            receivers = "".join(
                f'<option value="{escape(person.actor_id, quote=True)}">{escape(person.display_name)}</option>'
                for person in session.participants if person.kind == ParticipantKind.HUMAN
            )
            controls += f"""
              <details>
                <summary>是人物带话回来的</summary>
                <label>告诉了谁<select name="beat_report_receiver"><option value="">不是</option>{receivers}</select></label>
                <label>他怎么知道的（只给主持人，可以不写）<textarea name="beat_report_note" maxlength="600" rows="2"></textarea></label>
              </details>
            """
        pressure = scenario_pressure(session)
        if pressure is not None and pressure.expired and pressure.outcome_timing is None:
            controls += """
              <label>时间已经过了。他们怎么补救的，付出了什么代价（只给主持人）
                <textarea name="beat_outcome_override_reason" maxlength="600" rows="2"></textarea></label>
            """
    return f"""
      <fieldset id="keeper-beat-outcomes">
        <legend>剧情大事</legend>
        {f'<ul class="meta-list">{"".join(ready)}</ul>' if ready else ''}
        {controls}
        {f'<details><summary>还不能选的，和已经发生的（{len(waiting)}）</summary><ul class="meta-list">{"".join(waiting)}</ul></details>' if waiting else ''}
      </fieldset>
    """
