from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import quote


JsonObject = dict[str, Any]

SESSION_TABLE = "sessions"
SESSION_ID_COLUMN = "session_id"
CURRENT_VERSION_COLUMN = "current_version"
SESSION_JSON_COLUMN = "session_json"

_DB_MUTATION_STOP_REASON = "db_mutation_detected"
_STATE_VERSION_STOP_REASON = "state_version_mismatch"
_SESSION_MISSING_STOP_REASON = "session_missing"
_VALID_SQLITE_PREFIX = "sqlite:///"
_READONLY_SQLITE_SCHEME = "file:"
_JSON_INVALID_ERROR_CODE = "db_probe_json_invalid"
_FORBIDDEN_SQL = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "ALTER",
    "DROP",
    "CREATE",
    "REPLACE",
    "PRAGMA",
)


class AiSandboxLiveDbProbeDataError(ValueError):
    def __init__(self, *, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class AiSandboxLiveDbProbeViolationSeverity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class AiSandboxLiveDbProbeViolation:
    code: str
    message: str
    field: str | None = None
    severity: AiSandboxLiveDbProbeViolationSeverity = AiSandboxLiveDbProbeViolationSeverity.ERROR

    def to_payload(self) -> JsonObject:
        return {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "severity": self.severity.value,
        }


@dataclass(frozen=True)
class AiSandboxLiveDbProbeValidationResult:
    is_valid: bool
    errors: tuple[AiSandboxLiveDbProbeViolation, ...]
    warnings: tuple[AiSandboxLiveDbProbeViolation, ...] = ()
    policy_decision: str = "reject"

    def to_payload(self) -> JsonObject:
        return {
            "is_valid": self.is_valid,
            "errors": [error.to_payload() for error in self.errors],
            "warnings": [warning.to_payload() for warning in self.warnings],
            "policy_decision": self.policy_decision,
        }


@dataclass(frozen=True)
class AiSandboxLiveDbProbeTarget:
    db_url: str
    session_id: str
    expected_state_version: int | None = None

    @classmethod
    def build(
        cls,
        *,
        db_url: str,
        session_id: str,
        expected_state_version: int | None = None,
    ) -> "AiSandboxLiveDbProbeTarget":
        return cls(
            db_url=_normalize_text(db_url),
            session_id=_normalize_text(session_id),
            expected_state_version=expected_state_version,
        )


@dataclass(frozen=True)
class AiSandboxLiveDbProbeSnapshot:
    session_id: str
    state_version: int
    draft_count: int
    reviewed_count: int
    authoritative_count: int
    fingerprint: str
    metadata: Mapping[str, str] | None = None
    session_exists: bool = True

    @classmethod
    def missing(cls, session_id: str) -> "AiSandboxLiveDbProbeSnapshot":
        return cls(
            session_id=session_id,
            state_version=-1,
            draft_count=0,
            reviewed_count=0,
            authoritative_count=0,
            fingerprint="missing-session",
            metadata={"status": "session_missing"},
            session_exists=False,
        )

    def to_log_metadata(self) -> JsonObject:
        return {
            "session_id": self.session_id,
            "state_version": self.state_version,
            "draft_count": self.draft_count,
            "reviewed_count": self.reviewed_count,
            "authoritative_count": self.authoritative_count,
            "fingerprint": self.fingerprint,
            "session_exists": self.session_exists,
            "metadata": dict(self.metadata or {}),
        }


@dataclass(frozen=True)
class AiSandboxLiveDbProbeCompareResult:
    unchanged: bool
    changed_fields: tuple[str, ...]
    violation_codes: tuple[str, ...]
    stop_reason: str | None

    def to_payload(self) -> JsonObject:
        return {
            "unchanged": self.unchanged,
            "changed_fields": list(self.changed_fields),
            "violation_codes": list(self.violation_codes),
            "stop_reason": self.stop_reason,
        }


@dataclass(frozen=True)
class AiSandboxLiveDbProbeQueryPlan:
    session_table: str = SESSION_TABLE
    session_id_column: str = SESSION_ID_COLUMN
    current_version_column: str = CURRENT_VERSION_COLUMN
    session_json_column: str = SESSION_JSON_COLUMN
    statements: tuple[str, ...] = (
        "SELECT current_version, session_json FROM sessions WHERE session_id = ?",
    )
    derived_counts: tuple[str, ...] = (
        "draft_actions",
        "reviewed_actions",
        "authoritative_actions",
    )

    def assert_select_only(self) -> None:
        for statement in self.statements:
            upper = statement.upper()
            if not upper.lstrip().startswith("SELECT"):
                raise ValueError("DB probe query plan must contain SELECT statements only.")
            if any(token in upper for token in _FORBIDDEN_SQL):
                raise ValueError("DB probe query plan contains a forbidden SQL token.")

    def to_payload(self) -> JsonObject:
        return {
            "session_table": self.session_table,
            "session_id_column": self.session_id_column,
            "current_version_column": self.current_version_column,
            "session_json_column": self.session_json_column,
            "statements": list(self.statements),
            "derived_counts": list(self.derived_counts),
        }


@dataclass(frozen=True)
class AiSandboxLiveDbProbeResult:
    ok: bool
    snapshot: AiSandboxLiveDbProbeSnapshot | None
    validation: AiSandboxLiveDbProbeValidationResult
    error_code: str | None = None
    message: str | None = None

    def to_payload(self) -> JsonObject:
        return {
            "ok": self.ok,
            "snapshot": self.snapshot.to_log_metadata() if self.snapshot else None,
            "validation": self.validation.to_payload(),
            "error_code": self.error_code,
            "message": self.message,
        }


class AiSandboxLiveDbProbePolicy:
    def validate_target(
        self,
        target: AiSandboxLiveDbProbeTarget,
    ) -> AiSandboxLiveDbProbeValidationResult:
        errors: list[AiSandboxLiveDbProbeViolation] = []
        if not target.db_url:
            errors.append(_error("missing_db_url", "db_url is required.", "db_url"))
        elif not is_supported_sqlite_db_url(target.db_url):
            errors.append(
                _error(
                    "unsupported_db_url",
                    "Only local sqlite db_url values are supported for the live DB probe scaffold.",
                    "db_url",
                )
            )
        elif _has_path_traversal(target.db_url):
            errors.append(
                _error(
                    "unsafe_db_path",
                    "sqlite db_url must not contain path traversal.",
                    "db_url",
                )
            )

        if not target.session_id:
            errors.append(_error("missing_session_id", "session_id is required.", "session_id"))

        if target.expected_state_version is not None and target.expected_state_version < 0:
            errors.append(
                _error(
                    "invalid_expected_state_version",
                    "expected_state_version must be non-negative when provided.",
                    "expected_state_version",
                )
            )

        if errors:
            return AiSandboxLiveDbProbeValidationResult(
                is_valid=False,
                errors=tuple(errors),
                policy_decision="reject",
            )
        return AiSandboxLiveDbProbeValidationResult(
            is_valid=True,
            errors=(),
            warnings=(
                AiSandboxLiveDbProbeViolation(
                    code="read_only_probe_required",
                    message="DB probe must remain read-only and SELECT-only.",
                    severity=AiSandboxLiveDbProbeViolationSeverity.WARNING,
                ),
            ),
            policy_decision="allow_read_only_sqlite_probe",
        )


class AiSandboxLiveDbProbeAdapter:
    def __init__(
        self,
        *,
        policy: AiSandboxLiveDbProbePolicy | None = None,
        query_plan: AiSandboxLiveDbProbeQueryPlan | None = None,
    ) -> None:
        self._policy = policy or AiSandboxLiveDbProbePolicy()
        self._query_plan = query_plan or AiSandboxLiveDbProbeQueryPlan()
        self._query_plan.assert_select_only()

    @property
    def query_plan(self) -> AiSandboxLiveDbProbeQueryPlan:
        return self._query_plan

    def try_snapshot(self, target: AiSandboxLiveDbProbeTarget) -> AiSandboxLiveDbProbeResult:
        validation = self._policy.validate_target(target)
        if not validation.is_valid:
            return AiSandboxLiveDbProbeResult(
                ok=False,
                snapshot=None,
                validation=validation,
                error_code=validation.errors[0].code if validation.errors else "validation_failed",
                message=validation.errors[0].message if validation.errors else "validation failed",
            )

        try:
            snapshot = self.snapshot(target)
        except AiSandboxLiveDbProbeDataError as exc:
            return AiSandboxLiveDbProbeResult(
                ok=False,
                snapshot=None,
                validation=validation,
                error_code=exc.code,
                message=exc.message,
            )
        except sqlite3.Error as exc:
            return AiSandboxLiveDbProbeResult(
                ok=False,
                snapshot=None,
                validation=validation,
                error_code="db_probe_query_failed",
                message=str(exc),
            )
        return AiSandboxLiveDbProbeResult(
            ok=True,
            snapshot=snapshot,
            validation=validation,
        )

    def snapshot(self, target: AiSandboxLiveDbProbeTarget) -> AiSandboxLiveDbProbeSnapshot:
        validation = self._policy.validate_target(target)
        if not validation.is_valid:
            first = validation.errors[0]
            raise ValueError(first.message)

        uri = build_read_only_sqlite_uri(target.db_url)
        with sqlite3.connect(uri, uri=True) as connection:
            cursor = connection.execute(
                self._query_plan.statements[0],
                (target.session_id,),
            )
            row = cursor.fetchone()
        if row is None:
            return AiSandboxLiveDbProbeSnapshot.missing(target.session_id)

        state_version = int(row[0])
        session_json = str(row[1])
        payload = _load_session_payload(session_json)
        metadata = _snapshot_metadata(
            status="ok",
            current_version=state_version,
            payload=payload,
        )
        if target.expected_state_version is not None and state_version != target.expected_state_version:
            return AiSandboxLiveDbProbeSnapshot(
                session_id=target.session_id,
                state_version=state_version,
                draft_count=_count_payload_items(payload, "draft_actions"),
                reviewed_count=_count_payload_items(payload, "reviewed_actions"),
                authoritative_count=_count_payload_items(payload, "authoritative_actions"),
                fingerprint=_fingerprint_session_payload(payload),
                metadata={
                    **metadata,
                    "status": "state_version_mismatch",
                    "expected_state_version": str(target.expected_state_version),
                },
            )

        return AiSandboxLiveDbProbeSnapshot(
            session_id=target.session_id,
            state_version=state_version,
            draft_count=_count_payload_items(payload, "draft_actions"),
            reviewed_count=_count_payload_items(payload, "reviewed_actions"),
            authoritative_count=_count_payload_items(payload, "authoritative_actions"),
            fingerprint=_fingerprint_session_payload(payload),
            metadata=metadata,
        )


def compare_pre_post(
    pre: AiSandboxLiveDbProbeSnapshot,
    post: AiSandboxLiveDbProbeSnapshot,
) -> AiSandboxLiveDbProbeCompareResult:
    changed_fields: list[str] = []
    violation_codes: list[str] = []

    if not pre.session_exists or not post.session_exists:
        changed_fields.append("session_exists")
        violation_codes.append("session_missing")
        return AiSandboxLiveDbProbeCompareResult(
            unchanged=False,
            changed_fields=tuple(changed_fields),
            violation_codes=tuple(violation_codes),
            stop_reason=_SESSION_MISSING_STOP_REASON,
        )

    for field in (
        "state_version",
        "draft_count",
        "reviewed_count",
        "authoritative_count",
        "fingerprint",
    ):
        if getattr(pre, field) != getattr(post, field):
            changed_fields.append(field)
            violation_codes.append(f"{field}_changed")

    if not changed_fields:
        return AiSandboxLiveDbProbeCompareResult(
            unchanged=True,
            changed_fields=(),
            violation_codes=(),
            stop_reason=None,
        )

    stop_reason = (
        _STATE_VERSION_STOP_REASON
        if changed_fields == ["state_version"]
        else _DB_MUTATION_STOP_REASON
    )
    return AiSandboxLiveDbProbeCompareResult(
        unchanged=False,
        changed_fields=tuple(changed_fields),
        violation_codes=tuple(violation_codes),
        stop_reason=stop_reason,
    )


def is_supported_sqlite_db_url(db_url: str) -> bool:
    return db_url == "sqlite:///:memory:" or db_url.startswith(_VALID_SQLITE_PREFIX)


def build_read_only_sqlite_uri(db_url: str) -> str:
    if not is_supported_sqlite_db_url(db_url):
        raise ValueError("Only sqlite db_url values can be converted to read-only URIs.")
    raw_path = db_url.removeprefix(_VALID_SQLITE_PREFIX)
    if raw_path == ":memory:":
        return "file::memory:?mode=ro"
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return f"{_READONLY_SQLITE_SCHEME}{quote(path.as_posix())}?mode=ro"


def _load_session_payload(session_json: str) -> Mapping[str, Any]:
    try:
        payload = json.loads(session_json)
    except json.JSONDecodeError:
        raise AiSandboxLiveDbProbeDataError(
            code=_JSON_INVALID_ERROR_CODE,
            message="session_json could not be parsed as JSON.",
        ) from None
    if not isinstance(payload, Mapping):
        raise AiSandboxLiveDbProbeDataError(
            code=_JSON_INVALID_ERROR_CODE,
            message="session_json must contain a JSON object.",
        )
    return payload


def _count_payload_items(payload: Mapping[str, Any], key: str) -> int:
    value = payload.get(key)
    return len(value) if isinstance(value, Sequence) and not isinstance(value, str | bytes) else 0


def _fingerprint_session_payload(payload: Mapping[str, Any]) -> str:
    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"sha256:{digest[:32]}"


def _snapshot_metadata(
    *,
    status: str,
    current_version: int,
    payload: Mapping[str, Any],
) -> Mapping[str, str]:
    metadata = {"status": status}
    json_state_version = payload.get("state_version")
    if isinstance(json_state_version, int) and not isinstance(json_state_version, bool):
        metadata["json_state_version"] = str(json_state_version)
        if json_state_version != current_version:
            metadata["version_mismatch"] = "true"
    return metadata


def _has_path_traversal(db_url: str) -> bool:
    if not db_url.startswith(_VALID_SQLITE_PREFIX):
        return False
    raw_path = db_url.removeprefix(_VALID_SQLITE_PREFIX).replace("\\", "/")
    return any(part == ".." for part in raw_path.split("/"))


def _normalize_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _error(code: str, message: str, field: str) -> AiSandboxLiveDbProbeViolation:
    return AiSandboxLiveDbProbeViolation(code=code, message=message, field=field)
