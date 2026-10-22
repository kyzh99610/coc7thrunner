from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.domain.models import ScenarioScene, VisibilityScope
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator


SCENE_FIELD_PREFIX = "introduce_scene__"


def render_clue_share_scene_choices(
    snapshot: Mapping[str, Any], *, source_actor_id: str, target_actor_ids: list[str],
) -> str:
    choices: list[str] = []
    for payload in (snapshot.get("scenario") or {}).get("scenes") or []:
        scene = ScenarioScene.model_validate(payload)
        if (scene.visibility_scope != VisibilityScope.PUBLIC
                or not is_scene_known_to_investigator(scene, source_actor_id)
                or all(is_scene_known_to_investigator(scene, actor) for actor in target_actor_ids)):
            continue
        choices.append(
            '<article class="list-card"><label class="checkbox-row">'
            f'<input type="checkbox" name="{SCENE_FIELD_PREFIX}{escape(scene.scene_id, quote=True)}" value="true" />'
            f'同时介绍：{escape(scene.title)}</label>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(scene.summary)}</p></article>'
        )
    if not choices:
        return ""
    return (
        '<details class="clue-share-scene-choices"><summary>可选：同时介绍本次交流的已知地点</summary>'
        '<p>这里只列分享者已经知道、接收者尚未全员获知的地点资料。仅勾选桌上实际谈到的内容，'
        '最多 12 处；不默认选择。介绍不等于移动、入口解锁、现场安全或额外线索。</p>'
        + ''.join(choices)
        + '<label class="checkbox-row"><input type="checkbox" name="scene_introductions_confirmed" value="true" />'
        '我已核对勾选地点的完整名称与描述，确认仅介绍给本次线索分享的接收人</label>'
        '<p class="helper">只分享线索时，不勾选地点及这项确认。拒绝分享不会发送地点资料。</p></details>'
    )


def scene_introduction_form_values(form: Mapping[str, str]) -> dict[str, Any]:
    return {
        "scene_introduction_ids": [key[len(SCENE_FIELD_PREFIX):] for key, value in form.items()
                                   if key.startswith(SCENE_FIELD_PREFIX) and value == "true"],
        "scene_introductions_confirmed": form.get("scene_introductions_confirmed") == "true",
    }
