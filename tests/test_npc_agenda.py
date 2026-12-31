from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.npc_agenda import CHOICE, next_searches, search_priorities
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_investigation import TITLE, arrive, prepared_path, setup, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fields, _introduce, _post
from tests.test_keeper_npc_schedule import _advance
from tests.test_npc_investigation_promises import follow, promise, setup as promise_case
from tests.test_npc_investigation_routes import fixed_total, open_case, settle_first
from tests.test_npc_investigation_timing import mail_case
from tests.helpers import opened_session


def choose(client: TestClient, current: SessionState, index: int, *, clear: bool = False, **fields: str) -> Response:
    step = "unprioritize" if clear else "prioritize"
    path = prepared_path(current, index).rsplit("/", 1)[0]
    return client.post(f"{path}/{step}", data=_fields(current, **fields), follow_redirects=False)


def simple_case(client: TestClient) -> str:
    sid = setup(client)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    return sid


def test_private_preference_keeps_person_place_and_original_promise_separate(client: TestClient) -> None:
    sid = simple_case(client)
    original = state(client, sid)
    away, local = original.scenario.npc_investigation_plans
    first, = next_searches(original)
    assert first.plan == local and not first.blocker
    assert choose(client, original, 0).status_code == 303
    selected = state(client, sid)
    assert selected.state_version == original.state_version + 1
    assert selected.canonical_state == original.canonical_state and not selected.npc_investigations
    assert selected.npc_conversations == original.npc_conversations
    assert original.scenario == selected.scenario
    preferred, = next_searches(selected)
    assert preferred.plan == away and preferred.blocker and preferred.priority
    assert start(client, selected, 0).status_code == 400
    keeper = f"/app/sessions/{sid}/keeper"
    html = client.get(keeper).text
    assert 'id="keeper-npc-agenda"' in html and "不提醒了" in html and "还没到要查的地方" in html
    assert prepared_path(selected, 1) in html and prepared_path(selected, 0) not in html
    service = client.app.state.session_service
    outputs = [service.export_readable_session_record(sid).model_dump_json()]
    for participant in selected.participants:
        actor = participant.actor_id
        outputs.append(service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json())
        for suffix in ("", "/recap"):
            result = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert result.status_code == 200
            outputs.append(result.text)
    assert all(key not in output for output in outputs
               for key in (CHOICE, "npc_search_choice", "优先安排", "同伴下一步", TITLE, away.plan_id))
    assert state(client, sid) == selected
    assert start(client, selected, 1).status_code == 303
    assert search_priorities(state(client, sid)) == {away.npc_id: away.plan_id}
    assert _post(client, state(client, sid), "suspend", reason="先去仓库").status_code == 303
    on_site = arrive(client, sid)
    assert not next_searches(on_site)[0].blocker
    assert start(client, on_site, 0).status_code == 303
    done = state(client, sid)
    assert not next_searches(done) and not search_priorities(done)
    assert choose(client, done, 0).status_code == 400


def test_choice_survives_autosave_restore_and_reopen_but_copy_changes_are_local(client: TestClient) -> None:
    sid = simple_case(client)
    assert choose(client, state(client, sid), 0).status_code == 303
    original = state(client, sid)
    save = SessionAutosaveService(client.app.state.session_service).list_page(sid).items[0]
    path, form = restore_form(client, sid, "autosave", save.snapshot_id)
    restored = client.post(path, data=form | {"expected_snapshot_version": str(save.version)}, follow_redirects=False)
    assert restored.status_code == 303
    copy = opened_session(restored)
    assert copy != sid
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        current = state(reopened, copy)
        assert search_priorities(current) == search_priorities(original)
        assert choose(reopened, current, 1).status_code == 303
        changed = state(reopened, copy)
        assert next_searches(changed)[0].plan == original.scenario.npc_investigation_plans[1]
        assert choose(reopened, changed, 0, clear=True).status_code == 409
        assert choose(reopened, changed, 1, clear=True).status_code == 303
        assert not search_priorities(state(reopened, copy))
        assert state(reopened, sid) == original


def test_priority_cannot_make_or_revive_a_promise(client: TestClient) -> None:
    sid = promise_case(client)
    assert not next_searches(state(client, sid))
    assert choose(client, state(client, sid), 1).status_code == 303
    held = state(client, sid)
    assert "当面答应" in next_searches(held)[0].blocker
    assert start(client, held, 1).status_code == 400
    assert promise(client, held, 1).status_code == 303
    promised = state(client, sid)
    assert not next_searches(promised)[0].blocker
    assert follow(client, promised, "closed", "同伴不愿继续。").status_code == 303
    released = state(client, sid)
    assert next_searches(released)[0].blocker
    assert start(client, released, 1).status_code == 400
    assert state(client, sid) == released


@pytest.mark.parametrize("total, expected", [(32, 0), (40, 2)])
def test_next_step_follows_actual_difficulty_not_draft_or_roll_success(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, expected: int,
) -> None:
    calls = fixed_total(monkeypatch, total)
    sid = open_case(client)
    before = state(client, sid)
    assert next_searches(before)[0].plan == before.scenario.npc_investigation_plans[1] and not calls
    rolled = settle_first(client, sid)
    row, = next_searches(rolled)
    assert row.plan == before.scenario.npc_investigation_plans[expected]
    assert row.reason == "接着上次的发现查" and calls == [65]


def test_preference_needs_confirmation_and_is_not_an_untrusted_action(client: TestClient) -> None:
    title = "核对暗号<script>bad()</script>"
    sid = mail_case(client, title=title)
    current = state(client, sid)
    assert "npc_search_choice" not in current.model_dump_json()
    for kwargs in ({"confirmed": "false"}, {"selected": "true"}, {"npc_id": "driver"}):
        assert choose(client, current, 1, **kwargs).status_code == 400
    assert state(client, sid) == current
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda i: choose(client, current, i).status_code, [0, 1]))
    assert sorted(statuses) == [303, 409]
    chosen = state(client, sid)
    assert choose(client, current, 2).status_code == 409
    if next_searches(chosen)[0].plan.title != title:
        assert choose(client, chosen, 1).status_code == 303
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert escape(title) in page and title not in page
    picked = state(client, sid)
    for defect in ("actor_id", "visibility_scope", "is_authoritative", "visible_to", "text", "npc_id", "plan_id", "missing"):
        data = picked.model_dump(mode="json")
        event = data["timeline"][-1]
        if defect == "missing":
            event.pop("npc_search_choice")
        elif defect in {"npc_id", "plan_id"}:
            event["npc_search_choice"][defect] = "not-here"
        else:
            event[defect] = {"actor_id": "investigator-1", "visibility_scope": "public",
                             "is_authoritative": False, "visible_to": ["investigator-1"], "text": "伪造"}[defect]
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
    _advance(client, sid, 6)
    assert "来不及" in next_searches(state(client, sid))[0].blocker
