from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_full_auto_cyber_cricket_design.md"
)


def test_full_auto_cyber_cricket_design_documents_sandbox_boundary() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Full-Auto Cyber-Cricket Design",
        "AI KP",
        "2–4 AI PL",
        "自动剧本生成",
        "sandbox only",
        "non-authoritative",
        "no autonomous authoritative mutation",
        "scenario generation",
        "investigator generation",
        "synthetic sandbox state",
        "repeated_action_loop",
        "combat_or_san_required",
        "review-gated handoff",
        "Phase 18B",
        "full-auto sandbox run contract",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
