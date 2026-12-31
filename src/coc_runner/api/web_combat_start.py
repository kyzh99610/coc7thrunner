from __future__ import annotations

from base64 import urlsafe_b64encode
from collections.abc import Mapping, Sequence
from html import escape
import re
from urllib.parse import parse_qsl

from fastapi import Request

from coc_runner.domain.investigator_location import investigators_at_scene
from coc_runner.domain.models import SessionState


COMBAT_SELECTION_FORMAT = "individual-distances-v1"
NPC_FIELD_PREFIX = "combat_npc__"
DISTANCE_FIELD_PREFIX = "combat_distance__"
READY_GUN_FIELD_PREFIX = "combat_gun__"


def combat_distance_field(actor_id: str, npc_id: str) -> str:
    # Encode each ID separately so punctuation inside IDs cannot alias another pair.
    tokens = [urlsafe_b64encode(value.encode()).decode().rstrip("=") for value in (actor_id, npc_id)]
    return DISTANCE_FIELD_PREFIX + ".".join(tokens)


def render_combat_start_selection(
    npc_candidates: Sequence[tuple[str, str]], participants: Sequence[tuple[str, str]],
    armed: Sequence[tuple[str, str]] = (),
) -> str:
    cards: list[str] = []
    for npc_id, name in npc_candidates:
        distances = "".join(
            f'<label>{escape(actor_name)} → {escape(name)}（英尺）'
            f'<input type="number" name="{combat_distance_field(actor_id, npc_id)}" '
            'min="0" max="12000" step="1" data-combat-pair-distance></label>'
            for actor_id, actor_name in participants
        )
        cards.append(
            '<fieldset class="list-card" data-combat-opponent><legend>选择现场人物</legend>'
            f'<label class="checkbox-row"><input type="checkbox" name="{escape(NPC_FIELD_PREFIX + npc_id, quote=True)}" '
            f'value="true" data-combat-opponent-choice>{escape(name)}（已公开且在场）</label>'
            f'<div class="form-grid">{distances}</div></fieldset>'
        )
    return (
        f'<input type="hidden" name="combat_selection_format" value="{COMBAT_SELECTION_FORMAT}">'
        '<fieldset><legend>哪些人物参加（最多 8 名）</legend>'
        '<p class="helper">勾选后填他和每个人之间的距离。</p>'
        + "".join(cards) + '</fieldset>'
        + ('<fieldset><legend>谁已经举着枪</legend><p class="helper">开战前枪就在手里、对准了，行动顺序按敏捷 +50 算。</p>' + "".join(
            f'<label class="checkbox-row"><input type="checkbox" name="{escape(READY_GUN_FIELD_PREFIX + actor_id, quote=True)}" value="true">'
            f'{escape(name)}</label>' for actor_id, name in armed) + '</fieldset>' if armed else "")
    )


def guns_already_up(form: Mapping[str, str], npc_ids: Sequence[str], session: SessionState) -> list[str]:
    """Whoever was ticked, as long as they are in this fight."""
    return [actor for actor in (*investigators_at_scene(session), *npc_ids)
            if form.get(READY_GUN_FIELD_PREFIX + actor) == "true"]


async def read_combat_start_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 131072:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, errors="strict", keep_blank_values=True, max_num_fields=512)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("没有开战，请刷新主持台再试。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(len(key) > 1024 or len(value) > 600 for key, value in pairs):
        raise ValueError("没有开战，请检查填写的内容。")
    return dict(pairs)


def combat_start_selection(
    form: Mapping[str, str], session: SessionState,
) -> tuple[list[str], dict[str, dict[str, int]], dict[str, int]]:
    common = {"operator_id", "expected_state_version", "starting_actor_id"}
    if "combat_selection_format" not in form:
        if set(form) - common - {"npc_actor_id", "npc_distance_feet"}:
            raise ValueError("没有开战，请刷新主持台再试。")
        npc_id = form.get("npc_actor_id", "").strip()
        distance = form.get("npc_distance_feet", "").strip()
        return ([npc_id] if npc_id else [], {}, {npc_id: int(distance)} if npc_id and distance else {})
    if form["combat_selection_format"] != COMBAT_SELECTION_FORMAT:
        raise ValueError("没有开战，请刷新主持台再试。")
    actor_ids = investigators_at_scene(session)
    npc_ids = [npc.npc_id for npc in session.scenario.npcs]
    valid = common | {"combat_selection_format"}
    valid.update(NPC_FIELD_PREFIX + npc_id for npc_id in npc_ids)
    valid.update(READY_GUN_FIELD_PREFIX + anyone for anyone in (*actor_ids, *npc_ids))
    valid.update(combat_distance_field(actor_id, npc_id) for actor_id in actor_ids for npc_id in npc_ids)
    if set(form) - valid:
        raise ValueError("没有开战，请检查人物和距离。")
    selected = [npc_id for npc_id in npc_ids if NPC_FIELD_PREFIX + npc_id in form]
    if len(selected) > 8 or any(form[NPC_FIELD_PREFIX + npc_id] != "true" for npc_id in selected):
        raise ValueError("请勾选加入的人物，最多 8 名。")
    matrix: dict[str, dict[str, int]] = {}
    for actor_id in actor_ids:
        for npc_id in selected:
            raw = form.get(combat_distance_field(actor_id, npc_id), "").strip()
            if not re.fullmatch(r"[0-9]{1,5}", raw) or not 0 <= int(raw) <= 12000:
                raise ValueError("没有开战。请填每一对人物的距离（0–12000 英尺）。")
            matrix.setdefault(actor_id, {})[npc_id] = int(raw)
    return selected, matrix, {}
