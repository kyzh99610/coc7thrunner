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


def combat_distance_field(actor_id: str, npc_id: str) -> str:
    # Encode each ID separately so punctuation inside IDs cannot alias another pair.
    tokens = [urlsafe_b64encode(value.encode()).decode().rstrip("=") for value in (actor_id, npc_id)]
    return DISTANCE_FIELD_PREFIX + ".".join(tokens)


def render_combat_start_selection(
    npc_candidates: Sequence[tuple[str, str]], participants: Sequence[tuple[str, str]],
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
        '<fieldset><legend>加入战斗的 NPC（可多选，最多 8 名）</legend>'
        '<p class="helper">只勾选本次实际加入的人物；不勾选则不加入 NPC。逐对核对初始距离，'
        '不会按一位对手的距离套用全桌，也不移动人物、掷骰、扣血或使用弹药。</p>'
        + "".join(cards) + '</fieldset>'
    )


COMBAT_START_SELECTION_SCRIPT = """
<script>
(() => {
  document.querySelectorAll('[data-combat-opponent]').forEach(card => {
    const choice = card.querySelector('[data-combat-opponent-choice]');
    const update = () => card.querySelectorAll('[data-combat-pair-distance]').forEach(input => {
      input.disabled = !choice.checked;
      input.required = choice.checked;
    });
    choice.addEventListener('change', update);
    update();
  });
})();
</script>
"""


async def read_combat_start_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用主持台的战斗准备表单。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 131072:
            raise ValueError("战斗准备表单过长，尚未开战。")
    try:
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError("Invalid percent encoding")
        pairs = parse_qsl(encoded, errors="strict", keep_blank_values=True, max_num_fields=512)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("战斗准备表单编码或字段数量无效，尚未开战。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(len(key) > 1024 or len(value) > 600 for key, value in pairs):
        raise ValueError("战斗准备表单含重复或过长字段，尚未开战。")
    return dict(pairs)


def combat_start_selection(
    form: Mapping[str, str], session: SessionState,
) -> tuple[list[str], dict[str, dict[str, int]], dict[str, int]]:
    common = {"operator_id", "expected_state_version", "starting_actor_id"}
    if "combat_selection_format" not in form:
        if set(form) - common - {"npc_actor_id", "npc_distance_feet"}:
            raise ValueError("战斗准备格式不一致，请重新打开主持台核对。")
        npc_id = form.get("npc_actor_id", "").strip()
        distance = form.get("npc_distance_feet", "").strip()
        return ([npc_id] if npc_id else [], {}, {npc_id: int(distance)} if npc_id and distance else {})
    if form["combat_selection_format"] != COMBAT_SELECTION_FORMAT:
        raise ValueError("战斗准备格式已变化，请重新打开主持台核对。")
    actor_ids = investigators_at_scene(session)
    npc_ids = [npc.npc_id for npc in session.scenario.npcs]
    valid = common | {"combat_selection_format"}
    valid.update(NPC_FIELD_PREFIX + npc_id for npc_id in npc_ids)
    valid.update(combat_distance_field(actor_id, npc_id) for actor_id in actor_ids for npc_id in npc_ids)
    if set(form) - valid:
        raise ValueError("战斗准备含未知人物、距离或混用字段，尚未开战。")
    selected = [npc_id for npc_id in npc_ids if NPC_FIELD_PREFIX + npc_id in form]
    if len(selected) > 8 or any(form[NPC_FIELD_PREFIX + npc_id] != "true" for npc_id in selected):
        raise ValueError("请明确勾选本次加入的 NPC，一次最多 8 名。")
    matrix: dict[str, dict[str, int]] = {}
    for actor_id in actor_ids:
        for npc_id in selected:
            raw = form.get(combat_distance_field(actor_id, npc_id), "").strip()
            if not re.fullmatch(r"[0-9]{1,5}", raw) or not 0 <= int(raw) <= 12000:
                raise ValueError("请逐对填写所选人物的初始距离（0-12000 英尺整数），尚未开战。")
            matrix.setdefault(actor_id, {})[npc_id] = int(raw)
    return selected, matrix, {}
