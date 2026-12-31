from __future__ import annotations

from dataclasses import dataclass, field
from email.message import Message
from email.parser import BytesParser
from email.policy import default

from fastapi import Request

from coc_runner.error_details import build_structured_error_detail


DEFAULT_MULTIPART_OVERHEAD_BYTES = 64 * 1024
DEFAULT_MAX_MULTIPART_PARTS = 8


@dataclass(frozen=True)
class ParsedMultipartFileUpload:
    filename: str
    content: bytes
    content_type: str
    size_bytes: int
    fields: dict[str, str] = field(default_factory=dict)


def _size(limit: int) -> str:
    return f"{limit // (1024 * 1024)} MB" if limit >= 1024 * 1024 else f"{limit // 1024} KB"


def _upload_error(
    code: str,
    message: str,
    *,
    scope: str,
    field_name: str,
) -> ValueError:
    return ValueError(
        build_structured_error_detail(
            code=code,
            message=message,
            scope=scope,
            field_name=field_name,
        )
    )


async def read_single_multipart_file(
    request: Request,
    *,
    field_name: str,
    max_file_bytes: int,
    allowed_content_types: frozenset[str],
    error_code_prefix: str,
    error_scope: str,
    file_label: str,
    file_only: bool = False,
) -> ParsedMultipartFileUpload:
    """Read one bounded multipart file without requiring python-multipart."""

    content_type = request.headers.get("content-type", "")
    if (
        len(content_type) > 1024
        or "\r" in content_type
        or "\n" in content_type
        or not content_type.lower().startswith("multipart/form-data;")
    ):
        raise _upload_error(
            f"{error_code_prefix}_invalid_content_type",
            f"请先选一个{file_label.strip()}再导入。",
            scope=error_scope,
            field_name=field_name,
        )

    envelope_limit = max_file_bytes + DEFAULT_MULTIPART_OVERHEAD_BYTES
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise _upload_error(
                f"{error_code_prefix}_invalid_length",
                "文件没有传完，请重新选择再试。",
                scope=error_scope,
                field_name=field_name,
            ) from exc
        if declared_length < 0 or declared_length > envelope_limit:
            raise _upload_error(
                f"{error_code_prefix}_too_large",
                f"{file_label}不能超过 {_size(max_file_bytes)}。",
                scope=error_scope,
                field_name=field_name,
            )

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > envelope_limit:
            raise _upload_error(
                f"{error_code_prefix}_too_large",
                f"{file_label}不能超过 {_size(max_file_bytes)}。",
                scope=error_scope,
                field_name=field_name,
            )
        body.extend(chunk)

    try:
        content_type_header = content_type.encode("ascii")
    except UnicodeEncodeError as exc:
        raise _upload_error(
            f"{error_code_prefix}_invalid_content_type",
            "文件没有传上来，请重新选择再试。",
            scope=error_scope,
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
            f"{error_code_prefix}_invalid_multipart",
            "文件没有传上来，请重新选择再试。",
            scope=error_scope,
            field_name=field_name,
        )

    parts = list(message.iter_parts())
    if len(parts) > DEFAULT_MAX_MULTIPART_PARTS or (file_only and len(parts) != 1):
        raise _upload_error(
            f"{error_code_prefix}_too_many_parts",
            "这次上传的内容不对，没有保存。",
            scope=error_scope,
            field_name=field_name,
        )
    if any(
        part.defects
        or part.is_multipart()
        or len(part.get_all("content-disposition", [])) != 1
        or len(part.get_all("content-type", [])) > 1
        or part.get_content_disposition() != "form-data"
        or part.get("content-transfer-encoding") is not None
        for part in parts
    ):
        raise _upload_error(
            f"{error_code_prefix}_invalid_multipart",
            "文件没有传上来，请重新选择再试。",
            scope=error_scope,
            field_name=field_name,
        )
    matching_parts = [
        part
        for part in parts
        if part.get_content_disposition() == "form-data"
        and part.get_param("name", header="content-disposition") == field_name
    ]
    if len(matching_parts) != 1 or sum(
        part.get_filename() is not None for part in parts
    ) != 1:
        raise _upload_error(
            f"{error_code_prefix}_missing",
            f"请选择且只选择一个{file_label}。",
            scope=error_scope,
            field_name=field_name,
        )

    file_part = matching_parts[0]
    filename = file_part.get_filename()
    if not filename or file_part.is_multipart():
        raise _upload_error(
            f"{error_code_prefix}_missing",
            f"请选择且只选择一个{file_label}。",
            scope=error_scope,
            field_name=field_name,
        )
    uploaded_content_type = file_part.get_content_type().lower()
    if uploaded_content_type not in allowed_content_types:
        raise _upload_error(
            f"{error_code_prefix}_invalid_file_type",
            f"这不是{file_label}。",
            scope=error_scope,
            field_name=field_name,
        )

    file_bytes = file_part.get_payload(decode=True)
    if file_bytes is None:
        raise _upload_error(
            f"{error_code_prefix}_missing",
            f"所选{file_label}没有可读取内容。",
            scope=error_scope,
            field_name=field_name,
        )
    if len(file_bytes) > max_file_bytes:
        raise _upload_error(
            f"{error_code_prefix}_too_large",
            f"{file_label}不能超过 {_size(max_file_bytes)}。",
            scope=error_scope,
            field_name=field_name,
        )
    return ParsedMultipartFileUpload(
        filename=filename,
        content=file_bytes,
        content_type=uploaded_content_type,
        size_bytes=len(file_bytes),
        fields=_text_fields([part for part in parts if part is not file_part]),
    )


def _text_fields(parts: list[Message]) -> dict[str, str]:
    """What was typed next to the file. Anything odd is left out, so the form's own checks miss it."""
    fields: dict[str, str] = {}
    for part in parts:
        name, payload = part.get_param("name", header="content-disposition"), part.get_payload(decode=True)
        if isinstance(name, str) and isinstance(payload, bytes) and name not in fields and len(payload) <= 4096:
            fields[name] = payload.decode("utf-8", errors="replace")
    return fields
