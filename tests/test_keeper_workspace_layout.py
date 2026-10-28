from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import WEB_APP_SHELL_STYLES


def _css_rule(styles: str, selector: str) -> str:
    match = re.search(r"(?:^|\n)\s*" + re.escape(selector) + r"\s*\{([^}]+)\}", styles)
    assert match is not None
    return match.group(1)


def test_desktop_sidebar_scrolls_without_hiding_lower_investigator_links() -> None:
    desktop, mobile = WEB_APP_SHELL_STYLES.split("@media (max-width: 980px)", 1)
    sidebar = _css_rule(desktop, ".sidebar")
    assert "position: sticky;" in sidebar
    assert "height: 100vh;" in sidebar
    assert "height: 100dvh;" in sidebar
    assert "overflow-y: auto;" in sidebar
    assert "scroll-padding-block:" in sidebar

    # The compact mobile navigation belongs to document flow, not a second scroller.
    mobile_sidebar = _css_rule(mobile, ".sidebar")
    assert "position: static;" in mobile_sidebar
    assert "height: auto;" in mobile_sidebar
    assert "overflow-y: visible;" in mobile_sidebar


def test_long_keeper_forms_do_not_use_the_six_column_summary_card_grid() -> None:
    desktop, mobile = WEB_APP_SHELL_STYLES.split("@media (max-width: 980px)", 1)
    operations = _css_rule(desktop, ".keeper-operations-grid")
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in operations
    assert "align-items: start;" in operations
    assert "grid-template-columns: minmax(0, 1fr);" in _css_rule(
        mobile, ".keeper-operations-grid"
    )
    assert "minmax(220px, 1fr)" in _css_rule(desktop, ".surface-grid")


def test_confirmation_rows_pair_normal_sized_controls_with_wrapping_labels() -> None:
    selector = "label:is(.checkbox-row, .checkline)"
    row = _css_rule(WEB_APP_SHELL_STYLES, selector)
    assert "display: flex;" in row and "align-items: flex-start;" in row
    assert "min-height: 44px;" in row and "overflow-wrap: anywhere;" in row
    control = _css_rule(WEB_APP_SHELL_STYLES, selector + ' input:is([type="checkbox"], [type="radio"])')
    assert "flex: 0 0 18px;" in control
    assert "width: 18px;" in control and "height: 18px;" in control
    assert "padding: 0;" in control and "width: 100%" not in control
    assert "outline:" in _css_rule(WEB_APP_SHELL_STYLES, selector + " input:focus-visible")
    assert "width: auto;" in _css_rule(WEB_APP_SHELL_STYLES, ".checkbox-line input")


@pytest.mark.parametrize("field", ["damage_confirmed", "timing_confirmed", "treatment_confirmed"])
def test_confirmation_layout_does_not_replace_labels_or_preselect_consent(
    client: TestClient, field: str,
) -> None:
    from tests.test_wound_treatment import _prepare

    sid, calls = _prepare(client)
    before = client.app.state.session_service.snapshot_session(sid)
    response = client.get(f"/app/sessions/{sid}/keeper")
    match = re.search(r'<label class="checkbox-row">\s*(<input\b[^>]*name="' + field + r'"[^>]*>)(.*?)</label>',
                      response.text, re.S)
    assert match is not None
    control, caption = match.groups()
    assert 'type="checkbox"' in control and 'value="true"' in control and "required" in control
    assert "checked" not in control and re.sub(r"<[^>]*>", "", caption).strip()
    assert client.app.state.session_service.snapshot_session(sid) == before and not calls


def test_legacy_thread_confirmation_is_still_an_explicit_required_checkbox(client: TestClient) -> None:
    from tests.test_keeper_supervised_campaign_world_memory import _follow_up, _start_seeded_source
    from tests.test_keeper_supervised_returning_npc_reentry import _activate

    child = _activate(client, _follow_up(client, _start_seeded_source(client)))
    sid = child["session_id"]
    before = client.app.state.session_service.snapshot_session(sid)
    response = client.get(f"/app/sessions/{sid}/keeper")
    labels = re.findall(r'<label class="checkline">\s*(<input\b[^>]*name="continuation_confirmed"[^>]*>)(.*?)</label>',
                        response.text, re.S)
    assert labels
    for control, caption in labels:
        assert 'type="checkbox"' in control and 'value="true"' in control and "required" in control
        assert "checked" not in control and "我确认" in caption
    assert client.app.state.session_service.snapshot_session(sid) == before


@pytest.mark.parametrize("participant_count", [1, 4])
@pytest.mark.parametrize("active", [False, True])
def test_keeper_form_layout_preserves_role_links_and_read_only_rendering(
    client: TestClient, participant_count: int, active: bool
) -> None:
    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "Layout Keeper",
            "scenario_template": "fog_harbor_bells",
            **{
                f"investigator_{index}_name": f"Investigator {index}"
                for index in range(1, participant_count + 1)
            },
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    session_path = created.headers["location"]
    session_id = session_path.rsplit("/", 1)[-1]
    service = client.app.state.session_service
    if active:
        started = client.post(
            f"{session_path}/keeper/lifecycle",
            data={
                "target_status": "active",
                "expected_state_version": service.snapshot_session(session_id)["state_version"],
            },
            follow_redirects=False,
        )
        assert started.status_code == 303

    before = service.snapshot_session(session_id)
    response = client.get(f"{session_path}/keeper")
    assert response.status_code == 200
    assert response.text.count('class="surface-grid keeper-operations-grid"') == 1
    operations = response.text.split('class="surface-grid keeper-operations-grid"', 1)[1]
    assert operations.index('<h3>Lifecycle</h3>') < operations.index("Keeper 结局确认")
    for index in range(1, participant_count + 1):
        assert f'href="{session_path}/investigator/investigator-{index}"' in response.text
    assert "keeper-attendance-grid" in response.text
    assert "keeper-character-state-grid" in response.text
    assert service.snapshot_session(session_id) == before
