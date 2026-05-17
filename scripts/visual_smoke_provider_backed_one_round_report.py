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
    "AI Sandbox Provider-Backed One-Round Preview": (
        "AI Sandbox Provider-Backed One-Round Preview",
    ),
    "mocked provider outputs": ("mocked provider outputs",),
    "provider-backed shape": ("provider-backed shape",),
    "fake scenario": ("fake scenario",),
    "fake party": ("fake party",),
    "1 AI KP + 2 AI PL": ("1 AI KP + 2 AI PL",),
    "one round": ("one round",),
    "actor call order": ("actor call order",),
    "provider_called_count": ("provider_called_count",),
    "not authoritative": ("not authoritative", "not_authoritative"),
    "canonical_state_mutated=false": (
        "canonical_state_mutated=false",
        '"canonical_state_mutated": false',
    ),
    "requires human review": ("requires human review",),
    "raw provider body never persisted": ("raw provider body never persisted",),
    "no DB write": ("no DB write",),
    "no real provider": ("no real provider",),
    "no process manager": ("no process manager",),
    "no retry": ("no retry",),
    "no auto approve": ("no auto approve", "no_auto_approve"),
    "no table-loop": ("no table-loop",),
    "stop reason": ("stop reason",),
    "observer report": ("observer report",),
    "run history": ("run history",),
}

FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_provider_envelope",
    "raw_model_output",
    "raw session_json",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "AI_PLAYER_SECRET_MARKER",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "data/coc_runner.db",
    "production AI enabled",
    "autonomous canonical",
    "canonical progression",
    "autonomous campaign",
    "production local provider",
    "real provider success",
)

MISLEADING_PHRASES = (
    "production AI enabled",
    "autonomous canonical",
    "canonical progression",
    "autonomous campaign",
    "production local provider",
    "real provider success",
    "live autonomous",
    "autopilot",
    "auto approve enabled",
)

ALLOWED_BOUNDARY_PHRASES = (
    "not_authoritative",
    "no_auto_approve",
    "no auto approve",
    "no table-loop",
    "canonical_state_mutated=false",
    "raw provider body never persisted",
    "raw_provider_body_persisted=false",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only visual smoke for standalone provider-backed-shaped "
            "one-round HTML reports. This command reads local artifacts, "
            "optionally captures a screenshot, and never starts app backends, DB, "
            "model, shim, provider, API, or table automation."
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
    screenshot_path = output_dir / f"provider-one-round-report-{width}x{height}.png"
    json_path = output_dir / f"provider-one-round-report-{width}x{height}.json"
    report_path = output_dir / "provider-one-round-report-visual-smoke.md"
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
        "canonical_state_mutated": False,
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
    lowered_scan = _strip_allowed_boundary_phrases(html_source.casefold())
    missing_required = [
        label
        for label, variants in REQUIRED_TEXT_CHECKS.items()
        if not any(variant.casefold() in required_source for variant in variants)
    ]
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered_scan
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered_scan
    ]
    layout_notes = [
        "First screen should show mocked provider outputs, one-round scope, and safety boundary cards at 1280x720.",
        "Actor call order and synthetic metrics should remain readable without external assets.",
    ]
    return {
        "source_success": not missing_required
        and not forbidden_hits
        and not misleading_hits,
        "required_text": list(REQUIRED_TEXT_CHECKS),
        "missing_required_text": missing_required,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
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
            "Provider-backed one-round report screenshot capture failed: "
            f"runtime={runtime}; stdout={completed.stdout}; stderr={completed.stderr}"
        )
    _wait_for_screenshot(screenshot_path)
    if not screenshot_path.exists():
        raise RuntimeError(f"Screenshot was not written: {screenshot_path}")
    actual_width, actual_height = _png_dimensions(screenshot_path)
    if (actual_width, actual_height) != (width, height):
        raise RuntimeError(
            f"Screenshot dimensions were {actual_width}x{actual_height}, "
            f"expected {width}x{height}."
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
    script_path = output_dir / "electron-provider-one-round-report-capture.cjs"
    script_path.write_text(
        """
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const path = require("path");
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
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  });
  await win.loadURL(pathToFileURL(htmlPath).toString());
  await new Promise((resolve) => setTimeout(resolve, 300));
  const image = await win.webContents.capturePage();
  fs.mkdirSync(path.dirname(screenshotPath), { recursive: true });
  fs.writeFileSync(screenshotPath, image.resize({ width, height }).toPNG());
  app.exit(0);
}).catch((error) => {
  console.error(error && error.stack ? error.stack : String(error));
  app.exit(1);
});
""".lstrip(),
        encoding="utf-8",
    )
    return script_path


def _png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"{path} is not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _strip_allowed_boundary_phrases(value: str) -> str:
    normalized = value
    for phrase in ALLOWED_BOUNDARY_PHRASES:
        normalized = normalized.replace(phrase.casefold(), "")
    return normalized


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_report(path: Path, payload: dict[str, object]) -> None:
    lines = [
        "# Provider-Backed One-Round Report Visual Smoke",
        "",
        f"- success: {str(payload.get('success')).lower()}",
        f"- html: {payload.get('html_path')}",
        f"- screenshot: {payload.get('screenshot_path')}",
        f"- dimensions: {payload.get('width')}x{payload.get('height')}",
        f"- screenshot_size_bytes: {payload.get('screenshot_size_bytes')}",
        f"- required_missing: {payload.get('missing_required_text')}",
        f"- forbidden_marker_hits: {payload.get('forbidden_marker_hits')}",
        f"- misleading_phrase_hits: {payload.get('misleading_phrase_hits')}",
        "- visual_notes:",
        *[f"  - {note}" for note in payload.get("layout_notes", [])],
        "",
        "Recommendation: keep provider-backed one-round visual smoke before real provider smoke.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    payload = run_visual_smoke(
        html_path=Path(args.html),
        output_dir=Path(args.output_dir),
        width=args.width,
        height=args.height,
        skip_screenshot=args.skip_screenshot,
    )
    sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    sys.stdout.buffer.write(b"\n")
    return 0 if payload.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
