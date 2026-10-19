from __future__ import annotations

from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.dependencies import set_local_llm_service
from coc_runner.application.local_ai_configuration import (
    LocalAIConfiguration, SavedLocalAIConfiguration, read_installed_models,
)
from coc_runner.domain.errors import ConflictError


router = APIRouter(prefix="/app/local-ai", tags=["web-app"])
PROVIDERS = {"ollama": "Ollama（已安装的本地模型）", "openai_compatible": "本机 OpenAI 兼容服务", "llamacpp": "本机 llama.cpp 服务"}


def _page(
    saved: SavedLocalAIConfiguration, *, message: str = "", models: list[str] | None = None,
    values: LocalAIConfiguration | None = None, status_code: int = 200,
) -> HTMLResponse:
    from coc_runner.api.routes.web_app import _render_sidebar
    config = values or saved.configuration
    options = ''.join(f'<option value="{key}"{" selected" if key == config.provider else ""}>{escape(label)}</option>'
                      for key, label in PROVIDERS.items())
    choices = ''.join(f'<option value="{escape(model, quote=True)}"></option>' for model in models or [])
    active = saved.configuration
    state = f'已启用：{PROVIDERS[active.provider]} · {active.model}' if active.enabled else '人工主持模式（本地 AI 未启用）'
    warning = ('保存的模型设置损坏或不受支持，已安全停用；原存档仍可人工游玩。请重新核对并保存设置。'
               if not saved.configuration_valid else '')
    body = f'''<header class="page-header"><p class="eyebrow">可选辅助</p><h1>本地 AI 设置</h1>
      <p>不用设置环境变量。连接本机已经运行的服务，为主持人准备可编辑草稿；不用 AI 也能继续游玩。</p>
      <a href="/app/sessions" class="button-link">返回会话列表</a></header>
      <section class="surface" id="local-ai-current"><h2>{escape(state)}</h2>
      <p>{escape(message)}</p><p>{escape(warning)}</p>
      <p>这些设置属于本机工作台，重启后继续使用；保存、启用和页面刷新都不会生成叙事。每次生成仍须在主持台选中声明并单独确认。</p></section>
      <section class="surface"><h2>连接已运行的本地模型</h2>
      <form method="post" action="/app/local-ai" class="form-stack">
        <input type="hidden" name="revision" value="{saved.revision}" />
        <label>服务类型<select name="provider">{options}</select></label>
        <label>本机服务地址<input name="base_url" value="{escape(config.base_url, quote=True)}" placeholder="http://127.0.0.1:11434" maxlength="200" required /></label>
        <p class="helper">填写服务根地址或 /v1 地址，不是 /api/generate、/completion 等生成接口。只接受 localhost、127.0.0.1 或 ::1，不需要密钥。</p>
        <label>模型名称<input name="model" list="installed-models" value="{escape(config.model, quote=True)}" placeholder="先检查模型列表，再选择已安装的模型" maxlength="120" autocomplete="off" /></label>
        <datalist id="installed-models">{choices}</datalist>
        <label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required /> 我确认这是本机已运行的服务，并同意本次检查或启用；不会自动启动或下载模型。</label>
        <div class="button-row"><button name="operation" value="inspect" type="submit" class="button-button secondary">检查连接并列出模型</button>
        <button name="operation" value="enable" type="submit" class="button-button">启用并保存设置</button></div>
      </form><p class="helper">检查只读取一次模型列表，不做试生成、不重试、不保存服务原始响应。无法读取列表时可填写已知模型名称；实际生成失败仍可人工裁定。首次模型加载可能较慢，每次请求有超时限制。</p></section>
      <section class="surface"><h2>随时切回人工主持</h2><p>停用不会删除已有草稿或已审定记录。正在等待的旧模型请求不会在停用后写入新草稿。</p>
      <form method="post" action="/app/local-ai"><input type="hidden" name="revision" value="{saved.revision}" />
        <button name="operation" value="disable" type="submit" class="button-button secondary">停用 AI，继续人工主持</button></form></section>'''
    return render_web_app_shell(title="本地 AI 设置", sidebar_html=_render_sidebar(active_section="local_ai"),
                                body_html=body, status_code=status_code)


@router.get("", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    request.app.state.local_ai_configuration.synchronize(lambda llm: set_local_llm_service(request.app, llm))
    return _page(request.app.state.local_ai_configuration.current())


@router.post("", response_class=HTMLResponse)
async def settings_submit(request: Request) -> Response:
    from coc_runner.api.routes.web_app import _read_form_payload
    form = await _read_form_payload(request)
    service = request.app.state.local_ai_configuration
    try:
        revision = form.get("revision") or ""
        if not revision.isascii() or not revision.isdecimal() or not 0 <= int(revision) <= 2**53 - 1:
            raise ValueError("设置版本无效，请重新打开页面。")
        operation = form.get("operation")
        if operation == "disable":
            configuration = service.current().configuration.model_copy(update={"enabled": False})
        else:
            if operation not in {"inspect", "enable"} or form.get("confirmed") != "true":
                raise ValueError("请先明确确认本次本机服务操作。")
            if operation == "enable" and not (form.get("model") or "").strip():
                raise ValueError("启用前请选择模型；可以先检查已安装模型列表。")
            configuration = LocalAIConfiguration(
                enabled=operation == "enable", provider=form.get("provider") or "ollama",
                base_url=form.get("base_url") or "", model=form.get("model") or "",
            )
        if operation == "inspect":
            models = await run_in_threadpool(read_installed_models, configuration)
            return _page(service.current(), values=configuration, models=models,
                         message=f"找到 {len(models)} 个可选模型。请选择名称后，再单独启用并保存。")
        await run_in_threadpool(service.save, int(revision), configuration,
                                lambda llm: set_local_llm_service(request.app, llm))
        return RedirectResponse("/app/local-ai", status_code=303)
    except (ValueError, ConflictError) as exc:
        message = "设置格式无效；仅接受本机地址和合法模型名称，不接受密钥。" if isinstance(exc, ValidationError) else str(exc)
        return _page(service.current(), message=message, status_code=409 if isinstance(exc, ConflictError) else 400)
