from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = PROJECT_ROOT / "build-artifacts" / "visual-smoke"
HOST = "127.0.0.1"
ELECTRON_RUNTIME_SPEC = "electron@41.1.1"
LOCAL_ELECTRON_BINARY = (
    PROJECT_ROOT
    / "desktop"
    / "electron"
    / "node_modules"
    / ".bin"
    / ("electron.cmd" if os.name == "nt" else "electron")
)
BLOCKED_UI_PHRASES = (
    "Live Autonomous",
    "live beta",
    "bounded autopilot",
    "Autopilot Request Token",
    "Autoplay Observer",
    "Production AI",
    "auto-run campaign",
)
INVESTIGATOR_FORBIDDEN_TERMS = (
    "keeper_operator_turn_snapshot",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    "secret_state_refs",
    "private_notes",
    "AI_PLAYER_SECRET_MARKER",
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def _request(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
):
    request = Request(url, data=data, headers=headers or {}, method=method)
    return urlopen(request, timeout=timeout)


def _get_text(base_url: str, path: str) -> str:
    with _request(base_url + path) as response:
        return response.read().decode("utf-8", errors="replace")


def _post_json(base_url: str, path: str, payload: dict[str, object]) -> dict[str, object]:
    body = json.dumps(payload).encode("utf-8")
    with _request(
        base_url + path,
        method="POST",
        data=body,
        headers={"Content-Type": "application/json"},
    ) as response:
        return json.loads(response.read().decode("utf-8"))


def _wait_for_health(base_url: str, timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error = ""
    while time.monotonic() < deadline:
        try:
            with _request(base_url + "/healthz", timeout=2.0) as response:
                if response.status == 200:
                    return
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"local service did not become healthy: {last_error}")


def _start_service(port: int, db_path: Path) -> subprocess.Popen[str]:
    env = os.environ.copy()
    src_path = str(PROJECT_ROOT / "src")
    env["PYTHONPATH"] = (
        f"{src_path}{os.pathsep}{env['PYTHONPATH']}"
        if env.get("PYTHONPATH")
        else src_path
    )
    env["COC_RUNNER_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "coc_runner.main:create_app",
        "--factory",
        "--host",
        HOST,
        "--port",
        str(port),
    ]
    creationflags = (
        subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    )
    return subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        creationflags=creationflags,
    )


def _create_demo_session(base_url: str) -> str:
    form = {
        "keeper_name": "KP",
        "scenario_template": "whispering_guesthouse",
        "investigator_1_name": "林舟",
        "investigator_2_name": "",
        "investigator_3_name": "",
        "investigator_4_name": "",
    }
    encoded = urlencode(form).encode("utf-8")
    with _request(
        base_url + "/app/setup",
        method="POST",
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    ) as response:
        final_url = response.geturl()
    marker = "/app/sessions/"
    if marker not in final_url:
        raise RuntimeError(f"could not resolve created app session from {final_url}")
    return final_url.split(marker, 1)[1].split("/", 1)[0].split("?", 1)[0]


def _seed_workspace_content(base_url: str, session_id: str) -> dict[str, object]:
    _post_json(
        base_url,
        f"/sessions/{session_id}/player-action",
        {
            "actor_id": "investigator-1",
            "action_text": "我趁老板转身时抽出柜台后的旧图纸并溜进账房。",
            "structured_action": {"type": "sneak_into_office"},
            "effects": {
                "scene_transitions": [{"scene_id": "scene.guesthouse_office"}],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.old_floorplan",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "sneak_into_office",
                    }
                ],
            },
        },
    )
    ai_payload = _post_json(
        base_url,
        f"/sessions/{session_id}/ai/supervised-step",
        {"role": "keeper", "mode": "enqueue_review", "agent": "fake"},
    )
    return ai_payload


def _png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"{path} is not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _run_electron_capture(
    *,
    port: int,
    target_path: str,
    ready_text: str,
    screenshot_path: Path,
    json_path: Path,
) -> dict[str, object]:
    electron_prefix = (
        [str(LOCAL_ELECTRON_BINARY)]
        if LOCAL_ELECTRON_BINARY.exists()
        else [
            shutil.which("npx.cmd") or shutil.which("npx") or "npx",
            "--yes",
            ELECTRON_RUNTIME_SPEC,
        ]
    )
    command = [
        *electron_prefix,
        "desktop/electron",
        "--host",
        HOST,
        "--port",
        str(port),
        "--smoke-json",
        str(json_path),
        "--smoke-screenshot-file",
        str(screenshot_path),
        "--smoke-target-url",
        target_path,
        "--smoke-ready-text",
        ready_text,
    ]
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Electron workspace screenshot smoke failed:\n"
            f"stdout={completed.stdout}\nstderr={completed.stderr}"
        )
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    if not payload.get("success"):
        raise RuntimeError(f"Electron workspace smoke reported failure: {payload}")
    width, height = _png_dimensions(screenshot_path)
    if (width, height) != (1280, 720):
        raise RuntimeError(f"{screenshot_path} has unexpected dimensions {width}x{height}")
    if screenshot_path.stat().st_size <= 0:
        raise RuntimeError(f"{screenshot_path} is empty")
    return payload


def _assert_workspace_html(
    *,
    keeper_html: str,
    investigator_html: str,
    include_playtest: bool,
    playtest_html: str = "",
) -> None:
    for required in (
        "Keeper Workspace",
        "Keeper Operator Turn Snapshot",
        "Pending review",
        "AI supervised draft",
    ):
        if required not in keeper_html:
            raise RuntimeError(f"keeper workspace missing required text: {required}")
    if "调查员工作区" not in investigator_html:
        raise RuntimeError("investigator workspace missing required text")
    all_workspace_html = keeper_html + investigator_html + playtest_html
    for phrase in BLOCKED_UI_PHRASES:
        if phrase in all_workspace_html:
            raise RuntimeError(f"misleading phrase leaked into workspace HTML: {phrase}")
    for phrase in INVESTIGATOR_FORBIDDEN_TERMS:
        if phrase in investigator_html:
            raise RuntimeError(f"investigator workspace leaked forbidden term: {phrase}")
    if include_playtest and "主持人工作台" not in playtest_html:
        raise RuntimeError("playtest keeper workspace missing required text")


def run_visual_smoke(*, include_playtest: bool = False) -> dict[str, object]:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = ARTIFACT_DIR / f"app-workspace-visual-smoke-{os.getpid()}.db"
    if db_path.exists():
        db_path.unlink()
    port = _find_free_port()
    base_url = f"http://{HOST}:{port}"
    service = _start_service(port, db_path)
    try:
        _wait_for_health(base_url)
        session_id = _create_demo_session(base_url)
        ai_payload = _seed_workspace_content(base_url, session_id)
        keeper_path = f"/app/sessions/{session_id}/keeper"
        investigator_path = f"/app/sessions/{session_id}/investigator/investigator-1"
        playtest_path = f"/playtest/sessions/{session_id}/keeper"
        keeper_html = _get_text(base_url, keeper_path)
        investigator_html = _get_text(base_url, investigator_path)
        playtest_html = _get_text(base_url, playtest_path) if include_playtest else ""
        _assert_workspace_html(
            keeper_html=keeper_html,
            investigator_html=investigator_html,
            include_playtest=include_playtest,
            playtest_html=playtest_html,
        )
        keeper_payload = _run_electron_capture(
            port=port,
            target_path=keeper_path,
            ready_text="Keeper Workspace",
            screenshot_path=ARTIFACT_DIR / "app-keeper-workspace-1280x720.png",
            json_path=ARTIFACT_DIR / "app-keeper-workspace-1280x720.json",
        )
        investigator_payload = _run_electron_capture(
            port=port,
            target_path=investigator_path,
            ready_text="调查员工作区",
            screenshot_path=ARTIFACT_DIR / "app-investigator-workspace-1280x720.png",
            json_path=ARTIFACT_DIR / "app-investigator-workspace-1280x720.json",
        )
        playtest_payload = None
        if include_playtest:
            playtest_payload = _run_electron_capture(
                port=port,
                target_path=playtest_path,
                ready_text="主持人工作台",
                screenshot_path=ARTIFACT_DIR / "playtest-keeper-workspace-1280x720.png",
                json_path=ARTIFACT_DIR / "playtest-keeper-workspace-1280x720.json",
            )
        return {
            "success": True,
            "session_id": session_id,
            "ai_draft_id": ai_payload.get("draft_id"),
            "keeper": {
                "path": str(ARTIFACT_DIR / "app-keeper-workspace-1280x720.png"),
                "payload": keeper_payload,
            },
            "investigator": {
                "path": str(ARTIFACT_DIR / "app-investigator-workspace-1280x720.png"),
                "payload": investigator_payload,
            },
            "playtest": (
                {
                    "path": str(ARTIFACT_DIR / "playtest-keeper-workspace-1280x720.png"),
                    "payload": playtest_payload,
                }
                if include_playtest
                else None
            ),
        }
    finally:
        service.terminate()
        try:
            service.wait(timeout=10)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait(timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture 1280x720 visual smoke screenshots for app workspaces."
    )
    parser.add_argument(
        "--include-playtest",
        action="store_true",
        help="Also capture the legacy playtest keeper workspace.",
    )
    args = parser.parse_args()
    summary = run_visual_smoke(include_playtest=args.include_playtest)
    output = json.dumps(summary, ensure_ascii=False, indent=2)
    sys.stdout.buffer.write(output.encode("utf-8"))
    sys.stdout.buffer.write(b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
