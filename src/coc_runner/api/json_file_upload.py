from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from fastapi import Request

from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.error_details import build_structured_error_detail


DEFAULT_MAX_JSON_FILE_BYTES = 4 * 1024 * 1024
_ALLOWED_JSON_CONTENT_TYPES = frozenset(
    {
        "application/json",
        "application/octet-stream",
        "text/json",
        "text/plain",
    }
)


@dataclass(frozen=True)
class ParsedJsonFileUpload:
    filename: str
    payload: dict[str, Any]
    size_bytes: int


def _upload_error(code: str, message: str, *, field_name: str) -> ValueError:
    return ValueError(
        build_structured_error_detail(
            code=code,
            message=message,
            scope="json_file_upload",
            field_name=field_name,
        )
    )


async def read_json_file_upload(
    request: Request,
    *,
    field_name: str,
    max_file_bytes: int = DEFAULT_MAX_JSON_FILE_BYTES,
) -> ParsedJsonFileUpload:
    """Read one bounded multipart JSON file without requiring python-multipart."""

    upload = await read_single_multipart_file(
        request,
        field_name=field_name,
        max_file_bytes=max_file_bytes,
        allowed_content_types=_ALLOWED_JSON_CONTENT_TYPES,
        error_code_prefix="json_file_upload",
        error_scope="json_file_upload",
        file_label=" 备份文件",
    )
    try:
        decoded = upload.content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _upload_error(
            "json_file_upload_invalid_utf8",
            "这个文件读不出来，可能被别的软件改过编码。",
            field_name=field_name,
        ) from exc
    try:
        payload = json.loads(decoded)
    except json.JSONDecodeError as exc:
        raise _upload_error(
            "json_file_upload_invalid_json",
            "这个文件读不出来，没有导入。",
            field_name=field_name,
        ) from exc
    if not isinstance(payload, dict):
        raise _upload_error(
            "json_file_upload_root_not_object",
            "这不是本程序导出的文件。",
            field_name=field_name,
        )
    return ParsedJsonFileUpload(
        filename=upload.filename,
        payload=payload,
        size_bytes=upload.size_bytes,
    )
