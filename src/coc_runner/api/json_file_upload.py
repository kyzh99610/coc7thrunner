from __future__ import annotations

import json
from dataclasses import dataclass
from email.parser import BytesParser
from email.policy import default
from typing import Any

from fastapi import Request

from coc_runner.error_details import build_structured_error_detail


DEFAULT_MAX_JSON_FILE_BYTES = 4 * 1024 * 1024
_MAX_MULTIPART_OVERHEAD_BYTES = 64 * 1024
_MAX_MULTIPART_PARTS = 8
_ALLOWED_JSON_CONTENT_TYPES = {
    "application/json",
    "application/octet-stream",
    "text/json",
    "text/plain",
}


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

    content_type = request.headers.get("content-type", "")
    if len(content_type) > 1024 or not content_type.lower().startswith(
        "multipart/form-data;"
    ):
        raise _upload_error(
            "json_file_upload_invalid_content_type",
            "请选择一个本地 JSON 文件后再导入。",
            field_name=field_name,
        )

    envelope_limit = max_file_bytes + _MAX_MULTIPART_OVERHEAD_BYTES
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise _upload_error(
                "json_file_upload_invalid_length",
                "上传请求长度无效，未读取或保存文件。",
                field_name=field_name,
            ) from exc
        if declared_length < 0 or declared_length > envelope_limit:
            raise _upload_error(
                "json_file_upload_too_large",
                f"JSON 备份文件不能超过 {max_file_bytes // (1024 * 1024)} MiB。",
                field_name=field_name,
            )

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > envelope_limit:
            raise _upload_error(
                "json_file_upload_too_large",
                f"JSON 备份文件不能超过 {max_file_bytes // (1024 * 1024)} MiB。",
                field_name=field_name,
            )
        body.extend(chunk)

    try:
        content_type_header = content_type.encode("ascii")
    except UnicodeEncodeError as exc:
        raise _upload_error(
            "json_file_upload_invalid_content_type",
            "上传请求格式无效，未读取或保存文件。",
            field_name=field_name,
        ) from exc

    message = BytesParser(policy=default).parsebytes(
        b"Content-Type: "
        + content_type_header
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + bytes(body)
    )
    if not message.is_multipart() or message.defects:
        raise _upload_error(
            "json_file_upload_invalid_multipart",
            "上传请求格式无效，未读取或保存文件。",
            field_name=field_name,
        )

    parts = list(message.iter_parts())
    if len(parts) > _MAX_MULTIPART_PARTS:
        raise _upload_error(
            "json_file_upload_too_many_parts",
            "上传请求包含过多字段，未读取或保存文件。",
            field_name=field_name,
        )
    matching_parts = [
        part
        for part in parts
        if part.get_content_disposition() == "form-data"
        and part.get_param("name", header="content-disposition") == field_name
    ]
    if len(matching_parts) != 1:
        raise _upload_error(
            "json_file_upload_missing",
            "请选择且只选择一个 JSON 备份文件。",
            field_name=field_name,
        )

    file_part = matching_parts[0]
    filename = file_part.get_filename()
    if not filename or file_part.is_multipart():
        raise _upload_error(
            "json_file_upload_missing",
            "请选择且只选择一个 JSON 备份文件。",
            field_name=field_name,
        )
    if file_part.get_content_type().lower() not in _ALLOWED_JSON_CONTENT_TYPES:
        raise _upload_error(
            "json_file_upload_invalid_file_type",
            "所选文件不是可识别的 JSON 文本文件。",
            field_name=field_name,
        )

    file_bytes = file_part.get_payload(decode=True)
    if file_bytes is None:
        raise _upload_error(
            "json_file_upload_missing",
            "所选 JSON 备份文件没有可读取内容。",
            field_name=field_name,
        )
    if len(file_bytes) > max_file_bytes:
        raise _upload_error(
            "json_file_upload_too_large",
            f"JSON 备份文件不能超过 {max_file_bytes // (1024 * 1024)} MiB。",
            field_name=field_name,
        )
    try:
        decoded = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _upload_error(
            "json_file_upload_invalid_utf8",
            "JSON 备份文件必须使用 UTF-8 编码。",
            field_name=field_name,
        ) from exc
    try:
        payload = json.loads(decoded)
    except json.JSONDecodeError as exc:
        raise _upload_error(
            "json_file_upload_invalid_json",
            "JSON 备份文件无法解析，未导入任何存档。",
            field_name=field_name,
        ) from exc
    if not isinstance(payload, dict):
        raise _upload_error(
            "json_file_upload_root_not_object",
            "JSON 备份文件的顶层必须是对象。",
            field_name=field_name,
        )
    return ParsedJsonFileUpload(
        filename=filename,
        payload=payload,
        size_bytes=len(file_bytes),
    )
