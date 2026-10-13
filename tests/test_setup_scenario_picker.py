from __future__ import annotations

from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.playtest_setup import _playtest_scenario_templates
from coc_runner.api.web_setup_scenario_picker import render_setup_scenario_picker


class _Radios(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.radios: list[dict[str, str | None]] = []
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "input" and values.get("name") == "scenario_template":
            self.radios.append(values)


@pytest.mark.parametrize("template", _playtest_scenario_templates(), ids=lambda t: t["template_id"])
def test_each_selection_has_one_checked_radio_and_matching_live_preview(client: TestClient, template: dict) -> None:
    page = client.get("/app/setup", params={"scenario_template": template["template_id"]})
    assert page.status_code == 200
    radios = _Radios(page.text).radios
    assert len(radios) == 4
    selected = [radio for radio in radios if "checked" in radio]
    assert len(selected) == 1 and selected[0]["value"] == template["template_id"]
    index = selected[0]["data-preview-index"]
    assert f':has(input[data-preview-index="{index}"]:checked) [data-scenario-preview-index="{index}"]{{display:block}}' in page.text
    assert '<div aria-live="polite" aria-atomic="true">' in page.text
    assert "<strong>" + template["title"] + "</strong>" in page.text
    assert "script" not in render_setup_scenario_picker([template], selected_template=template["template_id"])
    assert client.app.state.session_service.list_sessions() == []


def test_error_redisplay_keeps_selection_and_form_input(client: TestClient) -> None:
    response = client.post("/app/setup", data={"scenario_template": "blackout_clinic", "keeper_name": "测试主持",
                                               "playtest_group": "不能因出错丢失的分组"})
    assert response.status_code == 400
    selected = [radio for radio in _Radios(response.text).radios if "checked" in radio]
    assert len(selected) == 1 and selected[0]["value"] == "blackout_clinic"
    assert "不能因出错丢失的分组" in response.text
    assert client.app.state.session_service.list_sessions() == []


def test_picker_escapes_scenario_text_and_does_not_put_ids_in_css() -> None:
    template = {**_playtest_scenario_templates()[0], "template_id": 'bad"]{color:red}<script>',
                "title": '<img src="https://outside.invalid">', "summary": "<script>alert(1)</script>",
                "experience_hint": "<svg onload=alert(2)>", "recommended_party": "<b>四人</b>"}
    html = render_setup_scenario_picker([template], selected_template=template["template_id"], show_identifiers=True)
    assert '<script>' not in html and '<img ' not in html and '<svg ' not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    assert template["template_id"] not in css
    assert 'data-preview-index="0" checked' in html
