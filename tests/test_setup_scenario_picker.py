from __future__ import annotations

from html.parser import HTMLParser

from fastapi.testclient import TestClient


class _Radios(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.radios: list[dict[str, str | None]] = []
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "input" and values.get("name") == "scenario_template":
            self.radios.append(values)


def test_error_redisplay_keeps_selection_and_form_input(client: TestClient) -> None:
    response = client.post("/app/setup", data={"scenario_template": "blackout_clinic", "keeper_name": "测试主持",
                                               "playtest_group": "不能因出错丢失的分组"})
    assert response.status_code == 400
    selected = [radio for radio in _Radios(response.text).radios if "checked" in radio]
    assert len(selected) == 1 and selected[0]["value"] == "blackout_clinic"
    assert "不能因出错丢失的分组" in response.text
    assert client.app.state.session_service.list_session_ids() == []


