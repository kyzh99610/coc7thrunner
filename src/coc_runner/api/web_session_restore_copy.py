from __future__ import annotations

from html import escape
from uuid import uuid4


def render_restore_copy_identity(source_id: str) -> str:
    return (f'<input type="hidden" name="restore_request_id" value="{uuid4().hex}">'
            f'<input type="hidden" name="restore_source_id" value="{escape(source_id, quote=True)}">')
