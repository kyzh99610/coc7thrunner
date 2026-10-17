from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ViewerRole
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import (
    _approve, _create_session, _post, _prepare, _session, _snapshot, _start,
    _submit, _submit_rule_check, _use_fixed_rolls,
)


ENGINEERING_COPY = (
    "候选发现", "本草稿", "本轮由", "Keeper", "deterministic", "fail-forward",
    "规则回执", "确定性规则检定", "退回上一版",
)


@pytest.mark.parametrize("count", [1, 4])
def test_future_drafts_separate_story_from_keeper_guidance(
    client: TestClient, count: int,
) -> None:
    names = ("林舟", "周岚", "沈砚", "许墨")[:count]
    sid, keeper, actors = _create_session(client, *names)
    _start(client, sid, keeper)
    for actor in actors:
        _submit(client, sid, actor, "我检查码头脚印的纹路。")
    before = _snapshot(client, sid)
    draft = _prepare(client, sid)
    body = draft["draft_text"]
    assert body.startswith("、".join(names) + "的行动：")
    assert "脚印" in body
    assert not any(marker in body for marker in ENGINEERING_COPY)
    assert draft["structured_action"]["keeper_review_required"] is True
    assert draft["structured_action"]["output_auto_approved"] is False
    assert draft["structured_action"]["source_actor_ids"] == actors
    pending = _snapshot(client, sid)
    for field in ("scenario", "character_states", "current_scene", "authoritative_actions"):
        assert pending[field] == before[field]
    page = client.get(f"/app/sessions/{sid}/keeper").text
    guidance = page.split('class="draft-review-guidance"', 1)[1].split('</aside>', 1)[0]
    assert "主持人审阅提示（不交付玩家）" in guidance
    assert escape(draft["rationale_summary"]) in guidance
    textarea = page.split('name="final_text"', 1)[1].split('</textarea>', 1)[0]
    assert escape(body) in textarea
    assert escape(draft["rationale_summary"]) not in textarea
    _approve(client, sid, keeper, draft)
    approved = _snapshot(client, sid)
    assert approved["authoritative_actions"][-1]["text"] == body
    for actor in actors:
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert body in view
        assert "取得线索的过程" not in view


def test_failed_check_keeps_failure_evidence_without_fabricating_costs(
    client: TestClient,
) -> None:
    sid, keeper, actors = _create_session(client, "林舟")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我检查码头脚印。")
    _use_fixed_rolls(client, 95)
    _submit_rule_check(client, sid, actors[0], endpoint="attribute-check",
                       field_name="attribute_name", field_value="education")
    before = _snapshot(client, sid)
    draft = _prepare(client, sid)
    structured = draft["structured_action"]
    assert structured["fail_forward_required"] is True
    assert structured["failed_rule_check_count"] == 1
    assert structured["rule_check_receipts"][0]["success"] is False
    assert "不得把失败写成成功" in draft["rationale_summary"]
    assert not any(marker in draft["draft_text"] for marker in ENGINEERING_COPY)
    assert "检定成功" not in draft["draft_text"]
    assert {key for key, value in draft["effects"].items() if value} == {"clue_state_effects"}
    _approve(client, sid, keeper, draft)
    after = _snapshot(client, sid)
    for key in ("current_hit_points", "current_sanity", "current_magic_points", "current_luck", "inventory"):
        assert after["character_states"][actors[0]][key] == before["character_states"][actors[0]][key]


def test_private_story_and_guidance_do_not_reach_unselected_players(
    client: TestClient,
) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "沈砚", "许墨")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我检查码头脚印。")
    _post(client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
          data={"draft_result_visibility": "shared_subset"})
    draft = next(d for d in _snapshot(client, sid)["draft_actions"] if d["review_status"] == "pending")
    assert draft["draft_text"].startswith("林舟的行动：")
    assert "未选声明继续等待处理" in draft["rationale_summary"]
    assert draft["effects"]["scene_transitions"] == []
    _approve(client, sid, keeper, draft)
    service = client.app.state.session_service
    for actor in actors:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert (draft["draft_text"] in view) == (actor == actors[0])
        assert "未选声明继续等待处理" not in view


def test_human_authored_and_historical_text_is_never_cleaned_on_read_or_restart(
    client: TestClient,
) -> None:
    sid, keeper, actors = _create_session(client, "林<舟>&")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我检查码头脚印。")
    draft = _prepare(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert escape(draft["draft_text"]) in page
    assert "林<舟>&的行动" not in page
    chosen = '候选发现：这是 Keeper 有意保留的原话，不能自动删去。<script>"旧记录"</script>'
    result = _post(client, f"/app/sessions/{sid}/draft-actions/{draft['draft_id']}/review", session_id=sid,
                   data={"reviewer_id": keeper, "decision": "edit", "final_text": chosen})
    assert "review-edited" in result.headers["location"]
    before = _session(client, sid).model_copy(deep=True)
    assert before.authoritative_actions[-1].text == chosen
    for path in (f"/app/sessions/{sid}/keeper", f"/app/sessions/{sid}/investigator/{actors[0]}", f"/app/sessions/{sid}/recap"):
        html = client.get(path).text
        assert escape(chosen) in html
        assert '<script>"旧记录"</script>' not in html
    assert _session(client, sid) == before
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _session(resumed, sid) == before
        assert resumed.get(f"/app/sessions/{sid}/keeper").status_code == 200
        assert _session(resumed, sid) == before
