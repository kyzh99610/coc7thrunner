from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Literal


def ensure_runtime_output_streams() -> None:
    # PyInstaller's windowed process has no console streams for Uvicorn's formatter.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def run_packaged_runtime(
    *,
    host: str,
    port: int,
    probe: Literal["python", "app"] | None = None,
    output_path: Path | None = None,
) -> int:
    """Run one embedded service or a bounded probe, never another launcher UI."""
    ensure_runtime_output_streams()
    if probe == "python":
        payload = {
            "python_version": sys.version.split()[0],
            "python_executable": sys.executable,
        }
    else:
        import uvicorn

        from coc_runner.config import get_settings
        from coc_runner.main import create_app

        settings = get_settings()
        if probe == "app":
            payload = {
                "app_entry": "coc_runner.main:create_app",
                "app_importable": True,
                "uvicorn_available": True,
                "local_llm_enabled": settings.local_llm_enabled,
                "local_llm_base_url": settings.local_llm_base_url,
                "local_llm_model": settings.local_llm_runtime_model,
                "dice_backend_mode": settings.dice_backend_mode,
            }
        else:
            uvicorn.run(
                create_app(settings), host=host, port=port,
                loop="asyncio", http="h11", ws="none",
                access_log=False, log_level="warning",
            )
            return 0
    if output_path is None:
        raise ValueError("Runtime probe requires an output file.")
    output_path.write_text(json.dumps(payload, ensure_ascii=True), encoding="utf-8")
    return 0
