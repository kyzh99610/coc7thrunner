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
