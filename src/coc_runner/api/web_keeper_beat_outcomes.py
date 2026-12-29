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
        requirement = "" if before_ruling else ("须达标，" if row.required_success else "须未达标，")
        items.append(f"<li>{escape(label)}：{requirement}{escape(row.status)}</li>")
    hint = ("若走协同路线，先派同伴，在查访期间确认现场决定，之后再结算。事后补派不算。"
            if before_ruling else "")
    return (f'<p><strong>多线结局 · 仅 Keeper</strong> {hint}</p><ul>{"".join(items)}</ul>'
            '<a href="#keeper-npc-investigation">核对异地查访与回报</a>')


def _joint_reminder(session: SessionState, beat_id: str) -> str:
    rows = {}
    reminders = []
    for ending in session.scenario.conclusions:
        if beat_id in ending.simultaneous_beat_ids:
            reminders.append(f'<p class="helper">若要达成「{escape(ending.title)}」，请用「分队同时揭晓」。'
                             '在这里单独确认后，不能再与其他地点合并。</p>')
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
    options = ['<option value="">不确认剧情节点，仅记录叙事</option>']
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
                reporter = npc_names.get(str(receipt.get("reporter_npc_id") or ""), "历史回报人")
                receiver = actor_names.get(str(receipt.get("receiver_actor_id") or ""), "历史接收者")
                note = str(receipt.get("keeper_note") or "")
                details = (f"（已核实 NPC 回报）<p>仅 Keeper：{escape(reporter)} → {escape(receiver)}"
                           f" · {escape(note)}</p>")
            records.append(f"<li>{title}：已由 Keeper 确认实际结果{details}</li>")
            continue
        legacy = beat.beat_id in session.progress_state.completed_beats
        status = "旧记录待人工复核" if legacy else "尚待实际结果确认"
        disabled = " disabled" if beat.beat_id not in available else ""
        if disabled:
            status = "前序调查尚未完成"
        if outcome is not None:
            scene = next(scene for scene in session.scenario.scenes if scene.scene_id == outcome.scene_id)
            reporter_available = keeper_outcome_reporter_available(session, outcome)
            deadline_blocker = keeper_outcome_deadline_blocker(session, outcome)
            report_selectable = outcome.reporter_npc_id is not None and not disabled and deadline_blocker is None
            witnesses = set(present_investigators_at_scene(session, outcome.scene_id))
            evidence_groups = (witnesses,)
            if not witnesses:
                if not disabled and reporter_available:
                    status = "无调查员在场，可核实 NPC 回报"
                else:
                    status = "该场景没有在场调查员"
                    disabled = " disabled"
            pending_count = pending_by_scene[outcome.scene_id]
            personal_note = ""
            if outcome.requires_scene_player_declarations and not disabled:
                scene_seats = scene_human_declaration_seats(session, outcome.scene_id)
                evidence_groups = (scene_seats,)
                missing = scene_seats - personal_pending[outcome.scene_id]
                if not scene_seats:
                    status = "等待真人调查员到场"
                    disabled = " disabled"
                elif missing:
                    status = f"等待现场小组声明（{len(scene_seats) - len(missing)}/{len(scene_seats)}）"
                    disabled = " disabled"
                else:
                    status = "现场小组已逐人提交，请核对并勾选"
                    pending_note_names = "、".join(escape(actor_names[actor]) for actor in sorted(scene_seats))
                    personal_note = f"<p>接收人：{pending_note_names}</p>"
            elif outcome.requires_all_player_declarations and not disabled:
                evidence_groups = (human_seats,)
                missing = human_seats - (personal_pending[outcome.scene_id] & witnesses)
                if not human_seats or missing:
                    status = f"等待所有真人调查员到场并声明（{len(human_seats) - len(missing)}/{len(human_seats)}）"
                    disabled = " disabled"
                else:
                    status = "逐人核对同意后，一起勾选每人的声明"
            elif outcome.requires_player_declaration and not disabled:
                group = outcome.personal_ending_group
                candidates = personal_pending[outcome.scene_id]
                if group:
                    candidates = {
                        a.actor_id for a in pending_actions
                        if a.actor_id in witnesses and (a.actor_id, group) not in personal_choices
                        and is_authenticated_player_declaration(session, a) and matches_decision(session, a, outcome)
                    }
                    status = "个人结局：只勾选本人声明、私下发送" if candidates else "没有待确认个人结局的声明"
                    if any(p.decision_group == group for p in session.scenario.timed_plot):
                        status = "等待本人从私下遭遇回应"
                        if candidates:
                            status = "可单独确认：" + "、".join(escape(actor_names[a]) for a in sorted(candidates))
                    disabled = "" if candidates else " disabled"
                elif not personal_pending[outcome.scene_id]:
                    status = "等待在场玩家本人提交声明"
                    disabled = " disabled"
                else:
                    status = "须关联一条在场玩家声明"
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
                    status = "现场证据不足，可核实接收者掌握证据的 NPC 回报"
                    disabled = ""
                elif not disabled and not local_ready and not remote_ready:
                    status = "参与确认的调查员尚未掌握全部必要证据"
                    disabled = " disabled"
                label = escape("、".join(clue_titles[key] for key in outcome.required_evidence_clue_ids))
                evidence_note = f"<p>必要证据（仅 Keeper）：{label}。模糊提示或未传达的异地证据不计。</p>"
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
                personal_note += f"本分支已确认：{escape(actors)}。</p>" if actors else "</p>"
            pending_note = f"<p>本场景 {pending_count} 条待裁定声明</p>" if pending_count else ""
            if outcome.requires_all_player_declarations:
                pending_note += ("<p>全队共同决定：一人提出不代表全队。请读原声明，确认每名真人玩家选择相同，"
                                 "再逐人勾选。如果有人要留下，请分别处理个人行动，不确认这个结果。</p>")
            if outcome.requires_scene_player_declarations:
                pending_note += ("<p>现场小组：逐人核对并各勾选一条相关声明，只向这些调查员发送结果。"
                                 "未勾选的声明仍保留；其他地点的行动和信息不会一并结算。</p>")
                if beat.beat_id not in confirmed:
                    pending_note += _joint_reminder(session, beat.beat_id)
            if outcome.requires_player_declaration and not disabled:
                pending_note += "<p>现场确认只裁定选中的一条；同场其他声明仍待处理。需要同步 NPC 结果时请另行核对。</p>"
            if not disabled and can_confirm_local_outcome_during_conflict(session, outcome.scene_id):
                pending_note += (
                    "<p>另一地点的冲突仍在继续。此处只可向现场调查员确认本地结果，"
                    "不推进战斗或追逐。异地且仅针对一人的私密检定可继续等候；本地检定仍须处理。"
                    "跨组传达、同步 NPC 或整局结案需等冲突结束。</p>"
                )
            reporter_note = (
                f"<p>指定回报人：{escape(npc_names[outcome.reporter_npc_id])}"
                f" · {'在结果发生地' if reporter_available else '不在结果发生地或无法回报'}</p>"
                if outcome.reporter_npc_id is not None else ""
            )
            records.append(f"<li><strong>{title}</strong> · {escape(scene.title)} · {status}"
                           f"{deadline_note}{evidence_note}{pending_note}{personal_note}{reporter_note}"
                           f"<p>仅 Keeper 确认依据：{escape(outcome.keeper_note)}</p></li>")
        options.append(
            f'<option value="{escape(beat.beat_id, quote=True)}"{disabled}>'
            f"{title} · {status}</option>"
        )
    controls = ""
    if len(options) > 1:
        controls = f"""
          <label>要确认的重大剧情结果（可选）
            <select name="confirmed_beat_id">{''.join(options)}</select>
          </label>
          <label class="checkbox-row"><input type="checkbox" name="beat_outcome_confirmed" value="true" /> 我已核对实际行动与结果，确认所选节点已经完成，而不只是发现相关线索</label>
        """
        if report_option_present:
            receivers = "".join(
                f'<option value="{escape(person.actor_id, quote=True)}">{escape(person.display_name)}</option>'
                for person in session.participants if person.kind == ParticipantKind.HUMAN
            )
            controls += f"""
              <details>
                <summary>核实 NPC 异地回报（仅在所选结果允许时使用）</summary>
                <p class="helper">只核实指定 NPC 从现场回报的实际结果。先处理结果发生地的待办，再勾选接收地的待办；正文须发给接收者，扩大范围仍需单独确认。不移动调查员或 NPC。</p>
                <label>实际接到回报的调查员<select name="beat_report_receiver"><option value="">未使用回报</option>{receivers}</select></label>
                <label>核实经过（仅 Keeper）<textarea name="beat_report_note" maxlength="600" rows="3"></textarea></label>
                <label class="checkbox-row"><input type="checkbox" name="beat_report_confirmed" value="true" /> 我已核对指定 NPC 的现场回报及接收者</label>
              </details>
            """
        pressure = scenario_pressure(session)
        if pressure is not None and pressure.expired and pressure.outcome_timing is None:
            controls += """
              <p class="helper">救援窗口已过：不能把求救线索或原有方案当作及时救援。请在叙事中记录真实补救结果。</p>
              <label>逾时补救与代价说明（仅 Keeper 可见）<textarea name="beat_outcome_override_reason" maxlength="600"></textarea></label>
              <label class="checkbox-row"><input type="checkbox" name="beat_outcome_override_confirmed" value="true" /> 我确认已实际完成逾时补救，且在叙事中说明经过与代价；不是自动无代价成功</label>
            """
    scene_help = (
        '<p class="helper">指定场景的结果只核对本场景的待裁定声明。请按地点选择；其他场景的声明保持待处理，整局结案前仍须处理完。</p>'
        if has_scene_outcomes else ""
    )
    return f"""
      <fieldset id="keeper-beat-outcomes">
        <legend>重大剧情结果确认</legend>
        <p class="helper">发现线索不代表已完成对应行动，例如听到求救信号不代表已经救出失踪者。请在下方正式叙事中写明实际经过与结果，再选择节点并单独确认；AI 草稿和公开线索不会代替这次决定。</p>
        <p class="helper">确认会完成对应剧情节点与模组预设的后续条件，但不会自动移动 NPC、改变人物数值或公开未选择的私密内容。可在本次叙事中单独确认同步 NPC 结果，也可使用 NPC 控件另行核对。</p>
        {scene_help}
        {f'<ul class="meta-list">{"".join(records)}</ul>' if records else ''}
        {controls}
      </fieldset>
    """
