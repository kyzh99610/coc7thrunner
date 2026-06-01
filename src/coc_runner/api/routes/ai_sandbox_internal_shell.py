from __future__ import annotations

from html import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.application.ai_sandbox_internal_shell_view_model_adapter import (
    AiSandboxInternalShellLandingProps,
    AiSandboxInternalShellViewModelAdapter,
)


router = APIRouter(prefix="/app/internal", tags=["ai-sandbox-internal-shell"])
_ADAPTER = AiSandboxInternalShellViewModelAdapter()


@router.get("/ai-sandbox", response_class=HTMLResponse, include_in_schema=False)
def ai_sandbox_internal_shell(request: Request) -> HTMLResponse:
    settings = getattr(request.app.state, "settings", None)
    if not bool(getattr(settings, "enable_internal_ai_sandbox_shell", False)):
        raise HTTPException(status_code=404, detail="AI Sandbox internal shell is disabled.")

    view = build_sample_artifact_browser_view_model()
    props = _ADAPTER.adapt(view)
    validation = _ADAPTER.validate_props(props)
    if not validation.is_valid:
        raise HTTPException(status_code=500, detail="AI Sandbox internal shell props are invalid.")
    return HTMLResponse(content=render_ai_sandbox_internal_shell_html(props))


def render_ai_sandbox_internal_shell_html(
    props: AiSandboxInternalShellLandingProps,
) -> str:
    return "\n".join(
        (
            "<!doctype html>",
            '<html lang="zh-CN">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{escape(props.header_title)} Internal Shell</title>",
            "<style>",
            _css(),
            "</style>",
            "</head>",
            "<body>",
            '<main class="shell">',
            _render_header(props),
            _render_safety_cards(props),
            _render_modes(props),
            _render_m0_demo_cards(props),
            _render_artifact_rows(props),
            _render_sections(props),
            _render_disabled_actions(props),
            _render_diagnostics(props),
            "</main>",
            "</body>",
            "</html>",
        )
    )


def _render_header(props: AiSandboxInternalShellLandingProps) -> str:
    return f"""
      <section class="hero">
        <p class="eyebrow">Internal shell route scaffold · Internal shell mock-compatible surface</p>
        <h1>{escape(props.header_title)}</h1>
        <div class="badges">{_render_badges(props.header_badges)}</div>
        <p class="summary">{escape(" · ".join(props.boundary_copy))}</p>
      </section>
    """


def _render_safety_cards(props: AiSandboxInternalShellLandingProps) -> str:
    cards = "".join(
        f"""
        <article class="card">
          <h3>{escape(card.label)}</h3>
          <p>{escape(card.detail)}</p>
          <span>{escape(card.status)}</span>
        </article>
        """
        for card in props.safety_cards
    )
    return f"""
      <section class="panel">
        <h2>Safety Boundary Cards</h2>
        <div class="cards">{cards}</div>
      </section>
    """


def _render_modes(props: AiSandboxInternalShellLandingProps) -> str:
    modes = "".join(
        f"""
        <article class="card">
          <h3>{escape(card.label)}</h3>
          <p>{escape(card.description)}</p>
          <span>{escape(card.badge)}</span>
          <p>{escape(card.disabled_reason or "Static fixture mode")}</p>
        </article>
        """
        for card in props.mode_cards
    )
    return f"""
      <section class="panel">
        <h2>Available Sandbox Modes</h2>
        <div class="cards">{modes}</div>
      </section>
    """


def _render_m0_demo_cards(props: AiSandboxInternalShellLandingProps) -> str:
    cards = "".join(
        f"""
        <article class="card">
          <h3>{escape(card.title)}</h3>
          <p>{escape(card.subtitle)}</p>
          <span>{escape(card.status)}</span>
          <h4>Mode badges</h4>
          <p>{escape(' · '.join(card.mode_badges))}</p>
          <h4>Capabilities</h4>
          <ul>{_render_list(card.capabilities)}</ul>
          <h4>Path labels</h4>
          <ul>{_render_list(card.path_labels)}</ul>
          <h4>Command labels</h4>
          <ul>{_render_list(card.command_labels)}</ul>
          <h4>真实 provider 就绪状态 / Real-provider readiness</h4>
          {_render_real_provider_readiness(card.real_provider_readiness)}
          <h4>Command-copy actions</h4>
          <ul>{_render_command_copy_actions(card.command_copy_actions)}</ul>
          <h4>Disabled actions</h4>
          <ul>{_render_action_list(card.disabled_actions)}</ul>
          <h4>Boundary</h4>
          <p>{escape(' · '.join(card.boundary_copy))}</p>
        </article>
        """
        for card in props.m0_demo_cards
    )
    return f"""
      <section class="panel">
        <h2>M0 Demo Entry</h2>
        <div class="cards">{cards}</div>
      </section>
    """


def _render_artifact_rows(props: AiSandboxInternalShellLandingProps) -> str:
    rows = "".join(
        f"""
        <tr>
          <td>{escape(row.display_name)}</td>
          <td>{escape(row.source_mode)}</td>
          <td>{escape(row.artifact_kind)}</td>
          <td>{escape(row.safety_status)}</td>
          <td>{escape(row.run_id or "")}</td>
          <td><code>{escape(row.path_fingerprint)}</code></td>
          <td><code>{escape(row.content_fingerprint or "")}</code></td>
          <td>{escape(", ".join(_display_token(flag) for flag in row.boundary_flags))}</td>
        </tr>
        """
        for row in props.artifact_rows
    )
    return f"""
      <section class="panel">
        <h2>Artifact Browser</h2>
        <table>
          <thead>
            <tr>
              <th>Display name</th>
              <th>Source mode</th>
              <th>Artifact kind</th>
              <th>Safety</th>
              <th>Run id</th>
              <th>Path fingerprint</th>
              <th>Content fingerprint</th>
              <th>Boundary flags</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </section>
    """


def _render_sections(props: AiSandboxInternalShellLandingProps) -> str:
    sections = "".join(
        f"""
        <article class="card">
          <h3>{escape(section.title)}</h3>
          <p>{escape(section.summary)}</p>
          <span>items: {escape(str(section.item_count))}</span>
        </article>
        """
        for section in props.section_props
        if section.title != "Artifact Browser"
    )
    return f"""
      <section class="panel">
        <h2>Route Sections</h2>
        <div class="cards">{sections}</div>
      </section>
    """


def _render_disabled_actions(props: AiSandboxInternalShellLandingProps) -> str:
    actions = "".join(
        f"""
        <li>
          <strong>{escape(action.label)}</strong>
          <span>{escape(action.state.value)}</span>
          <p>{escape(action.explanation)}</p>
        </li>
        """
        for action in props.disabled_actions
    )
    return f"""
      <section class="panel">
        <h2>Disabled Actions</h2>
        <ul>{actions}</ul>
      </section>
    """


def _render_diagnostics(props: AiSandboxInternalShellLandingProps) -> str:
    diagnostics = props.diagnostics
    if diagnostics is None:
        return ""
    return f"""
      <section class="panel">
        <h2>Diagnostics / Safety Scan Panel</h2>
        <ul>
          <li>forbidden marker count: {escape(str(diagnostics.forbidden_marker_count))}</li>
          <li>misleading wording count: {escape(str(diagnostics.misleading_wording_count))}</li>
          <li>source visual smoke result: {escape(diagnostics.source_visual_smoke_result)}</li>
          <li>screenshot status: {escape(diagnostics.screenshot_status)}</li>
          <li>artifact fingerprint: <code>{escape(diagnostics.artifact_fingerprint)}</code></li>
        </ul>
      </section>
    """


def _render_badges(values: tuple[str, ...]) -> str:
    return "".join(f"<span>{escape(value)}</span>" for value in values)


def _render_list(values: tuple[str, ...]) -> str:
    return "".join(f"<li>{escape(value)}</li>" for value in values)


def _render_action_list(values: tuple[object, ...]) -> str:
    return "".join(
        f"""
        <li>
          <strong>{escape(getattr(action, 'label'))}</strong>
          <span>{escape(getattr(action, 'state').value)}</span>
          <p>{escape(getattr(action, 'explanation'))}</p>
        </li>
        """
        for action in values
    )


def _render_real_provider_readiness(readiness: object) -> str:
    if not isinstance(readiness, dict):
        return "<ul></ul>"
    missing = tuple(str(item) for item in readiness.get("missing_requirements", ()))
    presets = tuple(str(item) for item in readiness.get("available_provider_presets", ()))
    no_go = tuple(str(item) for item in readiness.get("no_go", ()))
    values = (
        f"status: {readiness.get('readiness_status', '')}",
        f"ready_to_run={str(readiness.get('ready_to_run', False)).lower()}",
        f"provider_called={str(readiness.get('provider_called', False)).lower()}",
        f"exec_bound={str(readiness.get('exec_bound', False)).lower()}",
        "mutation_callback_bound="
        f"{str(readiness.get('mutation_callback_bound', False)).lower()}",
        *missing,
        *presets,
        f"players={readiness.get('suggested_players', '')}",
        f"max_rounds={readiness.get('suggested_max_rounds', '')}",
        *no_go,
    )
    return f"<ul>{_render_list(values)}</ul>"


def _render_command_copy_actions(values: tuple[object, ...]) -> str:
    flags = "; ".join(
        (
            "copy_only=true",
            "exec_bound=false",
            "mutation_callback_bound=false",
            "Requires operator action",
            "No process manager",
            "No auto-start model",
            "No retry",
            "Raw provider body never persisted",
            "No DB write",
            "No review enqueue",
            "No canonical mutation",
            "No table-loop",
        )
    )
    return "".join(
        f"""
        <li>
          <strong>{escape(getattr(action, 'label'))}</strong>
          <p>{escape(getattr(action, 'description'))}</p>
          <span>{escape(flags)}</span>
          <code>{escape(getattr(action, 'command_text'))}</code>
        </li>
        """
        for action in values
    )


def _display_token(value: str) -> str:
    return value.replace("_", "-")


def _css() -> str:
    return """
      :root {
        color: #10201a;
        background: #f5f0e6;
        font-family: Georgia, 'Noto Serif SC', serif;
      }
      body { margin: 0; }
      .shell { max-width: 1180px; margin: 0 auto; padding: 32px; }
      .hero, .panel {
        border: 1px solid #d6c7a8;
        border-radius: 22px;
        background: #fffaf0;
        box-shadow: 0 18px 48px rgba(34, 28, 16, 0.12);
        margin-bottom: 22px;
        padding: 24px;
      }
      .eyebrow { letter-spacing: .08em; text-transform: uppercase; }
      .badges, .cards { display: flex; flex-wrap: wrap; gap: 12px; }
      .badges span, .card span {
        border-radius: 999px;
        background: #d9ead7;
        display: inline-block;
        padding: 6px 10px;
      }
      .card { background: #f7f1df; border-radius: 16px; padding: 14px; flex: 1 1 220px; }
      table { width: 100%; border-collapse: collapse; }
      th, td { border-bottom: 1px solid #dfd0b1; padding: 9px; text-align: left; }
      code { word-break: break-all; }
    """
