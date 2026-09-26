from __future__ import annotations

import importlib.util
import inspect
import io
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

import coc_runner.cli.local_visible_summary_export as local_visible_summary_export
from coc_runner.cli.local_visible_summary_export import run_local_visible_summary_export
from coc_runner.config import DEFAULT_LOCAL_DB_URL
from tests.test_ai_turn_loop import _keeper_state
from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session


ROOT = Path(__file__).resolve().parents[1]
SHIM_SCRIPT = ROOT / "scripts" / "local_provider_generate_shim.py"


def _load_shim_module():
    spec = importlib.util.spec_from_file_location("local_provider_generate_shim", SHIM_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_export(
    argv: list[str],
    *,
    client: TestClient | None = None,
):
    stream = io.StringIO()
    service_calls: list[str] = []

    def service_factory(db_url: str):
        service_calls.append(db_url)
        if client is None:
            raise AssertionError("service should not be built for invalid export request")
        return client.app.state.session_service

    exit_code = run_local_visible_summary_export(
        argv,
        session_service_factory=service_factory,
        stdout=stream,
    )
    return exit_code, json.loads(stream.getvalue()), service_calls


def test_keeper_export_writes_visible_summary_json_from_session_context(
    client: TestClient,
    tmp_path: Path,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    output_path = tmp_path / "keeper-visible-summary.json"

    exit_code, payload, service_calls = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
            "--print-metadata",
        ],
        client=client,
    )

    exported = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert payload["ok"] is True
    assert service_calls == [DEFAULT_LOCAL_DB_URL]
    assert exported["role"] == "keeper"
    assert exported["actor_id"] is None
    assert exported["state_version"] == before_state["state_version"]
    assert exported["context_fingerprint"]
    assert exported["summary_fingerprint"]
    assert exported["review_focus"]
    assert exported["visible_risks"]
    assert exported["pending_decisions"]
    assert exported["suggested_checks"]
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]
    assert _keeper_state(client, session_id)["visible_draft_actions"] == before_state[
        "visible_draft_actions"
    ]


def test_player_export_writes_visible_summary_json_with_actor_id(
    client: TestClient,
    tmp_path: Path,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "player-visible-summary.json"

    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "player",
            "--actor-id",
            "investigator-1",
            "--output",
            str(output_path),
        ],
        client=client,
    )

    exported = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert exported["role"] == "player"
    assert exported["actor_id"] == "investigator-1"
    assert exported["available_safe_intents"] == ["observe", "ask", "inspect", "move"]
    assert "own_status" in exported
    assert "keeper_operator_turn_snapshot" not in json.dumps(exported, ensure_ascii=False)


def test_export_metadata_output_excludes_raw_summary_text(
    client: TestClient,
    tmp_path: Path,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "keeper-visible-summary.json"

    exit_code, payload, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
            "--print-metadata",
        ],
        client=client,
    )
    exported = json.loads(output_path.read_text(encoding="utf-8"))
    serialized_metadata = json.dumps(payload, ensure_ascii=False)

    assert exit_code == 0
    assert "summary_text" not in serialized_metadata
    assert exported["summary_text"] not in serialized_metadata
    assert "summary_fingerprint" in serialized_metadata
    assert "summary_length" in serialized_metadata


def test_export_refuses_to_overwrite_existing_output_without_flag(tmp_path: Path) -> None:
    output_path = tmp_path / "existing.json"
    output_path.write_text("{}", encoding="utf-8")

    exit_code, payload, service_calls = _run_export(
        [
            "--session-id",
            "session-1",
            "--role",
            "keeper",
            "--output",
            str(output_path),
        ]
    )

    assert exit_code == 2
    assert payload["code"] == "visible_summary_output_exists"
    assert service_calls == []


def test_player_export_requires_actor_or_investigator_id(tmp_path: Path) -> None:
    exit_code, payload, service_calls = _run_export(
        [
            "--session-id",
            "session-1",
            "--role",
            "player",
            "--output",
            str(tmp_path / "player.json"),
        ]
    )

    assert exit_code == 2
    assert payload["code"] == "visible_summary_actor_required"
    assert service_calls == []


def test_expected_state_version_mismatch_rejects(
    client: TestClient,
    tmp_path: Path,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)
    output_path = tmp_path / "keeper-visible-summary.json"

    exit_code, payload, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
            "--expected-state-version",
            str(before_state["state_version"] + 1),
        ],
        client=client,
    )

    assert exit_code == 1
    assert payload["code"] == "visible_summary_expected_state_version_mismatch"
    assert not output_path.exists()
    assert _keeper_state(client, session_id)["state_version"] == before_state["state_version"]


def test_generated_keeper_summary_file_is_accepted_by_shim_loader(
    client: TestClient,
    tmp_path: Path,
) -> None:
    shim = _load_shim_module()
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "keeper-visible-summary.json"
    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
        ],
        client=client,
    )
    assert exit_code == 0
    exported = json.loads(output_path.read_text(encoding="utf-8"))

    visible_summary = shim.load_visible_summary_for_request(
        {
            "role": "keeper",
            "actor_id": None,
            "state_version": exported["state_version"],
            "context_fingerprint": exported["context_fingerprint"],
        },
        _shim_config(shim, output_path),
    )

    assert visible_summary["summary_fingerprint"] == exported["summary_fingerprint"]
    assert visible_summary["context_fingerprint"] == exported["context_fingerprint"]
    assert "keeper_structured_summary" in visible_summary


def test_generated_player_summary_file_is_accepted_by_shim_loader(
    client: TestClient,
    tmp_path: Path,
) -> None:
    shim = _load_shim_module()
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "player-visible-summary.json"
    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "player",
            "--actor-id",
            "investigator-1",
            "--output",
            str(output_path),
        ],
        client=client,
    )
    assert exit_code == 0
    exported = json.loads(output_path.read_text(encoding="utf-8"))

    visible_summary = shim.load_visible_summary_for_request(
        {
            "role": "player",
            "actor_id": "investigator-1",
            "state_version": exported["state_version"],
            "context_fingerprint": exported["context_fingerprint"],
        },
        _shim_config(shim, output_path),
    )

    assert visible_summary["summary_fingerprint"] == exported["summary_fingerprint"]
    assert visible_summary["context_fingerprint"] == exported["context_fingerprint"]
    assert "keeper_structured_summary" not in visible_summary


def test_shim_rejects_generated_visible_summary_context_fingerprint_mismatch(
    client: TestClient,
    tmp_path: Path,
) -> None:
    shim = _load_shim_module()
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "keeper-visible-summary.json"
    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
        ],
        client=client,
    )
    assert exit_code == 0
    exported = json.loads(output_path.read_text(encoding="utf-8"))

    try:
        shim.load_visible_summary_for_request(
            {
                "role": "keeper",
                "actor_id": None,
                "state_version": exported["state_version"],
                "context_fingerprint": "different-context",
            },
            _shim_config(shim, output_path),
        )
    except shim.ShimError as exc:
        assert exc.code == "visible_summary_context_fingerprint_mismatch"
    else:
        raise AssertionError("expected context fingerprint mismatch")


def test_shim_rejects_generated_visible_summary_role_mismatch(
    client: TestClient,
    tmp_path: Path,
) -> None:
    shim = _load_shim_module()
    session_id = _start_keeper_dashboard_session(client)
    output_path = tmp_path / "keeper-visible-summary.json"
    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "keeper",
            "--output",
            str(output_path),
        ],
        client=client,
    )
    assert exit_code == 0
    exported = json.loads(output_path.read_text(encoding="utf-8"))

    try:
        shim.load_visible_summary_for_request(
            {
                "role": "player",
                "actor_id": "investigator-1",
                "state_version": exported["state_version"],
                "context_fingerprint": exported["context_fingerprint"],
            },
            _shim_config(shim, output_path),
        )
    except shim.ShimError as exc:
        assert exc.code == "visible_summary_role_mismatch"
    else:
        raise AssertionError("expected role mismatch")


def test_shim_rejects_player_file_containing_keeper_structured_fields(
    tmp_path: Path,
) -> None:
    shim = _load_shim_module()
    path = tmp_path / "player-with-keeper-fields.json"
    path.write_text(
        json.dumps(
            {
                "visible_summary_version": "v0",
                "role": "player",
                "actor_id": "investigator-1",
                "state_version": 1,
                "context_fingerprint": "ctx",
                "summary_text": "玩家可见摘要。",
                "summary_fingerprint": shim.visible_summary_fingerprint("玩家可见摘要。"),
                "source_scope": ["player_visible_context"],
                "redaction_policy": "investigator_visible_context_only",
                "review_focus": ["Keeper-only"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        shim.load_visible_summary_for_request(
            {
                "role": "player",
                "actor_id": "investigator-1",
                "state_version": 1,
                "context_fingerprint": "ctx",
            },
            _shim_config(shim, path),
        )
    except shim.ShimError as exc:
        assert exc.code == "visible_summary_player_keeper_structured_field"
    else:
        raise AssertionError("expected Keeper structured field rejection")


def test_export_does_not_create_drafts_or_mutate_state(
    client: TestClient,
    tmp_path: Path,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    before_state = _keeper_state(client, session_id)

    exit_code, _, _ = _run_export(
        [
            "--session-id",
            session_id,
            "--role",
            "player",
            "--actor-id",
            "investigator-1",
            "--output",
            str(tmp_path / "player.json"),
        ],
        client=client,
    )

    after_state = _keeper_state(client, session_id)
    assert exit_code == 0
    assert after_state["state_version"] == before_state["state_version"]
    assert after_state["visible_draft_actions"] == before_state["visible_draft_actions"]


def test_export_cli_has_no_provider_model_call_dependency() -> None:
    source = inspect.getsource(local_visible_summary_export)

    for forbidden in (
        "LocalhostHttpClient",
        "LocalAiProviderSettings",
        "create_manual_local_provider_agent",
        "ProviderModelAgent",
        "AiModelOutputAdapter",
        "urlopen",
        "llama",
        "ollama",
    ):
        assert forbidden not in source


def test_export_cli_does_not_import_production_routes() -> None:
    source = inspect.getsource(local_visible_summary_export)

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()


def _shim_config(shim, path: Path):
    return shim.ShimConfig(
        host="127.0.0.1",
        port=11500,
        mode="upstream",
        upstream_url="http://127.0.0.1:8080/v1/chat/completions",
        upstream_format="openai-chat",
        model="local-test-model",
        allow_upstream_network=True,
        upstream_timeout_seconds=10.0,
        visible_summary_file=str(path),
    )
