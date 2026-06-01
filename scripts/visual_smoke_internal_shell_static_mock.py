from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_ELECTRON_BINARY = (
    PROJECT_ROOT
    / "desktop"
    / "electron"
    / "node_modules"
    / ".bin"
    / ("electron.cmd" if os.name == "nt" else "electron")
)

REQUIRED_TEXT_CHECKS: dict[str, tuple[str, ...]] = {
    "AI Sandbox": ("AI Sandbox",),
    "Internal shell mock": ("Internal shell mock",),
    "Sandbox only": ("Sandbox only",),
    "Artifacts only": ("Artifacts only",),
    "Not authoritative": ("Not authoritative",),
    "No canonical mutation": ("No canonical mutation",),
    "Safety Boundary Cards": ("Safety Boundary Cards",),
    "No DB write": ("No DB write",),
    "No provider required": ("No provider required",),
    "No review enqueue": ("No review enqueue",),
    "No auto approve": ("No auto approve",),
    "No table-loop": ("No table-loop",),
    "No behavior memory update": ("No behavior memory update",),
    "Requires human review": ("Requires human review",),
    "Available Sandbox Modes": ("Available Sandbox Modes",),
    "Fake full-auto sandbox": ("Fake full-auto sandbox",),
    "Provider-backed one-round mocked": ("Provider-backed one-round mocked",),
    "Provider real-mode fake-server evidence": ("Provider real-mode fake-server evidence",),
    "Manual provider smoke optional/skipped": ("Manual provider smoke optional/skipped",),
    "Review handoff preview": ("Review handoff preview",),
    "Artifact Browser": ("Artifact Browser",),
    "Run Launcher Placeholder": ("Run Launcher Placeholder",),
    "Run History / Replay Placeholder": ("Run History / Replay Placeholder",),
    "Observer Report Viewer Placeholder": ("Observer Report Viewer Placeholder",),
    "Review Handoff Viewer Placeholder": ("Review Handoff Viewer Placeholder",),
    "Diagnostics / Safety Scan Panel": ("Diagnostics / Safety Scan Panel",),
    "Disabled until explicit preflight": (
        "Disabled until explicit preflight",
        "disabled until explicit preflight",
    ),
    "not DraftAction": ("not DraftAction",),
    "not ReviewedAction": ("not ReviewedAction",),
    "Generated Full-Auto M0 Demo": ("Generated Full-Auto M0 Demo",),
    "Mock-provider cyber-cricket preview": ("Mock-provider cyber-cricket preview",),
    "Ready": ("Ready",),
    "Generated scenario": ("Generated scenario",),
    "Generated party": ("Generated party",),
    "AI KP + AI PL multi-round run": ("AI KP + AI PL multi-round run",),
    "HTML report": ("HTML report",),
    "Visual smoke": ("Visual smoke",),
    "Index / manifest": ("Index / manifest",),
    "Replay / Observer Viewer": ("Replay / Observer Viewer",),
    "CoC rule cue summary": ("CoC rule cue summary",),
    "Clue progression": ("Clue progression",),
    "Variant Gallery": ("Variant Gallery",),
    "Seeded variant gallery": ("Seeded variant gallery",),
    "fog-hotel": ("fog-hotel",),
    "locked-museum": ("locked-museum",),
    "midnight-train": ("midnight-train",),
    "Cyber-cricket variant gallery": ("Cyber-cricket variant gallery",),
    "Scenario premise comparison": ("Scenario premise comparison",),
    "Replay viewer links": ("Replay viewer links",),
    "Telemetry diagnostic gallery": ("Telemetry diagnostic gallery",),
    "塞博斗蛐蛐可看性诊断": ("塞博斗蛐蛐可看性诊断",),
    "Cyber-cricket telemetry diagnostic gallery": (
        "Cyber-cricket telemetry diagnostic gallery",
    ),
    "viewer_readiness_score": ("viewer_readiness_score",),
    "run_quality_label": ("run_quality_label",),
    "demo-ready": ("demo-ready",),
    "needs-more-clues": ("needs-more-clues",),
    "stopped-for-adjudication": ("stopped-for-adjudication",),
    "needs-more-player-action": ("needs-more-player-action",),
    "需要更多线索": ("需要更多线索",),
    "需要 Keeper 裁定": ("需要 Keeper 裁定",),
    "需要更多玩家行动": ("需要更多玩家行动",),
    "M0 demo index path": (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html",
    ),
    "M0 demo manifest path": (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-manifest.json",
    ),
    "M0 demo replay viewer HTML path": (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.html",
    ),
    "M0 demo replay viewer Markdown path": (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer.md",
    ),
    "M0 demo replay viewer smoke path": (
        r"build-artifacts\local-model-baseline\phase26a\generated-full-auto-replay-viewer-smoke.json",
    ),
    "Variant gallery index path": (
        r"build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-index.html",
    ),
    "Variant gallery manifest path": (
        r"build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-manifest.json",
    ),
    "Variant gallery smoke path": (
        r"build-artifacts\local-model-baseline\phase28b\generated-full-auto-variant-gallery-smoke.json",
    ),
    "Telemetry diagnostic gallery path": (
        r"build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.html",
    ),
    "Telemetry diagnostic gallery JSON path": (
        r"build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery.json",
    ),
    "Telemetry diagnostic gallery smoke path": (
        r"build-artifacts\local-model-baseline\phase36d\cyber-cricket-telemetry-diagnostic-gallery-smoke.json",
    ),
    "M0 demo launcher command": (
        r"coc_runner.cli.ai_sandbox_generated_full_auto_m0_launcher",
    ),
    "M0 demo visual smoke command": (
        r"scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py",
    ),
    "Variant gallery build command": (
        r"scripts\build_generated_full_auto_variant_gallery.py",
    ),
    "Variant gallery visual smoke command": (
        r"scripts\visual_smoke_generated_full_auto_variant_gallery.py",
    ),
    "Mock provider only": ("Mock provider only",),
    "Artifact-only": ("Artifact-only",),
    "No real provider": ("No real provider",),
    "Requires human review for handoff": ("Requires human review for handoff",),
    "Open local file": ("Open local file", "Open generated-full-auto-m0-demo-index.html"),
    "Run real provider": ("Run real provider",),
    "Enqueue review": ("Enqueue review",),
    "Apply canonical mutation": ("Apply canonical mutation",),
    "Command-copy actions": ("Command-copy actions",),
    "Copy M0 launcher command": ("Copy M0 launcher command",),
    "Copy visual smoke command": ("Copy visual smoke command",),
    "Open generated index path": ("Open generated index path",),
    "Open replay viewer path": ("Open replay viewer path",),
    "Copy variant gallery build command": ("Copy variant gallery build command",),
    "Copy variant gallery visual smoke command": (
        "Copy variant gallery visual smoke command",
    ),
    "Open variant gallery path": ("Open variant gallery path",),
    "Open telemetry diagnostic gallery path": ("Open telemetry diagnostic gallery path",),
    "Copy real-provider manual smoke template": (
        "Copy real-provider manual smoke template",
    ),
    "copy_only=true": ("copy_only=true",),
    "exec_bound=false": ("exec_bound=false",),
    "mutation_callback_bound=false": ("mutation_callback_bound=false",),
    "Requires operator action": ("Requires operator action",),
    "No process manager": ("No process manager",),
    "No auto-start model": ("No auto-start model",),
}

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "AI_PLAYER_SECRET_MARKER",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)

MISLEADING_PHRASES = (
    "created DraftAction",
    "created ReviewedAction",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "production UI route enabled",
    "real provider started",
    "DB write completed",
    "production route enabled",
)

ALLOWED_BOUNDARY_PHRASES = (
    "Not authoritative",
    "No canonical mutation",
    "No real provider",
    "No review enqueue",
    "No table-loop",
    "No behavior memory update",
    "not DraftAction",
    "not ReviewedAction",
    "Disabled until explicit preflight",
    "disabled until explicit preflight",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only visual smoke for the AI sandbox internal shell static mock. "
            "This reads one explicitly supplied HTML artifact, optionally captures a "
            "local screenshot, and never starts app routes, DB, model, shim, provider, "
            "review flow, or table automation."
        )
    )
    parser.add_argument("--html", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--skip-screenshot", action="store_true")
    return parser


def run_visual_smoke(
    *,
    html_path: Path,
    output_dir: Path,
    width: int = 1280,
    height: int = 720,
    skip_screenshot: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    screenshot_path = output_dir / f"ai-sandbox-internal-shell-static-mock-{width}x{height}.png"
    json_path = output_dir / f"ai-sandbox-internal-shell-static-mock-{width}x{height}.json"
    report_path = output_dir / "ai-sandbox-internal-shell-static-mock-visual-smoke.md"
    payload: dict[str, object] = {
        "success": False,
        "html_path": str(html_path),
        "screenshot_path": str(screenshot_path),
        "json_path": str(json_path),
        "report_path": str(report_path),
        "width": 0,
        "height": 0,
        "requested_width": width,
        "requested_height": height,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_size_bytes": 0,
        "screenshot_runtime": None,
        "screenshot_error": None,
        "production_db_touched": False,
        "real_provider_touched": False,
        "model_or_shim_started": False,
        "ui_route_changed": False,
        "review_enqueued": False,
        "canonical_state_mutated": False,
        "behavior_memory_updated": False,
    }

    try:
        html_source = html_path.read_text(encoding="utf-8")
    except OSError as exc:
        payload.update(
            {
                "source_success": False,
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXT_CHECKS),
                "forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "layout_notes": ["HTML source could not be read."],
            }
        )
        _write_json(json_path, payload)
        _write_report(report_path, payload)
        return payload

    source_checks = scan_html_source(html_source)
    payload.update(source_checks)

    if skip_screenshot:
        payload["screenshot_error"] = "skipped"
        payload["success"] = bool(source_checks["source_success"])
        _write_json(json_path, payload)
        _write_report(report_path, payload)
        return payload

    payload["screenshot_attempted"] = True
    try:
        payload.update(
            _capture_screenshot(
                html_path=html_path,
                screenshot_path=screenshot_path,
                output_dir=output_dir,
                width=width,
                height=height,
            )
        )
    except RuntimeError as exc:
        payload["screenshot_error"] = str(exc)

    payload["success"] = bool(source_checks["source_success"]) and bool(
        payload.get("screenshot_captured")
    )
    _write_json(json_path, payload)
    _write_report(report_path, payload)
    return payload


def scan_html_source(html_source: str) -> dict[str, object]:
    required_source = html_source.casefold()
    lowered_scan = _strip_allowed_boundary_phrases(html_source).casefold()
    missing_required = [
        label
        for label, variants in REQUIRED_TEXT_CHECKS.items()
        if not any(variant.casefold() in required_source for variant in variants)
    ]
    script_tag_hits = ["<script"] if "<script" in required_source else []
    external_asset_hits = [
        marker
        for marker in (
            'src="http',
            "src='http",
            'href="http',
            "href='http",
            "https://",
        )
        if marker in required_source
    ]
    remote_image_hits = ["<img"] if "<img" in required_source else []
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered_scan
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered_scan
    ]
    layout_notes = [
        "First screen should show AI Sandbox, internal shell mock, sandbox-only, and artifact-only boundary badges.",
        "Artifact browser groups, placeholder panels, and diagnostics should remain readable without external assets.",
    ]
    return {
        "source_success": not missing_required
        and not forbidden_hits
        and not misleading_hits
        and not script_tag_hits
        and not external_asset_hits
        and not remote_image_hits,
        "required_text": list(REQUIRED_TEXT_CHECKS),
        "missing_required_text": missing_required,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "script_tag_hits": script_tag_hits,
        "external_asset_hits": external_asset_hits,
        "remote_image_hits": remote_image_hits,
        "layout_notes": layout_notes,
    }


def _capture_screenshot(
    *,
    html_path: Path,
    screenshot_path: Path,
    output_dir: Path,
    width: int,
    height: int,
) -> dict[str, object]:
    electron = _local_electron_command()
    if electron is not None:
        runtime = "electron"
        capture_script = _write_electron_capture_script(output_dir)
        command = [
            *electron,
            str(capture_script),
            str(html_path.resolve()),
            str(screenshot_path.resolve()),
            str(width),
            str(height),
        ]
    else:
        browser = _installed_browser_command()
        if browser is None:
            raise RuntimeError(
                "No local Electron, Edge, Chrome, or Chromium binary was found; "
                "source checks still ran, but screenshot capture is unavailable."
            )
        runtime = browser[0]
        browser_profile = output_dir / "browser-profile"
        command = [
            *browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            f"--user-data-dir={browser_profile.resolve()}",
            f"--window-size={width},{height}",
            f"--screenshot={screenshot_path.resolve()}",
            html_path.resolve().as_uri(),
        ]

    screenshot_path.unlink(missing_ok=True)
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Internal shell static mock screenshot capture failed: "
            f"runtime={runtime}; stdout={completed.stdout}; stderr={completed.stderr}"
        )
    _wait_for_screenshot(screenshot_path)
    if not screenshot_path.exists():
        raise RuntimeError(f"Screenshot was not written: {screenshot_path}")
    actual_width, actual_height = _png_dimensions(screenshot_path)
    if (actual_width, actual_height) != (width, height):
        raise RuntimeError(
            f"Screenshot dimensions were {actual_width}x{actual_height}, expected {width}x{height}."
        )
    size = screenshot_path.stat().st_size
    if size <= 0:
        raise RuntimeError(f"Screenshot is empty: {screenshot_path}")
    return {
        "screenshot_captured": True,
        "screenshot_runtime": runtime,
        "width": actual_width,
        "height": actual_height,
        "screenshot_size_bytes": size,
    }


def _wait_for_screenshot(screenshot_path: Path) -> None:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if screenshot_path.exists() and screenshot_path.stat().st_size > 0:
            return
        time.sleep(0.1)


def _local_electron_command() -> list[str] | None:
    if LOCAL_ELECTRON_BINARY.exists():
        return [str(LOCAL_ELECTRON_BINARY)]
    electron = shutil.which("electron.cmd") or shutil.which("electron")
    return [electron] if electron else None


def _installed_browser_command() -> list[str] | None:
    candidates = [
        shutil.which("msedge.cmd"),
        shutil.which("msedge"),
        shutil.which("chrome.cmd"),
        shutil.which("chrome"),
        shutil.which("chromium.cmd"),
        shutil.which("chromium"),
    ]
    if os.name == "nt":
        candidates.extend(
            [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ]
        )
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return [str(candidate)]
    return None


def _write_electron_capture_script(output_dir: Path) -> Path:
    script_path = output_dir / "electron-internal-shell-static-mock-capture.cjs"
    script_path.write_text(
        """
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const { pathToFileURL } = require("url");

const [htmlPath, screenshotPath, widthText, heightText] = process.argv.slice(2);
const width = Number(widthText);
const height = Number(heightText);

app.disableHardwareAcceleration();

app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width,
    height,
    show: false,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
    },
  });
  await win.loadURL(pathToFileURL(htmlPath).toString());
  await new Promise((resolve) => setTimeout(resolve, 500));
  const image = await win.webContents.capturePage();
  fs.writeFileSync(screenshotPath, image.toPNG());
  win.close();
  app.quit();
});
""".strip(),
        encoding="utf-8",
    )
    return script_path


def _png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"Screenshot is not a PNG: {path}")
    return struct.unpack(">II", header[16:24])


def _strip_allowed_boundary_phrases(value: str) -> str:
    stripped = value
    for phrase in ALLOWED_BOUNDARY_PHRASES:
        stripped = stripped.replace(phrase, "")
        stripped = stripped.replace(phrase.casefold(), "")
    return stripped


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


def _write_report(path: Path, payload: dict[str, object]) -> None:
    path.write_text(
        "\n".join(
            (
                "# AI Sandbox Internal Shell Static Mock Visual Smoke",
                "",
                f"- success: `{str(bool(payload.get('success'))).lower()}`",
                f"- source_success: `{str(bool(payload.get('source_success'))).lower()}`",
                f"- screenshot_captured: `{str(bool(payload.get('screenshot_captured'))).lower()}`",
                f"- width: `{payload.get('width')}`",
                f"- height: `{payload.get('height')}`",
                f"- screenshot_size_bytes: `{payload.get('screenshot_size_bytes')}`",
                f"- missing_required_text: `{payload.get('missing_required_text')}`",
                f"- forbidden_marker_hits: `{payload.get('forbidden_marker_hits')}`",
                f"- misleading_phrase_hits: `{payload.get('misleading_phrase_hits')}`",
                f"- script_tag_hits: `{payload.get('script_tag_hits')}`",
                f"- external_asset_hits: `{payload.get('external_asset_hits')}`",
                f"- remote_image_hits: `{payload.get('remote_image_hits')}`",
                "- production_db_touched: `false`",
                "- real_provider_touched: `false`",
                "- ui_route_changed: `false`",
                "- review_enqueued: `false`",
                "- canonical_state_mutated: `false`",
                "- behavior_memory_updated: `false`",
                "",
            )
        ),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    payload = run_visual_smoke(
        html_path=Path(args.html),
        output_dir=Path(args.output_dir),
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
    )
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload.get("success") else 2


if __name__ == "__main__":
    raise SystemExit(main())
