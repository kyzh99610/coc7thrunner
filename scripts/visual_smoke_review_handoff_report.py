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
    "AI Sandbox Review Handoff Preview": ("AI Sandbox Review Handoff Preview",),
    "review-ready artifact only": ("review-ready artifact only",),
    "requires human review": ("requires human review",),
    "not a DraftAction": ("not a DraftAction",),
    "not a ReviewedAction": ("not a ReviewedAction",),
    "not authoritative": ("not authoritative",),
    "creates_draft_action=false": ("creates_draft_action=false",),
    "creates_reviewed_action=false": ("creates_reviewed_action=false",),
    "creates_authoritative_action=false": ("creates_authoritative_action=false",),
    "review_enqueued=false": ("review_enqueued=false",),
    "canonical_state_mutated=false": ("canonical_state_mutated=false",),
    "db_written=false": ("db_written=false",),
    "auto_approved=false": ("auto_approved=false",),
    "table_loop_used=false": ("table_loop_used=false",),
    "behavior_memory_updated=false": ("behavior_memory_updated=false",),
    "candidate_count": ("candidate_count",),
    "handoff_fingerprint": ("handoff_fingerprint",),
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
    "created authoritative action",
    "review was enqueued",
    "canonical state updated",
    "behavior memory updated",
    "production review flow",
    "automatic handoff",
    "canonical update",
    "behavior memory update",
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only visual smoke for AI sandbox review handoff HTML reports. "
            "This reads local HTML only and never starts app backends, DB, model, "
            "shim, provider, API, review flow, or table automation."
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
    screenshot_path = output_dir / f"review-handoff-report-{width}x{height}.png"
    json_path = output_dir / f"review-handoff-report-{width}x{height}.json"
    report_path = output_dir / "review-handoff-report-visual-smoke.md"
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
    forbidden_hits = [
        marker for marker in FORBIDDEN_MARKERS if marker.casefold() in lowered_scan
    ]
    misleading_hits = [
        phrase for phrase in MISLEADING_PHRASES if phrase.casefold() in lowered_scan
    ]
    layout_notes = [
        "First screen should show review handoff title, review-ready artifact boundary, and no-action cards.",
        "Candidate count and handoff fingerprint should remain readable without external assets.",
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
            f"--user-data-dir={browser_profile}",
            f"--window-size={width},{height}",
            f"--screenshot={screenshot_path.resolve()}",
            html_path.resolve().as_uri(),
        ]
    start = time.perf_counter()
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Screenshot command failed ({completed.returncode}): "
            f"{completed.stderr.strip() or completed.stdout.strip()}"
        )
    if not screenshot_path.exists():
        raise RuntimeError("Screenshot command completed without creating a PNG.")
    png_width, png_height = _read_png_size(screenshot_path)
    return {
        "screenshot_captured": True,
        "screenshot_runtime": runtime,
        "screenshot_size_bytes": screenshot_path.stat().st_size,
        "width": png_width,
        "height": png_height,
        "screenshot_elapsed_seconds": round(time.perf_counter() - start, 3),
    }


def _strip_allowed_boundary_phrases(text: str) -> str:
    replacements = {
        "not a DraftAction": "negative draft action",
        "not a ReviewedAction": "negative reviewed action",
        "not authoritative": "negative authoritative",
        "no review enqueue": "negative review enqueue",
        "no table-loop": "negative table loop",
        "canonical_state_mutated=false": "canonical state not mutated",
        "creates_draft_action=false": "creates draft action false",
        "creates_reviewed_action=false": "creates reviewed action false",
        "creates_authoritative_action=false": "creates authoritative action false",
        "review_enqueued=false": "review enqueued false",
        "behavior_memory_updated=false": "behavior-memory-not-updated",
        "table_loop_used=false": "table loop used false",
    }
    normalized = text
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
    return normalized


def _local_electron_command() -> list[str] | None:
    if LOCAL_ELECTRON_BINARY.exists():
        return [str(LOCAL_ELECTRON_BINARY)]
    return None


def _installed_browser_command() -> list[str] | None:
    candidates = (
        "msedge",
        "microsoft-edge",
        "chrome",
        "google-chrome",
        "chromium",
    )
    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return [resolved]
    return None


def _write_electron_capture_script(output_dir: Path) -> Path:
    script_path = output_dir / "capture-review-handoff-report.js"
    script_path.write_text(
        """
const { app, BrowserWindow } = require('electron');
const [htmlPath, screenshotPath, widthValue, heightValue] = process.argv.slice(2);
app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: Number(widthValue),
    height: Number(heightValue),
    show: false,
    webPreferences: { offscreen: true, sandbox: true }
  });
  await win.loadURL(`file://${htmlPath.replace(/\\\\/g, '/')}`);
  await new Promise(resolve => setTimeout(resolve, 250));
  const image = await win.webContents.capturePage();
  require('fs').writeFileSync(screenshotPath, image.toPNG());
  app.quit();
});
""".strip(),
        encoding="utf-8",
    )
    return script_path


def _read_png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("Screenshot is not a valid PNG.")
    return struct.unpack(">II", header[16:24])


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def _write_report(path: Path, payload: dict[str, object]) -> None:
    path.write_text(
        "\n".join(
            (
                "# Review handoff visual smoke",
                "",
                f"- success: {payload.get('success')}",
                f"- source_success: {payload.get('source_success')}",
                f"- missing_required_text: {payload.get('missing_required_text')}",
                f"- forbidden_marker_hits: {payload.get('forbidden_marker_hits')}",
                f"- misleading_phrase_hits: {payload.get('misleading_phrase_hits')}",
                f"- screenshot_captured: {payload.get('screenshot_captured')}",
                f"- screenshot_size_bytes: {payload.get('screenshot_size_bytes')}",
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
    json.dump(payload, sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if payload.get("success") else 2


if __name__ == "__main__":
    raise SystemExit(main())
