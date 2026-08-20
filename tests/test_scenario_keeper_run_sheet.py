from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.api.web_app_layout import (
    WEB_APP_SHELL_STYLES,
    build_original_scenario_scaffold_contract,
)


def test_keeper_run_sheet_has_flexible_fail_forward_play_material() -> None:
    contract = build_original_scenario_scaffold_contract()
    run_sheet = contract["keeper_run_sheet"]
    scene_beats = contract["scene_beats"]
    clue_playbook = contract["clue_playbook"]
    npc_quick_play = contract["npc_quick_play"]
    resolution_paths = contract["resolution_paths"]
    improvisation_aids = contract["improvisation_aids"]

    assert "林守潮" in run_sheet["one_sentence_premise"]
    assert "末班渡船" in run_sheet["opening_read_aloud"]
    assert len(run_sheet["likely_actions"]) >= 3
    assert len(scene_beats) == 10
    assert all(item["required_order"] is False for item in scene_beats)

    assert len(clue_playbook) == 6
    assert all(item["core"] is True for item in clue_playbook)
    assert all(len(item["sources"]) >= 2 for item in clue_playbook)
    assert all(item["fail_forward"] for item in clue_playbook)

    assert len(npc_quick_play) == 4
    required_npc_fields = {
        "name",
        "current_goal",
        "surface_attitude",
        "hidden_concern",
        "knows",
        "resists",
        "pressure_response",
        "voice_cue",
    }
    assert all(required_npc_fields <= item.keys() for item in npc_quick_play)
    assert {item["outcome"] for item in resolution_paths} == {
        "resolved",
        "partial",
        "abandoned",
    }

    improvisation_text = " ".join(
        f"{item['situation']} {item['keeper_response']}"
        for item in improvisation_aids
    )
    assert "卡住" in improvisation_text
    assert "计划外" in improvisation_text
    assert "暴力" in improvisation_text
    assert "反复询问同一 NPC" in improvisation_text


def test_scenario_route_defaults_to_keeper_run_sheet(client: TestClient) -> None:
    response = client.get("/app/scenario-scaffold")

    assert response.status_code == 200
    html = response.text
    required_copy = [
        "雾港钟声 · Keeper 主持手册",
        "场景主持目录",
        "30 秒开场",
        "可直接朗读",
        "Keeper 当前目标",
        "场景张力",
        "下一步主持动作",
        "场景节拍",
        "核心线索",
        "错过时怎么补",
        "NPC 快速扮演",
        "被施压时",
        "结局路径",
        "不自动结案",
        "临场应变",
        "玩家可见素材",
        "开发与安全资料",
    ]
    assert all(copy in html for copy in required_copy)
    assert html.count('class="scenario-beat-card"') == 10
    assert html.count('class="scenario-clue-card"') == 6
    assert html.count('class="scenario-npc-card"') == 4
    assert html.count('class="scenario-resolution-card"') == 3
    assert html.count('class="scenario-improv-card"') == 5
    assert html.count('class="scenario-jump-nav"') == 1
    assert html.count('href="#') >= 6

    development_reference = html.split(
        '<details id="development-reference"', maxsplit=1
    )[1]
    assert development_reference.lstrip().startswith(
        'class="surface collapsible-surface scenario-development-reference">'
    )
    assert "Legacy view：原创场景 scaffold：雾港钟声" in development_reference
    assert "场景 scaffold 人工审查清单" in development_reference


def test_player_safe_reference_excludes_keeper_truth(client: TestClient) -> None:
    html = client.get("/app/scenario-scaffold").text
    player_safe_html = html.split(
        'id="player-safe-reference"', maxsplit=1
    )[1].split('<details id="development-reference"', maxsplit=1)[0]

    assert "公开引子" in player_safe_html
    assert "已知地点" in player_safe_html
    assert "已知人物" in player_safe_html
    assert "开局调查入口" in player_safe_html
    for keeper_only_truth in (
        "潮洞机械",
        "缺失账页",
        "第二个声源",
        "林守潮发现",
        "湿纽扣",
    ):
        assert keeper_only_truth not in player_safe_html


def test_scenario_run_sheet_remains_read_only_and_self_contained(
    client: TestClient,
) -> None:
    html = client.get("/app/scenario-scaffold").text.lower()

    assert "<form" not in html
    assert "<button" not in html
    assert html.count("<script>") == 1
    assert "<script src" not in html
    assert "<img" not in html
    assert " src=" not in html
    assert "https://" not in html
    assert "http://" not in html
    assert "provider_call_made=false" in html
    assert "db_written=false" in html
    assert "canonical_state_mutated=false" in html
    assert "review_enqueued=false" in html
    assert "table_loop_used=false" in html


def test_scenario_run_sheet_has_responsive_navigation_and_grids() -> None:
    assert ".scenario-jump-nav" in WEB_APP_SHELL_STYLES
    assert ".scenario-anchor-target" in WEB_APP_SHELL_STYLES
    assert ".scenario-brief-grid" in WEB_APP_SHELL_STYLES
    assert ".scenario-clue-grid" in WEB_APP_SHELL_STYLES
    assert ".scenario-npc-grid" in WEB_APP_SHELL_STYLES
    assert "@media (max-width: 980px)" in WEB_APP_SHELL_STYLES
    responsive_styles = WEB_APP_SHELL_STYLES.split(
        "@media (max-width: 980px)", maxsplit=1
    )[1]
    assert ".scenario-jump-nav" in responsive_styles
    assert "overflow-x: auto" in responsive_styles
    assert ".scenario-brief-grid" in responsive_styles
    assert "grid-template-columns: 1fr" in responsive_styles
