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
    "AI Sandbox Live Shadow Loop Preview": ("AI Sandbox Live Shadow Loop Preview",),
    "real transport": ("real transport", "real_transport=true"),
    "mocked HTTP transport": ("mocked HTTP transport", "mocked_http_transport=true"),
    "real_network_call=false": ("real_network_call=false", '"real_network_call": false'),
    "copied DB": ("copied DB", "copied_db=true"),
    "real localhost dry-run": ("real localhost dry-run", "real_localhost_dry_run=true"),
    "one-round": ("one-round",),
    "not authoritative": ("not authoritative", "not_authoritative"),
    "no DB write": ("no DB write",),
    "no model call": ("no model call",),
    "no auto approve": ("no auto approve", "no_auto_approve"),
    "no table-loop": ("no table-loop", "no_table_loop"),
    "no process manager": ("no process manager", "no_process_manager=true"),
    "no retry": ("no retry", "no_retry=true"),
    "requires human review": ("requires human review", "requires_human_review"),
    "canonical_state_mutated=false": (
        "canonical_state_mutated=false",
        '"canonical_state_mutated": false',
    ),
    "Keeper": ("Keeper", "keeper"),
    "Player": ("Player", "player", "investigator"),
}

FORBIDDEN_MARKERS = (
    "raw provider body",
    "raw_model_output",
    "raw_provider_envelope",
    "raw_context",
    "raw session_json",
    "session_json",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "execute_directly",
    "mutate_state",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "table_loop",
    "autonomous campaign",
    "production AI enabled",
)

MISLEADING_PHRASES = (
    "production AI enabled",
    "autonomous campaign",
    "live autonomous",
    "autopilot",
    "auto approve enabled",
)

ALLOWED_BOUNDARY_PHRASES = (
    "raw provider body never persisted",
    "no_auto_approve",
    "no auto approve",
    "no-auto-approve",
    "no_table_loop",
    "no table-loop",
    "no table loop",
    "no-table-loop",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only visual smoke for real-transport-shaped mocked "
            "live-shadow-loop HTML artifacts. This command reads local artifacts, "
            "optionally captures a screenshot, and never starts the app, DB, "
            "model, shim, provider, API, or table automation."
        )
    )
    parser.add_argument("--html", required=True, help="Path to the local HTML artifact.")
    parser.add_argument("--output-dir", required=True, help="Directory for PNG/JSON/report smoke output.")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument(
        "--skip-screenshot",
        action="store_true",
        help="Run source-level checks only. Intended for unit tests or no-browser environments.",
    )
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
    screenshot_path = output_dir / f"real-transport-mocked-{width}x{height}.png"
    json_path = output_dir / f"real-transport-mocked-{width}x{height}.json"
    report_path = output_dir / "real-transport-mocked-visual-smoke.md"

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
        "real_network_call": False,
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
                "wrapping_check": False,
                "layout_notes": [
                    "HTML source was unavailable, so no visual layout checks were possible.",
                ],
            }
        )
        _write_json(json_path, payload)
        _write_report(report_path, payload)
        return payload

    source_checks = scan_html_source(
        html_source,
        required_corpus=_artifact_corpus(html_path, html_source),
    )
    payload.update(source_checks)

    if skip_screenshot:
        payload["screenshot_error"] = "skipped"
        payload["success"] = bool(source_checks["source_success"])
        _write_json(json_path, payload)
        _write_report(report_path, payload)
        return payload

    payload["screenshot_attempted"] = True
    try:
        capture = _capture_screenshot(
            html_path=html_path,
            screenshot_path=screenshot_path,
            output_dir=output_dir,
            width=width,
            height=height,
        )
        payload.update(capture)
    except RuntimeError as exc:
        payload["screenshot_error"] = str(exc)

    payload["success"] = bool(source_checks["source_success"]) and bool(
        payload.get("screenshot_captured")
    )
    _write_json(json_path, payload)
    _write_report(report_path, payload)
    return payload


def scan_html_source(
    html_source: str,
    *,
    required_corpus: str | None = None,
) -> dict[str, object]:
    required_source = (required_corpus or html_source).casefold()
    lowered_html = html_source.casefold()
    lowered_scan = _strip_allowed_boundary_phrases(lowered_html)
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
    wrapping_check = "overflow-wrap: anywhere" in lowered_html
    layout_notes = [
        "Source contains wrapping CSS for long ids." if wrapping_check else "Missing long-id wrapping CSS.",
        "First screen should show real transport, mocked HTTP transport, and no-network safety cards at 1280x720.",
        "Proposal and trace cards may continue below the fold; scrolling is acceptable.",
    ]
    return {
        "source_success": not missing_required
        and not forbidden_hits
        and not misleading_hits
        and wrapping_check,
        "required_text": list(REQUIRED_TEXT_CHECKS),
        "missing_required_text": missing_required,
        "forbidden_marker_hits": forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "wrapping_check": wrapping_check,
        "layout_notes": layout_notes,
    }


def _artifact_corpus(html_path: Path, html_source: str) -> str:
    texts = [html_source]
    for sibling in (
        "live-shadow-loop-read-model.json",
        "live-shadow-loop-preview.md",
        "live-shadow-loop-run-summary.md",
    ):
        path = html_path.parent / sibling
        if path.exists():
            try:
                texts.append(path.read_text(encoding="utf-8"))
            except OSError:
                continue
    return "\n".join(texts)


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
            "Real-transport mocked screenshot capture failed: "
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
    script_path = output_dir / "electron-real-transport-mocked-capture.cjs"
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
        "# Real-Transport Mocked Visual Smoke",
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
        "Recommendation: keep this real-transport-shaped mocked artifact smoke before any manual provider smoke.",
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
