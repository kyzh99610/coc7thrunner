from __future__ import annotations

from fastapi import Request

from coc_runner.api.multipart_file_upload import (
    ParsedMultipartFileUpload,
    read_single_multipart_file,
)
from coc_runner.application.character_sheet_upload import (
    MAX_CHARACTER_SHEET_UPLOAD_BYTES,
)


_ALLOWED_XLSX_CONTENT_TYPES = frozenset(
    {
        "application/octet-stream",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
)


async def read_xlsx_file_upload(
    request: Request,
    *,
    field_name: str,
) -> ParsedMultipartFileUpload:
    return await read_single_multipart_file(
        request,
        field_name=field_name,
        max_file_bytes=MAX_CHARACTER_SHEET_UPLOAD_BYTES,
        allowed_content_types=_ALLOWED_XLSX_CONTENT_TYPES,
        error_code_prefix="character_sheet_upload",
        error_scope="character_sheet_upload",
        file_label=" XLSX 人物卡",
    )
