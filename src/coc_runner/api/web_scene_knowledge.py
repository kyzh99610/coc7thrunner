from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.models import (
    ClueProgressState, ParticipantKind, ScenarioClue, ScenarioScene, SessionEvent, SessionState,
)
from coc_runner.domain.scenario_discovery_routes import clue_share_route_recipients, discovery_route_recipients
from coc_runner.domain.scenario_runtime import is_scene_entry_clue_confirmed, satisfied_scene_clue_routes
from coc_runner.domain.scene_knowledge import (
    KEEPER_SCENE_TRAVEL_PERMISSION, is_manual_entry_scene, is_scene_known_to_investigator, manual_entry_recipients,
)


def _render_evidence_requirements(clues: list[ScenarioClue]) -> str:
    items = []
    for clue in clues:
        if is_scene_entry_clue_confirmed(clue):
            status = "已核实"
        elif clue.status == ClueProgressState.PARTIALLY_UNDERSTOOD:
            status = "已有方向，仍待核实"
        else:
            status = "未核实"
        items.append(f'<li>{escape(clue.title)}：{status}</li>')
    return "<ul>" + "".join(items) + "</ul>"


def render_keeper_scene_entry_progress(session: SessionState) -> str:
    """Explain the existing gate without recomputing player knowledge or changing it."""
    scenario = session.scenario
    clues = {item.clue_id: item for item in scenario.clues}
    cards = []
    for scene in scenario.scenes:
        if scene.entry_policy != "clues":
            continue
        gate = session.canonical_state.scene_gate_runtime.get(scene.scene_id)
        available = gate is not None and gate.status in {
            CanonicalSceneGateStatus.AVAILABLE, CanonicalSceneGateStatus.COMPLETED,
        }
        verified = set(satisfied_scene_clue_routes(scene, scenario))
        gate_label = (
            "可前往：取证条件已齐" if available and verified else
            "可前往：已另行开放" if available else
            "取证条件已齐，尚未开放" if verified else "尚待核实线索"
        )
        common = (
            '<p>共同条件（全部需要）</p>' + _render_evidence_requirements([clues[ref] for ref in scene.entry_clue_ids])
            if scene.entry_clue_ids else ""
        )
        routes = "".join(
            f'<li>路线 {index} · {"已满足" if (*scene.entry_clue_ids, *branch) in verified else "未满足"}'
            + _render_evidence_requirements([clues[ref] for ref in branch]) + "</li>"
            for index, branch in enumerate(scene.entry_clue_routes, 1)
        )
        cards.append(
            f'<details class="list-card" data-evidence-scene="{escape(scene.scene_id, quote=True)}">'
            f'<summary>{escape(scene.title)} · {gate_label}</summary>{common}'
            + (f'<p>备选条件（任一整条路线）</p><ol>{routes}</ol>' if routes else "")
            + "</details>"
        )
    if not cards:
        return ""
    return (
        '<section id="keeper-scene-entry-progress"><h4>前往地点还缺什么</h4>'
        '<p>仅 Keeper 可见：这里核对全团已裁定的证据，不表示某位调查员取得了这些证据。'
        '条件满足也不会介绍地点、转交线索或移动任何人。</p>'
        + "".join(cards) + "</section>"
    )


def _render_introduction_card(
    session_id: str, scene: ScenarioScene, recipients: list[tuple[str, str]], *,
    keeper_id: str, state_version: int, source_discovery_event_id: str | None = None,
    source_clue_share_event_id: str | None = None,
    travel_permission: bool = False,
) -> str:
    choices = "".join(
        '<label class="checkbox-row">'
        f'<input type="checkbox" name="introduce_actor__{escape(actor_id, quote=True)}" value="true" />'
        f'{escape(display_name)}</label>' for actor_id, display_name in recipients
    )
    source_input = "".join(
        f'<input type="hidden" name="{field}" value="{escape(value, quote=True)}" />'
        for field, value in (("source_discovery_event_id", source_discovery_event_id),
                             ("source_clue_share_event_id", source_clue_share_event_id)) if value is not None)
    label = "开放前往" if travel_permission else "介绍地点"
    audience = "允许哪些调查员申请前往" if travel_permission else "把上方地点介绍发给谁"
    confirmation = (
        "我已核对上方地点描述，向所选调查员介绍此地并开放前往申请，不立即移动"
        if travel_permission else "我已审阅上方名称和完整描述，确认只介绍给勾选的调查员"
    )
    mode_input = '<input type="hidden" name="travel_permission_confirmed" value="true" />' if travel_permission else ""
    return f"""
      <details class="list-card"><summary>{label}：{escape(scene.title)}</summary>
        <p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(scene.summary)}</p>
        <form class="form-stack" method="post" action="/app/sessions/{quote(session_id, safe='')}/keeper/scenes/{quote(scene.scene_id, safe='')}/introduction">
          <input type="hidden" name="operator_id" value="{escape(keeper_id, quote=True)}" />
          <input type="hidden" name="expected_state_version" value="{state_version}" />
          {source_input}{mode_input}
          <fieldset><legend>{audience}</legend>{choices}</fieldset>
          <label class="checkbox-row"><input type="checkbox" name="introduction_confirmed" value="true" required /> {confirmation}</label>
          <button class="button-button secondary" type="submit">确认{label}</button>
        </form>
      </details>
    """


def render_discovery_route_introductions(session: SessionState, event_id: str, *, from_share: bool = False) -> str:
    eligible = (clue_share_route_recipients if from_share else discovery_route_recipients)(session, event_id)
    if not eligible:
        return ""
    names = {person.actor_id: person.display_name for person in session.participants}
    cards = "".join(
        _render_introduction_card(
            session.session_id, scene, [(actor, names[actor]) for actor in eligible[scene.scene_id]],
            keeper_id=session.keeper_id, state_version=session.state_version,
            source_discovery_event_id=None if from_share else event_id,
            source_clue_share_event_id=event_id if from_share else None,
        )
        for scene in session.scenario.scenes if scene.scene_id in eligible
    )
    anchor = "keeper-clue-share-route-introductions" if from_share else "keeper-discovery-route-introductions"
    title = "交接后可介绍的地点" if from_share else "根据已确认线索介绍可前往的地点"
    basis = "已收到本次线索交接" if from_share else "看过这条裁定"
    return (
        f'<article id="{anchor}" class="list-card">'
        f'<h3>{title}</h3>'
        f'<p>这里仅列出{basis}、已知一条完整取证路线且还未获知该处的调查员。'
        '先核对地点描述并勾选收件人；介绍后仍由玩家自行提出前往请求，不会立即移动。</p>'
        f'<div class="card-list">{cards}</div></article>'
    )


def render_keeper_scene_introductions(session_id: str, snapshot: dict[str, Any]) -> str:
    if snapshot.get("status") == "completed":
        return (
            '<article id="keeper-scene-introductions" class="list-card"><h3>地点信息介绍</h3>'
            '<p>本局已结束，地点资料只读，不再新增介绍；既有接收范围保持不变。</p></article>'
        )
    cards: list[str] = []
    travel_cards: list[str] = []
    scenario = snapshot.get("scenario") or {}
    authored = snapshot.get("status") == "active" and scenario.get("authoring_source") is not None
    participants = snapshot.get("participants") or []
    keeper = str(snapshot["keeper_id"])
    gates = (snapshot.get("canonical_state") or {}).get("scene_gate_runtime") or {}
    grants = [
        SessionEvent.model_validate(event) for event in (snapshot.get("timeline") or ())
        if (event.get("structured_payload") or {}).get("type") == KEEPER_SCENE_TRAVEL_PERMISSION
    ] if authored else []
    for payload in scenario.get("scenes") or []:
        scene = ScenarioScene.model_validate(payload)
        if scene.visibility_scope.value != "public":
            continue
        recipients = [(person["actor_id"], person["display_name"]) for person in participants
                      if not is_scene_known_to_investigator(scene, person["actor_id"])]
        if recipients:
            cards.append(_render_introduction_card(
                session_id, scene, recipients, keeper_id=keeper, state_version=snapshot["state_version"],
            ))
        if is_manual_entry_scene(scene, authored=authored, gate_status=gates.get(scene.scene_id, {}).get("status")):
            permitted = manual_entry_recipients(grants, keeper_id=keeper, scene_id=scene.scene_id)
            eligible = [(person["actor_id"], person["display_name"]) for person in participants
                        if person["kind"] == ParticipantKind.HUMAN and person["actor_id"] not in permitted]
            if eligible:
                travel_cards.append(_render_introduction_card(
                    session_id, scene, eligible, keeper_id=keeper, state_version=snapshot["state_version"],
                    travel_permission=True,
                ))
    travel = (
        '<section><h4>开放手动地点的前往申请</h4>'
        '<p>只向所选调查员开放，不立即移动、不公布给其他人，也不跳过任何取证条件。</p>'
        f'<div class="card-list">{"".join(travel_cards)}</div></section>'
        if travel_cards else ""
    )
    return (
        '<article id="keeper-scene-introductions" class="list-card"><h3>地点信息介绍</h3>'
        '<p>剧情解锁不等于所有人已经知道。这里仅发送上方预览的名称与描述，不移动人物、'
        '不解锁入口、不传递线索正文，也不会改变其他人已知的信息。</p>'
        f'<div class="card-list">{"".join(cards) or "<p>本团调查员已获知全部可介绍的地点资料。</p>"}</div>{travel}</article>'
    )
