from __future__ import annotations

import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.web_app import _default_manual_investigator_form_values
from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.api.web_character_rolls import apply_standard_roll_to_form
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_workcopy import CHARACTER_CONFIRMATIONS, InvestigatorWorkCopy
from coc_runner.infrastructure.local_campaign_archive import create_campaign_backup, restore_campaign_backup
from coc_runner.infrastructure.models import InvestigatorRollKeyRecord, InvestigatorWorkCopyRecord
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.local_campaign_archive import CampaignArchiveError
from coc_runner.main import create_app
from tests.test_standard_investigator_rolls import _input


ROOT = "/app/investigators/workcopies"


def _partial(client: TestClient) -> dict[str, str]:
    page = client.get("/app/investigators/new")
    values = _default_manual_investigator_form_values()
    for key in ("creation_request_id", "character_workcopy_id", "character_workcopy_revision"):
        values[key] = _input(page.text, key)
    return values | {"age": "", "attribute_strength": "", "investigator_name": "  未完记者  ",
                     "player_private_notes": "PRIVATE_DRAFT_NOTE", "keeper_secret": "PRIVATE_KEEPER_TRUTH"}


def _item(client: TestClient, form: dict[str, str]):
    return client.app.state.investigator_workcopy_service.get(
        client.cookies.get(WRITER_COOKIE), form["character_workcopy_id"],
    )


def test_incomplete_card_is_private_draft_not_final_source_or_game(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    form = _partial(client)
    form.update(skill_grid_row_count="3", skill_row_0_name="摄影", skill_row_0_base="10",
                skill_row_0_occupation="", skill_row_0_interest="", skill_row_1_name="待补技能",
                skill_row_1_base="", skill_row_2_name="", keeper_review_confirmed="confirmed",
                keeper_skill_rule_override_confirmed="confirmed", roll_replace_confirmed="confirmed")
    monkeypatch.setattr(client.app.state.knowledge_service, "create_manual_investigator", lambda *args: pytest.fail("draft is not final"))
    monkeypatch.setattr(client.app.state.session_service, "start_session", lambda *args: pytest.fail("draft is not a game"))
    response = client.post(ROOT + "/save", data=form)
    assert response.status_code == 200 and "已打开未完成人物卡" in response.text
    item = _item(client, form)
    assert item.revision == 1 and item.content.fields["investigator_name"] == "  未完记者  "
    assert item.content.fields["attribute_strength"] == ""
    assert item.content.fields["skill_row_0_occupation"] == ""
    assert item.content.fields["skill_row_1_name"] == "待补技能"
    assert not CHARACTER_CONFIRMATIONS & item.content.fields.keys()
    assert not {"intent", "character_workcopy_id", "character_workcopy_revision"} & item.content.fields.keys()
    assert _input(response.text, "age") == "" and _input(response.text, "skill_row_0_occupation") == ""
    assert "PRIVATE_DRAFT_NOTE" in response.text and "PRIVATE_KEEPER_TRUTH" in response.text
    for key in CHARACTER_CONFIRMATIONS:
        assert not re.search(rf'name="{key}"[^>]*checked', response.text)
    assert client.app.state.knowledge_service.list_sources() == []
    assert client.app.state.session_service.repository.list_sessions() == []
    assert response.history[0].status_code == 303
    assert response.headers["cache-control"] == "no-store"


def test_restart_resumes_receipt_age_dice_and_editor_without_reroll_or_review(client: TestClient) -> None:
    form = _partial(client) | {"age": "30", "investigator_name": "续写记者"}
    original_roll = client.app.state.investigator_rolls.for_draft(form["creation_request_id"])
    apply_standard_roll_to_form(form, original_roll)
    assert client.post(ROOT + "/save", data=form).status_code == 200
    age_dice = client.app.state.investigator_rolls.age_dice(form["creation_request_id"])
    expected_dice = [age_dice(sides) for sides in (100, 10, 100, 10)]
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, client.cookies.get(WRITER_COOKIE), path="/app")
        page = restarted.get(ROOT + "/" + form["character_workcopy_id"])
        assert page.status_code == 200 and _input(page.text, "standard_roll_receipt") == form["standard_roll_receipt"]
        assert restarted.app.state.investigator_rolls.verify(form["creation_request_id"], form["standard_roll_receipt"]) == original_roll
        dice = restarted.app.state.investigator_rolls.age_dice(form["creation_request_id"])
        assert [dice(sides) for sides in (100, 10, 100, 10)] == expected_dice
        adjusted = restarted.post("/app/investigators/new", data=form | {
            "character_workcopy_revision": "1", "intent": "apply_age_adjustment",
        })
        assert adjusted.status_code == 200 and _input(adjusted.text, "age_adjustment_applied") == "confirmed"
        form.update({key: _input(adjusted.text, key) for key in (
            "age_adjustment_applied", "age_adjustment_before", "age_adjustment_applied_age", "attribute_education",
        )})
        form["character_workcopy_revision"] = "1"
        assert restarted.post(ROOT + "/save", data=form).status_code == 200
        opened = restarted.get(ROOT + "/" + form["character_workcopy_id"])
        assert _input(opened.text, "age_adjustment_applied") == "confirmed"
        assert _input(opened.text, "attribute_education") == form["attribute_education"]
        assert not re.search(r'name="keeper_review_confirmed"[^>]*checked', opened.text)


def test_other_browser_cannot_list_read_overwrite_or_finalize_private_draft(client: TestClient) -> None:
    form = _partial(client)
    assert client.post(ROOT + "/save", data=form).status_code == 200
    before = _item(client, form)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as other:
        other.get("/app/investigators/new")
        assert "未完记者" not in other.get(ROOT).text
        page = other.get(ROOT + "/" + form["character_workcopy_id"])
        assert page.status_code == 404 and "PRIVATE" not in page.text
        assert other.post(ROOT + "/save", data=form).status_code == 400
        final = other.post("/app/investigators/new", data=form | {"intent": "save", "character_workcopy_revision": "1"})
        assert final.status_code == 400
    assert _item(client, form) == before


def test_private_cookie_hash_and_roll_key_never_appear_in_editor_or_listing(client: TestClient) -> None:
    form = _partial(client)
    page = client.post(ROOT + "/save", data=form)
    factory = client.app.state.session_service.repository.session_factory
    with factory() as db:
        row = db.get(InvestigatorWorkCopyRecord, form["character_workcopy_id"])
        key = db.get(InvestigatorRollKeyRecord, "standard-v1").secret_hex
        assert row.owner_hash != client.cookies.get(WRITER_COOKIE)
        assert client.cookies.get(WRITER_COOKIE) not in row.content_json
    assert key not in page.text and key not in client.get(ROOT).text
    assert "PRIVATE_KEEPER_TRUTH" not in client.get(ROOT).text


def test_duplicate_stale_and_future_saves_do_not_clobber_newer_draft(client: TestClient) -> None:
    form = _partial(client)
    assert client.post(ROOT + "/save", data=form).status_code == 200
    assert client.post(ROOT + "/save", data=form).status_code == 200
    assert _item(client, form).revision == 1
    assert client.post(ROOT + "/save", data=form | {"character_workcopy_revision": "1", "investigator_name": "新版"}).status_code == 200
    stale = client.post(ROOT + "/save", data=form | {"character_workcopy_revision": "1", "investigator_name": "旧页编辑"})
    assert stale.status_code == 409 and "旧页编辑" in stale.text
    assert _item(client, form).title == "新版"
    assert client.post(ROOT + "/save", data=form | {"character_workcopy_revision": "999"}).status_code == 409
    final = client.post("/app/investigators/new", data=form | {"character_workcopy_revision": "1", "intent": "save"})
    assert final.status_code == 409 and client.app.state.knowledge_service.list_sources() == []


def test_concurrent_writers_have_exactly_one_winner(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + "/save", data=form)
    barrier = Barrier(2)
    token = client.cookies.get(WRITER_COOKIE)
    def save(name: str) -> bool:
        barrier.wait(timeout=5)
        try:
            client.app.state.investigator_workcopy_service.save(token, form["character_workcopy_id"], 1, form | {"investigator_name": name})
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(save, ("并发甲", "并发乙"))).count(True) == 1
    assert _item(client, form).revision == 2


def test_missing_owner_cannot_save_and_preset_switch_is_a_new_identity(client: TestClient) -> None:
    form = _partial(client)
    client.cookies.delete(WRITER_COOKIE)
    assert client.post(ROOT + "/save", data=form).status_code == 403
    page = client.get("/app/investigators/new?preset=archive_researcher")
    assert _input(page.text, "creation_request_id") != form["creation_request_id"]
    assert _input(page.text, "character_workcopy_id") != form["character_workcopy_id"]


def test_investigator_role_cannot_read_drafts_even_with_copied_owner_cookie(tmp_path: Path) -> None:
    from tests.test_original_scenario_authoring import form_payload
    origin = "http://127.0.0.1:8765"
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'roles.sqlite').as_posix()}")
    app = create_app(settings)
    with TestClient(app, base_url=origin, client=("127.0.0.1", 42000)) as keeper:
        form = _partial(keeper)
        assert keeper.post(ROOT + "/save", data=form, headers={"origin": origin}).status_code == 200
        keeper.get("/app/setup")
        started = keeper.post("/app/scenarios/create", data=form_payload(), headers={"origin": origin}, follow_redirects=False)
        assert started.status_code == 303
        sid = started.headers["location"].split("/")[3]
        with TestClient(app, base_url=origin, client=("127.0.0.1", 42001)) as player:
            player.get(f"/app/sessions/{sid}/join")
            joined = player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, "investigator-1")},
                                 headers={"origin": origin}, follow_redirects=False)
            assert joined.status_code == 303
            player.cookies.set(WRITER_COOKIE, keeper.cookies.get(WRITER_COOKIE), path="/app")
            for path in (ROOT, ROOT + "/" + form["character_workcopy_id"],
                         ROOT + "/" + form["character_workcopy_id"] + "/export", "/app/investigators/new"):
                page = player.get(path)
                assert page.status_code == 403 and "PRIVATE" not in page.text
            assert player.post(ROOT + "/save", data=form, headers={"origin": origin}).status_code == 403
            denied_import = player.post(ROOT + "/import", files={"character_draft_file": ("private.json", b"{}", "application/json")},
                                        headers={"origin": origin})
            assert denied_import.status_code == 403


@pytest.mark.parametrize("malformed", [False, True])
def test_old_backup_compatibility_checks_optional_character_table_schema(tmp_path: Path, malformed: bool) -> None:
    path = tmp_path / "local-data" / "campaigns.sqlite"
    database = Database(f"sqlite:///{path.as_posix()}")
    database.create_all()
    database.engine.dispose()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE investigator_workcopies")
        db.execute("DROP TABLE investigator_roll_keys")
    backup = create_campaign_backup(tmp_path)
    database.create_all()
    database.engine.dispose()
    if malformed:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("ALTER TABLE investigator_workcopies ADD COLUMN injected TEXT")
        with pytest.raises(CampaignArchiveError, match="incompatible_schema"):
            restore_campaign_backup(tmp_path, backup.path)
    else:
        assert restore_campaign_backup(tmp_path, backup.path).session_count == 0
        database.create_all()
        database.engine.dispose()


@pytest.mark.parametrize("payload", [
    "creation_request_id=" + "a" * 32 + "&creation_request_id=" + "b" * 32,
    "keeper_secret=%FF", "keeper_secret=%xy", "unknown=inject", "skill_row_60_name=too-many",
    "skill_grid_row_count=abc", "keeper_secret=" + "长" * 1201,
])
def test_malformed_or_unbounded_form_is_rejected_without_write(client: TestClient, payload: str) -> None:
    client.get("/app/investigators/new")
    response = client.post(ROOT + "/save", content=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400
    assert client.app.state.investigator_workcopy_service.list(client.cookies.get(WRITER_COOKIE)) == []


def test_forged_receipt_and_changed_creation_identity_fail_closed(client: TestClient) -> None:
    form = _partial(client)
    receipt = client.app.state.investigator_rolls.for_draft(form["creation_request_id"])
    apply_standard_roll_to_form(form, receipt)
    assert client.post(ROOT + "/save", data=form).status_code == 200
    forged = json.loads(form["standard_roll_receipt"])
    forged["dice"][0] = 7 - forged["dice"][0]
    assert client.post(ROOT + "/save", data=form | {"standard_roll_receipt": json.dumps(forged)}).status_code == 400
    assert client.post(ROOT + "/save", data=form | {
        "creation_request_id": "f" * 32, "standard_roll_receipt": "", "character_workcopy_revision": "1",
    }).status_code == 409
    assert _item(client, form).revision == 1


def test_private_field_limits_match_editor_and_preserve_full_text(client: TestClient) -> None:
    form = _partial(client) | {"player_private_notes": "私" * 1200, "keeper_secret": "密" * 1200}
    response = client.post(ROOT + "/save", data=form)
    assert response.status_code == 200
    assert _item(client, form).content.fields["player_private_notes"] == "私" * 1200
    assert _item(client, form).content.fields["keeper_secret"] == "密" * 1200
    assert "私" * 1200 in response.text and "密" * 1200 in response.text


def test_incomplete_skill_rows_cannot_disappear_behind_invalid_row_count(client: TestClient) -> None:
    form = _partial(client) | {"skill_row_12_name": "待分配技能", "skill_grid_row_count": ""}
    response = client.post(ROOT + "/save", data=form)
    assert response.status_code == 200 and _input(response.text, "skill_row_12_name") == "待分配技能"
    assert _item(client, form).content.fields["skill_grid_row_count"] == "13"
    bad = form | {"skill_grid_row_count": "2", "character_workcopy_revision": "1"}
    assert client.post(ROOT + "/save", data=bad).status_code == 400
    assert _item(client, form).revision == 1


def test_script_text_is_escaped_and_drafts_do_not_preapprove_final_creation(client: TestClient) -> None:
    from tests.test_manual_investigator_creation import _form
    form = _form() | {"keeper_secret": '</textarea><script>alert("private")</script>'}
    client.get("/app/investigators/new")
    response = client.post(ROOT + "/save", data=form)
    assert response.status_code == 200 and '<script>alert("private")</script>' not in response.text
    assert "&lt;script&gt;" in response.text
    final = client.post("/app/investigators/new", data=form | {"character_workcopy_revision": "1", "intent": "save"})
    assert final.status_code == 400
    assert client.app.state.knowledge_service.list_sources() == []
    final = client.post("/app/investigators/new", data=form | {
        "character_workcopy_revision": "1", "intent": "save", "keeper_review_confirmed": "confirmed",
    }, follow_redirects=False)
    assert final.status_code == 303
    duplicate = client.post("/app/investigators/new", data=form | {
        "character_workcopy_revision": "1", "intent": "save", "keeper_review_confirmed": "confirmed",
    }, follow_redirects=False)
    assert duplicate.status_code == 303 and duplicate.headers["location"] == final.headers["location"]
    assert len(client.app.state.knowledge_service.list_sources()) == 1


def test_campaign_backup_restores_drafts_and_trusted_dice_together(tmp_path: Path) -> None:
    path = tmp_path / "local-data" / "campaigns.sqlite"
    settings = Settings(db_url=f"sqlite:///{path.as_posix()}")
    with TestClient(create_app(settings)) as client:
        form = _partial(client)
        apply_standard_roll_to_form(form, client.app.state.investigator_rolls.for_draft(form["creation_request_id"]))
        assert client.post(ROOT + "/save", data=form).status_code == 200
        token = client.cookies.get(WRITER_COOKIE)
        engine = client.app.state.session_service.repository.session_factory.kw["bind"]
    engine.dispose()
    backup = create_campaign_backup(tmp_path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM investigator_workcopies")
        db.execute("DELETE FROM investigator_roll_keys")
    restore_campaign_backup(tmp_path, backup.path)
    with TestClient(create_app(settings)) as restarted:
        restarted.cookies.set(WRITER_COOKIE, token, path="/app")
        assert restarted.get(ROOT + "/" + form["character_workcopy_id"]).status_code == 200
        assert restarted.app.state.investigator_rolls.verify(form["creation_request_id"], form["standard_roll_receipt"])


@pytest.mark.parametrize("fields", [{"creation_request_id": "bad"}, {"creation_request_id": "a" * 32, "keeper_review_confirmed": "confirmed"}])
def test_content_schema_does_not_accept_confirmation_or_invalid_identity(fields: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        InvestigatorWorkCopy(fields=fields)
