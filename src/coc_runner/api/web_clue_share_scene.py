from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.domain.clue_discovery import CLUE_CONTACT_CHANNEL_LABELS, clue_delivery_needs_remote_contact
from coc_runner.domain.models import ScenarioScene, VisibilityScope
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator


SCENE_FIELD_PREFIX = "introduce_scene__"
_REQUEST_SCENE_PREFIX = "request_scene__"
_REQUEST_SCENES_PRESENT = "scene_requests_explicit"


def render_clue_remote_contact(
    snapshot: Mapping[str, Any], *, source_actor_id: str, target_actor_ids: Sequence[str],
) -> str:
    current = snapshot.get("current_scene") or {}
    placements = snapshot.get("investigator_scenes") or {}

    def scene_of(actor: str) -> str:
        return str((placements.get(actor) or current).get("scene_id") or "")

    if not clue_delivery_needs_remote_contact(scene_of(source_actor_id), map(scene_of, target_actor_ids)):
        return ""
    options = "".join(f'<option value="{channel.value}">{escape(labels[0])}</option>'
                      for channel, labels in CLUE_CONTACT_CHANNEL_LABELS.items())
    return ('<fieldset><legend>异地线索交接</legend>'
            '<p>接收者不全在同一地点。只有本次线索及随附资料已经通过剧中联系方式送达，才能批准。'
            '仅口头概括可改用笔记摘要，不要直接发整份资料。</p>'
            '<label>已核实的联络方式<select name="remote_contact_channel" required>'
            f'<option value="">请选择</option>{options}</select></label>'
            '<label class="checkbox-row"><input type="checkbox" name="remote_contact_confirmed" value="true" required />'
            '我确认所选接收者已通过该方式收到完整内容</label></fieldset>')


def clue_remote_contact_form_values(form: Mapping[str, str]) -> dict[str, Any]:
    return {"remote_contact_channel": form.get("remote_contact_channel") or None,
            "remote_contact_confirmed": form.get("remote_contact_confirmed") == "true"}


def investigator_clue_share_scene_options(known_scenes: Sequence[dict[str, Any]]) -> dict[str, str]:
    return {scene["scene_id"]: scene["title"] for scene in known_scenes
            if scene.get("visibility_scope") == VisibilityScope.PUBLIC
            and scene.get("scene_id") and scene.get("title")}


def render_investigator_clue_share_scene_options(
    options: Mapping[str, str], *, selected: Collection[str] = (),
) -> str:
    marker = f'<input type="hidden" name="{_REQUEST_SCENES_PRESENT}" value="true" />'
    if not options:
        return marker
    choices = "".join(
        f'<label class="checkbox-row"><input type="checkbox" name="{_REQUEST_SCENE_PREFIX}{escape(scene_id, quote=True)}"'
        f' value="true"{" checked" if scene_id in selected else ""} />{escape(title)}</label>'
        for scene_id, title in options.items()
    )
    return (marker + ('<details open>' if selected else '<details>')
            + '<summary>可选：请一并介绍你已知的地点</summary>'
            '<p>只勾选本次要告诉上述队友的地点，最多 12 处。提交不公开内容、不开路也不移动；'
            'Keeper 会另行核对最终交付的名称与描述。</p><fieldset><legend>请介绍的地点</legend>'
            + choices + '</fieldset></details>')


def investigator_clue_share_scene_form_values(form: Mapping[str, str]) -> list[str] | None:
    selected = [key[len(_REQUEST_SCENE_PREFIX):] for key, value in form.items()
                if key.startswith(_REQUEST_SCENE_PREFIX) and value == "true"]
    return selected if selected or _REQUEST_SCENES_PRESENT in form else None


def render_clue_share_scene_choices(
    snapshot: Mapping[str, Any], *, source_actor_id: str, target_actor_ids: list[str],
    requested_scene_ids: list[str] | None = None,
) -> str:
    requested = set(requested_scene_ids) if requested_scene_ids is not None else None
    if requested_scene_ids == []:
        return '<p class="helper">本次只请求分享线索，未请求介绍地点。</p>'
    choices: list[str] = []
    for payload in (snapshot.get("scenario") or {}).get("scenes") or []:
        scene = ScenarioScene.model_validate(payload)
        if (scene.visibility_scope != VisibilityScope.PUBLIC
                or requested is not None and scene.scene_id not in requested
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
        return ('<p class="helper">申请附带的地点已不需要或不能介绍；可只批准线索。</p>'
                if requested else "")
    heading = ("核对调查员请求一并介绍的地点" if requested is not None
               else "可选：同时介绍本次交流的已知地点")
    return (
        f'<details class="clue-share-scene-choices"><summary>{heading}</summary>'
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
