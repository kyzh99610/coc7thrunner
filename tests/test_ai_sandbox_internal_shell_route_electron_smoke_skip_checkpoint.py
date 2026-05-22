from pathlib import Path


def test_internal_shell_route_electron_smoke_skip_checkpoint_records_boundary() -> None:
    doc = Path(
        "docs/ai_sandbox_internal_shell_route_electron_smoke_skip_checkpoint.md"
    ).read_text(encoding="utf-8")

    required_phrases = (
        "AI Sandbox Internal Shell Route Electron Smoke Skip Checkpoint",
        "fail-closed skip",
        "--smoke-target-url",
        "smoke sqlite DB",
        "no DB write",
        "Electron default route changed: no",
        "skip is evidence of boundary enforcement",
        "/app/internal/ai-sandbox",
        "GET-only",
        "no POST",
        "Phase 21O",
        "no-DB Electron smoke harness design",
    )

    for phrase in required_phrases:
        assert phrase in doc
