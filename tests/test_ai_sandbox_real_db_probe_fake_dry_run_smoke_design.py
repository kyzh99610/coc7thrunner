from pathlib import Path


DOC_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "ai_sandbox_real_db_probe_fake_dry_run_smoke_design.md"
)


def test_real_db_probe_fake_dry_run_smoke_design_guard() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    required_phrases = [
        "AI Sandbox Real DB Probe + Fake Dry-Run Smoke Design",
        "real read-only DB probe",
        "fake dry-run",
        "tmp_path sqlite fixture",
        "Do not touch `data/coc_runner.db`",
        "DB pre/post mandatory",
        "db_mutation_detected",
        "max_rounds=1",
        "one Keeper + one Player",
        "artifact-only",
        "no real provider",
        "no process manager",
        "Phase 16M",
        "real DB probe + fake dry-run service wiring tests",
    ]

    missing = [phrase for phrase in required_phrases if phrase not in text]

    assert missing == []
