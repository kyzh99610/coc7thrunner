"""Handing over a finished scenario to be read, and watching it happen."""
from __future__ import annotations

from html import escape

from coc_runner.api.web_app_layout import LiveTable
from coc_runner.application.reading_room import Job

ROOM = "/app/scenarios/reading"
KINDS = ".pdf,.docx,.txt,.md"
_SAYS = {"reading": "正在读", "done": "读好了", "stopped": "停下了", "trouble": "没读成"}


def render_reading_choice(job: Job | None, *, ready: bool, dnd: bool = False) -> str:
    """The way in: on the page with one's own scenarios, or where a D&D table is opened."""
    if job is not None:
        return (f'<section class="surface" id="reading"><h2>{_SAYS[job.state]}《{escape(job.name)}》</h2><p>{escape(job.doing)}</p>'
                f'<div class="toolbar"><a class="button-link" href="{ROOM}">看看</a></div></section>')
    intro = "<p>手上有写好的本子？让本地 AI 从头读一遍，" + ("开成一张桌子，你在剧本里接着改。</p>" if dnd else "整理成一份草稿，你再接着改。</p>")
    if not ready:
        return (f'<section class="surface" id="reading"><h2>读一份现成的剧本</h2>{intro}'
                '<div class="toolbar"><a class="button-link secondary" href="/app/local-ai">先打开本地 AI</a></div></section>')
    return f"""<section class="surface" id="reading"><h2>读一份现成的剧本</h2>{intro}
      <form class="form-stack" method="post" action="{ROOM}" enctype="multipart/form-data">
        <input type="hidden" name="rules" value="{'dnd5' if dnd else 'coc7'}">
        <label>剧本（PDF、Word 或纯文本）<input type="file" name="book" accept="{KINDS}" required /></label>
        {'<label>玩家（几个人就用顿号隔开）<input name="players" maxlength="300" required autocomplete="off" /></label>' if dnd else ""}
        <details><summary>只读其中几页</summary><div class="field-grid">
          <label>从第几页<input type="number" name="first_page" min="1" max="2000" inputmode="numeric"></label>
          <label>到第几页<input type="number" name="last_page" min="1" max="2000" inputmode="numeric"></label></div>
          <p class="helper">只对 PDF 有用。整本战役太长，一次读一章。</p></details>
        <button class="button-button" type="submit">开始读</button></form>
      <p class="helper">文字只交给这台电脑上的模型，原文件不留。二十页大约几分钟，可以先去做别的。扫描件读不了。{'怪物的数据用公开规则里最像的一种。' if dnd else ""}</p></section>"""


def render_reading(job: Job) -> str:
    dnd = job.rules == "dnd5"
    back, where = ("/app/dnd/new", "开新团") if dnd else ("/app/scenarios/workcopies", "剧本")
    if job.state == "reading":
        body = (f'<div class="read-bar"><progress value="{job.done}" max="{max(1, job.of)}" aria-label="读到哪里了"></progress></div>'
                f'<p role="status">{escape(job.doing)}</p><form class="toolbar" method="post" action="{ROOM}/stop">'
                '<button class="button-button secondary" type="submit">停下</button></form>'
                '<p class="helper">这一页会自己更新，离开也不会断。</p>')
    elif job.state == "done":
        notes = "".join(f"<li>{escape(line)}</li>" for line in job.remarks)
        body = (('<p>桌子开好了，还没有开场。它会读错、读漏，开场前先到“剧本”里从头看一遍：场景接不接得上，检定和敌人合不合适。</p>' if dnd else
                 '<p>整理成草稿了。它会读错、读漏，开团前请从头看一遍：真相对不对，线索在不在该在的地方，结局写清楚了没有。</p>')
                + (f'<h2>特别留意</h2><ul class="meta-list">{notes}</ul>' if notes else "")
                + f'<div class="toolbar"><a class="button-link" href="{escape(job.href, quote=True)}">{"去这张桌子" if dnd else "打开草稿"}</a></div>')
    else:
        body = f'<p role="alert">{escape(job.doing)}</p>'
    done = "" if job.state == "reading" else (
        f'<form class="toolbar" method="post" action="{ROOM}/done">'
        f'<button class="button-button ghost" type="submit">{"收起" if job.state == "done" else "回去重选"}</button></form>')
    return (f'<header class="page-head"><h1>{_SAYS[job.state]}《{escape(job.name)}》</h1></header>'
            f'<section class="surface" id="reading-now">{body}{done}</section><p><a href="{back}">回到{where}</a></p>')


def watch(version: int) -> LiveTable:
    return LiveTable(changes_href=f"{ROOM}/changes", version=version, rejoin_href=ROOM)
