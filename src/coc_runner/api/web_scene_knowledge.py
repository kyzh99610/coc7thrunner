from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.models import ScenarioScene
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator


def render_keeper_scene_introductions(session_id: str, snapshot: dict[str, Any]) -> str:
    if snapshot.get("status") == "completed":
        return (
            '<article id="keeper-scene-introductions" class="list-card"><h3>地点信息介绍</h3>'
            '<p>本局已结束，地点资料只读，不再新增介绍；既有接收范围保持不变。</p></article>'
        )
    cards: list[str] = []
    for payload in (snapshot.get("scenario") or {}).get("scenes") or []:
        scene = ScenarioScene.model_validate(payload)
        if scene.visibility_scope.value != "public":
            continue
        recipients = [person for person in snapshot.get("participants") or []
                      if not is_scene_known_to_investigator(scene, person["actor_id"])]
        if not recipients:
            continue
        choices = "".join(
            '<label class="checkbox-row">'
            f'<input type="checkbox" name="introduce_actor__{escape(person["actor_id"], quote=True)}" value="true" />'
            f'{escape(person["display_name"])}</label>' for person in recipients
        )
        cards.append(f"""
          <details class="list-card"><summary>介绍地点：{escape(scene.title)}</summary>
            <p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(scene.summary)}</p>
            <form class="form-stack" method="post" action="/app/sessions/{quote(session_id, safe='')}/keeper/scenes/{quote(scene.scene_id, safe='')}/introduction">
              <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{snapshot['state_version']}" />
              <fieldset><legend>把上方地点介绍发给谁</legend>{choices}</fieldset>
              <label class="checkbox-row"><input type="checkbox" name="introduction_confirmed" value="true" required /> 我已审阅上方名称和完整描述，确认只介绍给勾选的调查员</label>
              <button class="button-button secondary" type="submit">确认介绍地点</button>
            </form>
          </details>
        """)
    return (
        '<article id="keeper-scene-introductions" class="list-card"><h3>地点信息介绍</h3>'
        '<p>剧情解锁不等于所有人已经知道。这里仅发送上方预览的名称与描述，不移动人物、'
        '不解锁入口、不传递线索正文，也不会改变其他人已知的信息。</p>'
        f'<div class="card-list">{"".join(cards) or "<p>本团调查员已获知全部可介绍的地点资料。</p>"}</div></article>'
    )
