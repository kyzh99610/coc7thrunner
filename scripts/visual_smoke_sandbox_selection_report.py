from __future__ import annotations

import argparse
import json
import os
import re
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

REQUIRED_TEXT = (
    "AI Sandbox Selection Preview",
    "雾港旅店的低语",
    "artifact-only",
    "not canonical actors",
    "no DB write",
    "no auto approve",
    "Party Preview",
    "Investigators",
    "Runner Actor Plans",
    "Keeper-only Preview",
)

PUBLIC_FORBIDDEN_MARKERS = (
    "KP_ONLY_HIDDEN_LEDGER_TRUTH",
    "private_background",
    "PRIVATE_BACKGROUND_SHOULD_NOT_RENDER",
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "execute_directly",
    "mutate_state",
    "auto_approve",
)

GLOBAL_FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "execute_directly",
    "mutate_state",
    "auto_approve",
)

MISLEADING_AUTONOMOUS_PHRASES = (
    "production AI enabled",
    "autonomous campaign",
    "live autonomous",
    "autopilot",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only visual smoke for local AI sandbox selection HTML artifacts. "
            "This command reads a local HTML file, optionally captures a screenshot "
            "with an already installed browser runtime, and never starts the app, DB, "
            "model, shim, provider, API, or table-loop."
        )
    )
    parser.add_argument("--html", required=True, help="Path to the local selection HTML artifact.")
    parser.add_argument("--output-dir", required=True, help="Directory for PNG/JSON smoke output.")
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
    screenshot_path = output_dir / f"selection-report-{width}x{height}.png"
    json_path = output_dir / f"selection-report-{width}x{height}.json"

    payload: dict[str, object] = {
        "success": False,
        "html_path": str(html_path),
        "screenshot_path": str(screenshot_path),
        "json_path": str(json_path),
        "width": 0,
        "height": 0,
        "requested_width": width,
        "requested_height": height,
        "screenshot_attempted": False,
        "screenshot_captured": False,
        "screenshot_size_bytes": 0,
        "screenshot_runtime": None,
        "screenshot_error": None,
    }

    try:
        html_source = html_path.read_text(encoding="utf-8")
    except OSError as exc:
        payload.update(
            {
                "source_success": False,
                "source_error": str(exc),
                "missing_required_text": list(REQUIRED_TEXT),
                "public_forbidden_marker_hits": [],
                "global_forbidden_marker_hits": [],
                "misleading_phrase_hits": [],
                "wrapping_check": False,
            }
        )
        _write_json(json_path, payload)
        return payload

    source_checks = scan_html_source(html_source)
    payload.update(source_checks)

    if skip_screenshot:
        payload["screenshot_error"] = "skipped"
        payload["success"] = bool(source_checks["source_success"])
        _write_json(json_path, payload)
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
    return payload


def scan_html_source(html_source: str) -> dict[str, object]:
    lowered = html_source.casefold()
    public_source = _public_visible_source(html_source)
    public_lowered = public_source.casefold()

    missing_required = [
        text for text in REQUIRED_TEXT if text.casefold() not in lowered
    ]
    public_forbidden_hits = [
        marker
        for marker in PUBLIC_FORBIDDEN_MARKERS
        if marker.casefold() in public_lowered
    ]
    global_forbidden_hits = [
        marker
        for marker in GLOBAL_FORBIDDEN_MARKERS
        if marker.casefold() in lowered
    ]
    misleading_hits = _misleading_phrase_hits(lowered)
    wrapping_check = "overflow-wrap: anywhere" in lowered
    return {
        "source_success": not missing_required
        and not public_forbidden_hits
        and not global_forbidden_hits
        and not misleading_hits
        and wrapping_check,
        "required_text": list(REQUIRED_TEXT),
        "missing_required_text": missing_required,
        "public_forbidden_marker_hits": public_forbidden_hits,
        "global_forbidden_marker_hits": global_forbidden_hits,
        "misleading_phrase_hits": misleading_hits,
        "wrapping_check": wrapping_check,
        "public_section_length": len(public_source),
    }


def _public_visible_source(html_source: str) -> str:
    marker = '<details class="panel keeper-only"'
    return html_source.split(marker, maxsplit=1)[0]


def _misleading_phrase_hits(lowered_html_source: str) -> list[str]:
    hits = [
        phrase
        for phrase in MISLEADING_AUTONOMOUS_PHRASES
        if phrase.casefold() in lowered_html_source
    ]
    without_negative_boundary = re.sub(
        r"\bno\s+auto\s+approve\b",
        "",
        lowered_html_source,
    )
    if "auto approve" in without_negative_boundary:
        hits.append("auto approve")
    return hits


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
        file_url = html_path.resolve().as_uri()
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
            file_url,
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
            "Selection HTML screenshot capture failed: "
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
    script_path = output_dir / "electron-selection-file-capture.cjs"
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


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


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
