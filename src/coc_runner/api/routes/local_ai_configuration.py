"""Choosing whether the keeper's drafts may be written by a model on this computer, and which one."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
import json
import re

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import set_local_llm_service
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_forms import read_form_payload
from coc_runner.application.local_ai_configuration import (
    DEFAULT_ENDPOINT, InstalledModel, LocalAIConfiguration, SavedLocalAIConfiguration, read_installed_models,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.toolbox.mcp import MCP_PATH


HERE = "/app/local-ai"
router = APIRouter(prefix=HERE, tags=["web-app"])
# What came of asking them all the same questions, and of whole games.
TRIED = {
    "qwen4:35b-a3b": "试过整局：讲得最好，判得最准，稍慢。要占 22 GB 显存",
    "qwen3.5:9b": "试过整局：又快又稳，推荐先用它。占 7 GB 左右显存",
    "qwen3:14b": "试过整局：情节通顺，慢一些",
}
SEATS = {"coc7-keeper": "《克苏鲁的呼唤》主持人", "coc7-investigator": "《克苏鲁的呼唤》玩家",
         "dnd5-dungeon-master": "《龙与地下城》主持人", "dnd5-player": "《龙与地下城》玩家"}
PROVIDERS = {"ollama": "Ollama", "openai_compatible": "LM Studio 等兼容 OpenAI 的软件", "llamacpp": "llama.cpp"}


def _hidden(values: Mapping[str, str]) -> str:
    return "".join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}" />' for name, value in values.items())


def _choices(models: Sequence[InstalledModel], where: Mapping[str, str], in_use: str) -> str:
    if not models:
        return ('<section class="surface"><h2>连上了，但里面还没有能用的模型</h2>'
                "<p>先在那个软件里下载一个会说中文的模型，再回来找一次。用 Ollama 的话，打开命令提示符，输入 <code>ollama pull qwen3.5:9b</code>，下载 6.6 GB。</p></section>")
    cards = "".join(
        f'<button class="choice-card" type="submit" name="model" value="{escape(model.name, quote=True)}" '
        f'aria-pressed="{str(model.name == in_use).lower()}"><strong>{escape(model.name)}</strong>'
        f"<span>{escape('。'.join(part for part in (model.note, TRIED.get(model.name, '')) if part))}</span></button>" for model in models)
    return (f'<section class="surface"><h2>点一个就开始用</h2><p class="helper">大的通常写得更好，也更慢。</p>'
            f'<form method="post" action="{HERE}">{_hidden({**where, "operation": "enable"})}<div class="choice-grid">{cards}</div></form></section>')


def _players(models: Sequence[InstalledModel], revision: Mapping[str, str], active: LocalAIConfiguration) -> str:
    """The AI players may speak with a model of their own, a small quick one for instance."""
    options = "".join(f'<option value="{escape(name, quote=True)}"{" selected" if name == active.player_model else ""}>{escape(label)}</option>'
                      for name, label in [("", "和主持人用同一个"), *((model.name, f"{model.name}  {model.note}".strip()) for model in models)])
    return (f'<section class="surface"><h2>AI 玩家可以另用一个</h2><p class="helper">比如主持人用大的，玩家用小的。显存放不下两个的话，来回换会很慢，那就用同一个。</p>'
            f'<form class="form-stack" method="post" action="{HERE}">{_hidden(revision)}<label>AI 玩家用的模型<select name="player_model">{options}</select></label>'
            '<button name="operation" value="players" type="submit" class="button-button secondary">就这样</button></form></section>')


def _address(request: Request) -> str:
    return f"{request.url.scheme}://{request.url.netloc}"


def _for_others(where: str) -> str:
    """The same rules and dice, for a model that runs in some other program."""
    seats = "".join(f"<li><code>{escape(where)}{MCP_PATH}/{name}</code>　{label}</li>" for name, label in SEATS.items())
    example = json.dumps({"mcpServers": {"paotuan": {"url": f"{where}{MCP_PATH}/coc7-keeper"}}}, ensure_ascii=False, indent=2)
    return (f'''<section class="surface" id="tools-for-others"><details><summary>给别的 AI 软件用（MCP）</summary>
        <p>LM Studio 这类能接 MCP 的软件，可以借用这里的规则、资料和骰子，让里面的模型跑团时不用自己算。只有规则，看不到你的团和存档。</p>
        <p>按它要坐的位置挑一个地址：</p><ul>{seats}</ul>
        <p>LM Studio 里打开 <code>mcp.json</code>，写成这样：</p><pre><code>{escape(example)}</code></pre>
        <p class="helper">跑团桌要开着才能用。</p></details></section>''')


def _page(
    saved: SavedLocalAIConfiguration, *, problem: str = "", models: Sequence[InstalledModel] | None = None,
    form: Mapping[str, str] | None = None, status_code: int = 200, where: str,
) -> HTMLResponse:
    from coc_runner.api.routes.web_app import _render_sidebar
    active = saved.configuration
    revision = {"revision": str(saved.revision)}
    typed = {"provider": active.provider, "base_url": active.base_url or DEFAULT_ENDPOINT, "model": active.model}
    for key in typed:
        written = str((form or {}).get(key) or "")
        # An address may carry a password by mistake: that one is not shown again.
        if written and not (key == "base_url" and re.search(r"[@?#]", written)):
            typed[key] = written
    options = "".join(f'<option value="{key}"{" selected" if key == typed["provider"] else ""}>{escape(label)}</option>'
                      for key, label in PROVIDERS.items())
    find = (f'<form method="post" action="{HERE}">{_hidden({**revision, "provider": active.provider, "base_url": active.base_url or DEFAULT_ENDPOINT})}'
            '<button name="operation" value="inspect" type="submit" class="button-button{tone}">{label}</button></form>')
    if active.enabled:
        now = (
            f"<h2>正在用 {escape(active.model)}</h2>{f'<p>AI 玩家用的是 {escape(active.player_model)}。</p>' if active.player_model else ''}<p>主持台上点“用 AI 起草”，写出来的先给主持人看。两个游戏都能让它主持或补位，在开新团时或主持台上选。第一次用要多等一会儿。</p>"
            f'<div class="toolbar">{find.format(tone=" secondary", label="换一个模型")}'
            f'<form method="post" action="{HERE}">{_hidden(revision)}'
            '<button name="operation" value="disable" type="submit" class="button-button ghost">不用了</button></form></div>')
    else:
        now = (
            "<h2>现在没有用 AI</h2>"
            + ("" if saved.configuration_valid else "<p>之前的设置读不出来了，请重新选。</p>")
            + "<p>先在这台电脑上装好并打开 Ollama（一个免费的软件，不用联网也能用），再点下面。</p>"
            f'<div class="toolbar">{find.format(tone="", label="找找这台电脑上的模型")}</div>')
    body = f"""<header class="page-head"><h1>本地 AI</h1><p>让这台电脑上的 AI 帮主持人写草稿，或者直接上桌主持、补位。不用它也能玩。</p></header>
      {f'<section class="detail-error" role="alert"><h2>没有成功</h2><p>{escape(problem)}</p></section>' if problem else ""}
      <section class="surface">{now}</section>
      {_choices(models, {**revision, "provider": typed["provider"], "base_url": typed["base_url"]}, active.model if active.enabled else "") if models is not None else ""}
      {_players(models, revision, active) if models and active.enabled else ""}
      <section class="surface"><details{" open" if form and models is None else ""}><summary>不是 Ollama，或者地址不一样</summary>
        <form method="post" action="{HERE}" class="form-stack">{_hidden(revision)}
          <div class="field-grid wide"><label>用的软件<select name="provider">{options}</select></label>
          <label>地址（只能是这台电脑）<input name="base_url" value="{escape(typed["base_url"], quote=True)}" maxlength="200" required /></label>
          <label>模型名字（可以先找再选）<input name="model" value="{escape(typed["model"], quote=True)}" maxlength="120" autocomplete="off" /></label></div>
          <div class="toolbar"><button name="operation" value="inspect" type="submit" class="button-button secondary">到这个地址找模型</button>
          <button name="operation" value="enable" type="submit" class="button-button secondary">就用上面写的</button></div>
        </form></details></section>"""
    body += _for_others(where)
    return render_web_app_shell(title="本地 AI", sidebar_html=_render_sidebar(active_section="local_ai"),
                                body_html=body, status_code=status_code)


@router.get("", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    request.app.state.local_ai_configuration.synchronize(lambda llm: set_local_llm_service(request.app, llm))
    return _page(request.app.state.local_ai_configuration.current(), where=_address(request))


@router.post("", response_class=HTMLResponse)
async def settings_submit(request: Request) -> Response:
    form = await read_form_payload(request)
    service = request.app.state.local_ai_configuration
    try:
        revision = form.get("revision") or ""
        if not revision.isascii() or not revision.isdecimal() or not 0 <= int(revision) <= 2**53 - 1:
            raise ValueError("这一页放得太久了，请重新打开。")
        operation = form.get("operation")
        before = service.current().configuration
        if operation == "disable":
            configuration = before.model_copy(update={"enabled": False})
        elif operation == "players":
            if not before.enabled:
                raise ValueError("请先选一个模型。")
            configuration = LocalAIConfiguration(**{**before.model_dump(), "player_model": form.get("player_model") or ""})
        elif operation in {"inspect", "enable"}:
            if operation == "enable" and not (form.get("model") or "").strip():
                raise ValueError("请先选一个模型。")
            configuration = LocalAIConfiguration(
                enabled=operation == "enable", provider=form.get("provider") or "ollama",
                base_url=form.get("base_url") or "", model=form.get("model") or "",
            )
            if (configuration.provider, configuration.base_url) == (before.provider, before.base_url):
                configuration.player_model = before.player_model
        else:
            raise ValueError("没有这个操作，什么都没有改。")
        if operation == "inspect":
            models = await run_in_threadpool(read_installed_models, configuration)
            return _page(service.current(), models=models, form=form, where=_address(request))
        await run_in_threadpool(service.save, int(revision), configuration,
                                lambda llm: set_local_llm_service(request.app, llm))
        return RedirectResponse(HERE, status_code=303)
    except (ValueError, ConflictError) as exc:
        problem = "地址或模型名字不对。地址只能是这台电脑，例如 http://127.0.0.1:11434。" if isinstance(exc, ValidationError) else str(exc)
        return _page(service.current(), problem=problem, form=form, where=_address(request), status_code=409 if isinstance(exc, ConflictError) else 400)
