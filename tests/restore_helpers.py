from __future__ import annotations

from html.parser import HTMLParser

from fastapi.testclient import TestClient


class RestoreForm(HTMLParser):
    def __init__(self, action: str) -> None:
        super().__init__()
        self.action = action
        self.inside = False
        self.fields: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == 'form':
            self.inside = values.get('action') == self.action
        elif self.inside and tag == 'input' and values.get('type') == 'hidden':
            self.fields[str(values['name'])] = str(values.get('value') or '')

    def handle_endtag(self, tag: str) -> None:
        if tag == 'form':
            self.inside = False


def restore_form(client: TestClient, sid: str, kind: str, record_id: str) -> tuple[str, dict[str, str]]:
    base = f'/app/sessions/{sid}/keeper'
    if kind == 'autosave':
        path = f'{base}/autosaves/{record_id}/restore'
        page = client.get(f'{base}/autosaves', params={'selected': record_id})
    else:
        path = f'{base}/checkpoints/{record_id}/restore'
        page = client.get(base)
    assert page.status_code == 200
    parser = RestoreForm(path)
    parser.feed(page.text)
    return path, parser.fields | {'restore_as_new_session_confirmed': 'true'}
