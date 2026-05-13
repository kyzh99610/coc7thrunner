from __future__ import annotations

from pathlib import Path


DOC_PATH = Path("docs/ai_sandbox_live_adapter_chain_readiness_checkpoint.md")


def test_live_adapter_chain_readiness_checkpoint_exists() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "AI Sandbox Live Adapter Chain Readiness Checkpoint" in text
    assert "read-only DB probe adapter" in text
    assert "visible summary export adapter" in text
    assert "localhost dry-run client adapter" in text
    assert "live collector adapter" in text
    assert "live artifact adapter" in text


def test_checkpoint_recommends_docs_only_one_round_wiring_design() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "one-round live shadow loop wiring design" in text
    assert "max_rounds=1" in text
    assert "one Keeper + one Player" in text
    assert "localhost base_url only" in text
    assert "DB pre/post mandatory" in text
    assert "no process manager" in text
    assert "artifact-only" in text
    assert "docs-only first" in text


def test_checkpoint_preserves_non_canonical_boundary() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")

    assert "no canonical progression" in text
    assert "never write canonical state" in text
    assert "never create DraftAction / ReviewedAction" in text
    assert "never enqueue / approve / table-loop" in text
