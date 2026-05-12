from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_landing_readiness_checkpoint.md")


def test_ai_sandbox_landing_readiness_checkpoint_covers_required_boundaries() -> None:
    content = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Landing Readiness Checkpoint",
        "local artifact",
        "not production UI",
        "no Electron route",
        "no DB write",
        "no auto approve",
        "Landing Visual Smoke Evidence",
        "1280x720",
        "selection visual smoke",
        "battle report visual smoke",
        "no raw/secret/provider markers",
        "Multi-round shadow preview contract",
        "Phase 15G",
        "no model call",
        "no DB write",
    ]

    for phrase in required_phrases:
        assert phrase in content
