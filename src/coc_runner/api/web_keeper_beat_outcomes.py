from __future__ import annotations

from collections import Counter, defaultdict
from html import escape

from coc_runner.application.player_turn_resolution import inspect_player_turn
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
    keeper_confirmed_beat_ids,
    keeper_outcome_deadline,
    keeper_outcome_deadline_blocker,
    keeper_outcome_evidence_sources,
    keeper_outcome_reporter_available,
    requires_keeper_outcome,
    scene_human_declaration_seats,
)
from coc_runner.domain.scenario_pressure import scenario_pressure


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
    return (f'<p><strong>多线结局 · 只有主持人看得到</strong> {hint}</p><ul>{"".join(items)}</ul>'
            '<a href="#keeper-npc-investigation">看异地查访与回报</a>')


def _joint_reminder(session: SessionState, beat_id: str) -> str:
    rows = {}
    reminders = []
    for ending in session.scenario.conclusions:
        if beat_id in ending.simultaneous_beat_ids:
            reminders.append(f'<p class="helper">要达成「{escape(ending.title)}」，请用「分队同时揭晓」。'
                             '在这里单独确认后，就不能再和别处一起揭晓。</p>')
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
    records: list[str] = []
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
                details = (f"（人物带回的消息）<p>只给主持人看：{escape(reporter)} → {escape(receiver)}"
                           f" · {escape(note)}</p>")
            records.append(f"<li>{title}：已经发生{details}</li>")
            continue
        legacy = beat.beat_id in session.progress_state.completed_beats
        status = "以前标过完成，等你确认" if legacy else "等你确认结果"
        disabled = " disabled" if beat.beat_id not in available else ""
        if disabled:
            status = "前面的调查还没完成"
        if outcome is not None:
            scene = next(scene for scene in session.scenario.scenes if scene.scene_id == outcome.scene_id)
            reporter_available = keeper_outcome_reporter_available(session, outcome)
            deadline_blocker = keeper_outcome_deadline_blocker(session, outcome)
            report_selectable = outcome.reporter_npc_id is not None and not disabled and deadline_blocker is None
            witnesses = set(present_investigators_at_scene(session, outcome.scene_id))
            evidence_groups = (witnesses,)
            if not witnesses:
                if not disabled and reporter_available:
                    status = "没有调查员在场，可以由人物带回消息"
                else:
                    status = "那里没有调查员"
                    disabled = " disabled"
            pending_count = pending_by_scene[outcome.scene_id]
            personal_note = ""
            if outcome.requires_scene_player_declarations and not disabled:
                scene_seats = scene_human_declaration_seats(session, outcome.scene_id)
                evidence_groups = (scene_seats,)
                missing = scene_seats - personal_pending[outcome.scene_id]
                if not scene_seats:
                    status = "等待玩家到场"
                    disabled = " disabled"
                elif missing:
                    status = f"等在场的人写行动（{len(scene_seats) - len(missing)}/{len(scene_seats)}）"
                    disabled = " disabled"
                else:
                    status = "每个人都交了，请勾选"
                    pending_note_names = "、".join(escape(actor_names[actor]) for actor in sorted(scene_seats))
                    personal_note = f"<p>接收人：{pending_note_names}</p>"
            elif outcome.requires_all_player_declarations and not disabled:
                evidence_groups = (human_seats,)
                missing = human_seats - (personal_pending[outcome.scene_id] & witnesses)
                if not human_seats or missing:
                    status = f"等所有人到场并写下行动（{len(human_seats) - len(missing)}/{len(human_seats)}）"
                    disabled = " disabled"
                else:
                    status = "每个人都同意后，一起勾选他们的行动"
            elif outcome.requires_player_declaration and not disabled:
                group = outcome.personal_ending_group
                candidates = personal_pending[outcome.scene_id]
                if group:
                    candidates = {
                        a.actor_id for a in pending_actions
                        if a.actor_id in witnesses and (a.actor_id, group) not in personal_choices
                        and is_authenticated_player_declaration(session, a) and matches_decision(session, a, outcome)
                    }
                    status = "个人结局：只勾选他的行动，私下发送" if candidates else "没有要写个人结局的行动"
                    if any(p.decision_group == group for p in session.scenario.timed_plot):
                        status = "等待本人从私下遭遇回应"
                        if candidates:
                            status = "可单独确认：" + "、".join(escape(actor_names[a]) for a in sorted(candidates))
                    disabled = "" if candidates else " disabled"
                elif not personal_pending[outcome.scene_id]:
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
                    and (where := investigator_scene(session, person.actor_id).scene_id) != outcome.scene_id
                    and person.actor_id in present_investigators_at_scene(session, where)
                    and required.issubset(keeper_outcome_evidence_sources(session, outcome, (person.actor_id,)))
                    for person in session.participants if person.kind == ParticipantKind.HUMAN
                )
                report_selectable = report_selectable and remote_ready
                if not local_ready and remote_ready and beat.beat_id in available:
                    status = "在场的人证据不够，可以由知道证据的人物带回消息"
                    disabled = ""
                elif not disabled and not local_ready and not remote_ready:
                    status = "参与的调查员还没有集齐证据"
                    disabled = " disabled"
                label = escape("、".join(clue_titles[key] for key in outcome.required_evidence_clue_ids))
                evidence_note = f"<p>必要证据（只有主持人看得到）：{label}。只有一点眉目的，或还没传过来的，不算。</p>"
            if deadline_blocker:
                status = deadline_blocker
                disabled = " disabled"
            report_option_present |= report_selectable
            deadline = keeper_outcome_deadline(session, outcome)
            deadline_note = (
                f"<p>有效窗口：第 {deadline.game_day} 天 {deadline.minute_of_day // 60:02d}:"
                f"{deadline.minute_of_day % 60:02d}（{escape(deadline.title)}）之前；到点即关闭。</p>"
                if deadline is not None else ""
            )
            if outcome.personal_ending_group:
                actors = "、".join(
                    actor_names[person.actor_id] for person in session.participants
                    if (receipt := personal_choices.get((person.actor_id, outcome.personal_ending_group))) is not None
                    and receipt.beat_id == beat.beat_id
                )
                personal_note = f"<p>个人结局组：{escape(outcome.personal_ending_group)}（不影响全队结局）。"
                personal_note += f"已经发生：{escape(actors)}。</p>" if actors else "</p>"
            pending_note = f"<p>本场景 {pending_count} 条行动等你处理</p>" if pending_count else ""
            if outcome.requires_all_player_declarations:
                pending_note += ("<p>全队的决定：每位玩家都同意才算。逐个勾选；有人不同意就别选这个结果。</p>")
            if outcome.requires_scene_player_declarations:
                pending_note += ("<p>每人勾选一条行动，结果只发给他们。</p>")
                if beat.beat_id not in confirmed:
                    pending_note += _joint_reminder(session, beat.beat_id)
            if outcome.requires_player_declaration and not disabled:
                pending_note += "<p>只处理选中的这条行动。</p>"
            if not disabled and can_confirm_local_outcome_during_conflict(session, outcome.scene_id):
                pending_note += (
                    "<p>另一边还在打。这里只能处理这边的事，结局要等那边打完。</p>"
                )
            reporter_note = (
                f"<p>由谁带回：{escape(npc_names[outcome.reporter_npc_id])}"
                f" · {'在结果发生地' if reporter_available else '不在那里，或者没法回报'}</p>"
                if outcome.reporter_npc_id is not None else ""
            )
            records.append(f"<li><strong>{title}</strong> · {escape(scene.title)} · {status}"
                           f"{deadline_note}{evidence_note}{pending_note}{personal_note}{reporter_note}"
                           f"<p>依据（只有主持人看得到）：{escape(outcome.keeper_note)}</p></li>")
        options.append(
            f'<option value="{escape(beat.beat_id, quote=True)}"{disabled}>'
            f"{title} · {status}</option>"
        )
    controls = ""
    if len(options) > 1:
        controls = f"""
          <label>发生了哪件大事（可选）
            <select name="confirmed_beat_id">{''.join(options)}</select>
          </label>
          <label class="checkbox-row"><input type="checkbox" name="beat_outcome_confirmed" value="true" /> 这件事真的做完了，不只是发现了线索</label>
        """
        if report_option_present:
            receivers = "".join(
                f'<option value="{escape(person.actor_id, quote=True)}">{escape(person.display_name)}</option>'
                for person in session.participants if person.kind == ParticipantKind.HUMAN
            )
            controls += f"""
              <details>
                <summary>由人物带回消息（有些结果允许这样）</summary>
                <p class="helper">由人物从现场带回的结果。</p>
                <label>实际接到回报的调查员<select name="beat_report_receiver"><option value="">未使用回报</option>{receivers}</select></label>
                <label>消息怎么来的（只有主持人看得到）<textarea name="beat_report_note" maxlength="600" rows="3"></textarea></label>
                <label class="checkbox-row"><input type="checkbox" name="beat_report_confirmed" value="true" /> 回报的人和收件人都对</label>
              </details>
            """
        pressure = scenario_pressure(session)
        if pressure is not None and pressure.expired and pressure.outcome_timing is None:
            controls += """
              <p class="helper">已经来不及救了。请写清后来怎么补救。</p>
              <label>过了时间怎么补救、付出什么代价（只有主持人看得到）<textarea name="beat_outcome_override_reason" maxlength="600"></textarea></label>
              <label class="checkbox-row"><input type="checkbox" name="beat_outcome_override_confirmed" value="true" /> 玩家补救了，经过和代价都写在叙述里</label>
            """
    return f"""
      <fieldset id="keeper-beat-outcomes">
        <legend>剧情大事</legend>
        <p class="helper">发现线索不等于做完了这件事：听到求救，不等于已经救出人。</p>
        {f'<ul class="meta-list">{"".join(records)}</ul>' if records else ''}
        {controls}
      </fieldset>
    """
