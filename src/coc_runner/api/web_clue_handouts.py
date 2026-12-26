from html import escape
from typing import Any

from coc_runner.domain.check_difficulty import CheckDifficulty, difficulty_label
from coc_runner.domain.scenario_authoring import HandoutInsert, HandoutReading
from coc_runner.domain.scenario_authoring_limits import EXTRA_EDITIONS, INSERT_FIELDS
from coc_runner.domain.scenario_handouts import ReceivedPage


def _parse_observations(data: dict[str, Any], number: int) -> None:
    scene = data.pop("observation_scene")
    if scene:
        if not scene.isdecimal() or len(scene) > INSERT_FIELDS["insert_observation_scene"]:
            raise ValueError(f"线索 {number} 的复查地点请填场景编号。")
        data["observation_scene"] = int(scene)
    editions = []
    for n in EXTRA_EDITIONS:
        day, time, text = (data.pop(f"v{n}_{key}") for key in ("day", "time", "text"))
        if not (day or time or text):
            continue
        if n != len(editions) + 3 or not day.isdecimal() or len(day) > 4 or not time or not text:
            raise ValueError(f"线索 {number} 请从第 3 版起连续填写每一版的日数、时刻和全文。")
        editions.append({"starts": {"day": int(day), "time": time}, "text": text})
    if editions:
        data["later_editions"] = editions


def _parse_reading(data: dict[str, Any], number: int) -> dict[str, Any] | None:
    values = {field: data.pop(field) for field in (
        "language", "minimum", "interpreters", "study_scene", "study_minutes", "study_difficulty", "study_extra_minutes",
    )}
    if not any(values.values()):
        return None
    if not values["language"] or not values["minimum"]:
        raise ValueError(f"线索 {number} 的解读条件请写齐语种和自行读懂所需的技能值。")
    reading: dict[str, Any] = {"language": values["language"]}
    if difficulty := values["study_difficulty"]:
        if difficulty not in {level.value for level in CheckDifficulty}:
            raise ValueError(f"线索 {number} 的查阅难度无效。")
        reading["study_difficulty"] = difficulty
    for key in ("minimum", "study_scene", "study_minutes", "study_extra_minutes"):
        if value := values[key]:
            if not value.isdecimal() or len(value) > INSERT_FIELDS["insert_" + key]:
                raise ValueError(f"线索 {number} 的解读门槛、地点编号和分钟数请填写正整数。")
            reading[key] = int(value)
    if names := values["interpreters"]:
        tokens = [part.strip() for part in names.replace("，", ",").split(",")]
        if len(names) > INSERT_FIELDS["insert_interpreters"] or any(not token.isdecimal() for token in tokens):
            raise ValueError(f"线索 {number} 的译者请填写 NPC 编号，多人用逗号分隔。")
        reading["interpreters"] = [int(token) for token in tokens]
    return reading


def parse_insert(row: dict[str, Any], number: int) -> dict[str, Any] | None:
    data = {key.removeprefix("insert_"): row.pop(key) for key in INSERT_FIELDS}
    if not any(data.values()):
        return None
    if not data["text"] or not data["title"]:
        raise ValueError(f"线索 {number} 的附页请同时填写标题与内容。")
    if reading := _parse_reading(data, number):
        data["reading"] = reading
    _parse_observations(data, number)
    required = data.pop("requires_clue")
    day, time = data.pop("day"), data.pop("time")
    if required:
        if not required.isdecimal() or len(required) > INSERT_FIELDS["insert_requires_clue"]:
            raise ValueError(f"线索 {number} 的附页请填写一条线索编号。")
        data["requires_clue"] = int(required)
    if day or time or data["revised_text"]:
        if not day.isdecimal() or len(day) > 4 or not time or not data["revised_text"]:
            raise ValueError(f"线索 {number} 的附页换版请写齐第几日、时刻与新版内容。")
        data["revised_from"] = {"day": int(day), "time": time}
    return data


def insert_fields(page: HandoutInsert | None) -> dict[str, str]:
    if not page:
        return {}
    fields = {
        "insert_title": page.title, "insert_text": page.text,
        "insert_requires_clue": str(page.requires_clue or ""),
        "insert_day": str(page.revised_from.day) if page.revised_from else "",
        "insert_time": page.revised_from.time if page.revised_from else "",
        "insert_revised_text": page.revised_text,
        "insert_observation_scene": str(page.observation_scene or ""),
    }
    for n, edition in enumerate(page.later_editions, 3):
        fields[f"insert_v{n}_day"] = str(edition.starts.day)
        fields[f"insert_v{n}_time"] = edition.starts.time
        fields[f"insert_v{n}_text"] = edition.text
    if reading := page.reading:
        fields.update(insert_language=reading.language, insert_minimum=str(reading.minimum),
                      insert_interpreters=",".join(map(str, reading.interpreters)),
                      insert_study_scene=str(reading.study_scene or ""), insert_study_minutes=str(reading.study_minutes or ""),
                      insert_study_difficulty=reading.study_difficulty.value if reading.study_difficulty else "",
                      insert_study_extra_minutes=str(reading.study_extra_minutes or ""))
    return fields


def reading_instructions(reading: HandoutReading) -> str:
    routes = [f"{escape(reading.language)}技能达到 {reading.minimum}",
              "与同场持有原件的队友共读（对方语言达标或已收到同版译文，双方须同意）"]
    if reading.interpreters:
        routes.append("请在场且愿意帮忙的译者口译（NPC 编号 " + "、".join(map(str, reading.interpreters)) + "）")
    if reading.study_scene:
        routes.append(f"在场景 {reading.study_scene} 累计查阅 {reading.study_minutes} 分钟")
        if reading.study_difficulty:
            routes[-1] += (f"后由本人做{difficulty_label(reading.study_difficulty)}图书馆使用检定，"
                           f"未达标可再花 {reading.study_extra_minutes} 分钟补查，不重复掷骰")
    return "<p>译文交付，任选其一：" + "；".join(routes) + "。仍需主持人确认。</p>"


def render_insert_preview(page: HandoutInsert | None) -> str:
    if not page:
        return ""
    required = f"另需完整掌握线索 {page.requires_clue}。" if page.requires_clue else ""
    revision = (f'<p>自{page.revised_from.label(None)}（含）起改发：</p>'
                f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page.revised_text)}</p>'
                if page.revised_from else "")
    if page.observation_scene:
        required += f"仅在场景 {page.observation_scene} 现场复查。各版独立交付，不补发错过的内容。"
        revision += "".join(
            f'<p>自{item.starts.label(None)}（含）起改发：</p>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(item.text)}</p>'
            for item in page.later_editions
        )
    return (f'<details class="list-card"><summary>单独交付的附页 · {escape(page.title)}</summary>'
            f'<p>{required}仅在主持台按人确认交付。分享正文不附送。</p>'
            f'{reading_instructions(page.reading) if page.reading else ""}'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page.text)}</p>{revision}</details>')


def render_received_inserts(
    inserts: dict[str, ReceivedPage], clues: list[dict[str, Any]], pair_notes: dict[str, list[str]] | None = None,
) -> str:
    cards = []
    for clue in clues:
        if not (page := inserts.get(clue["clue_id"])):
            continue
        notes = "".join(f"<p>{escape(note)}</p>" for note in (pair_notes or {}).get(clue["clue_id"], []))
        if page.observations:
            entries = "".join(
                f'<div class="list-card"><strong>{escape(item.when)}</strong>'
                f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(item.text)}</p></div>'
                for item in page.observations
            )
            label = "对照我的记录" if len(page.observations) > 1 else "我的现场记录"
            body = (f'<h4>{label} · {escape(page.title)}</h4>'
                    '<div style="display:grid;gap:0.75rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))">'
                    f'{entries}</div>')
        else:
            body = f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(page.as_text())}</p>'
        cards.append(f'<article class="list-card"><h3>{escape(clue["title"])}</h3>{notes}{body}</article>')
    if not cards:
        return ""
    return ('<section class="surface" id="investigator-inserts" tabindex="-1"><h2>我收到的附页</h2>'
            '<p>这是守秘人当面交给你的版本。分享线索不会转发这些附页。</p>'
            + "".join(cards) + '</section>')


def render_clue_handout(text: str | None, *, keeper_preview: bool = False) -> str:
    if not text:
        return ""
    title = "玩家资料预览（完整交付时随线索发送）" if keeper_preview else "随线索获得的资料"
    return (
        f'<details class="list-card"><summary>{title}</summary>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</p></details>'
    )
