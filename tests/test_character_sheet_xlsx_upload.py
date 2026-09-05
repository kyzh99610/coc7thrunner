from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import re
from threading import Barrier
from urllib.parse import urlsplit
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from coc_runner.application.character_sheet_upload import (
    MAX_CHARACTER_SHEET_ARCHIVE_ENTRIES,
    MAX_CHARACTER_SHEET_ENTRY_BYTES,
)
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.main import create_app
from knowledge.schemas import CharacterSheetImportRequest, KnowledgeSourceState
from knowledge.ingest import KnowledgeIngestor, XlsxCellSnapshot, XlsxSheetSnapshot


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_ROOT = REPOSITORY_ROOT / "coc7th rules and templates"
BLANK_CARD_PATH = REFERENCE_ROOT / "COC七版规则空白卡.xlsx"
SAMPLE_CARD_PATH = REFERENCE_ROOT / "sample templates" / "Bruce vain.xlsx"
XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
GENERIC_CARD_PATH = REPOSITORY_ROOT / "tests/fixtures/knowledge/character_sheet_sample.xlsx"


def _upload(
    client: TestClient,
    *,
    filename: str = "Bruce vain.xlsx",
    content: bytes | None = None,
    content_type: str = XLSX_CONTENT_TYPE,
    follow_redirects: bool = False,
) -> httpx.Response:
    return client.post(
        "/app/knowledge/import-character-sheet-file",
        files={
            "character_sheet_file": (
                filename,
                content if content is not None else SAMPLE_CARD_PATH.read_bytes(),
                content_type,
            )
        },
        follow_redirects=follow_redirects,
    )


def _source_id_from_redirect(response: httpx.Response) -> str:
    return urlsplit(response.headers["location"]).path.rsplit("/", maxsplit=1)[-1]


def _unsafe_xlsx_bytes() -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", "<Types />")
        workbook.writestr("xl/workbook.xml", "<workbook />")
        workbook.writestr("xl/_rels/workbook.xml.rels", "<Relationships />")
        workbook.writestr("../escaped.txt", "unsafe")
    return output.getvalue()


def test_knowledge_page_exposes_direct_local_xlsx_import_without_path_entry(
    client: TestClient,
) -> None:
    response = client.get("/app/knowledge")

    assert response.status_code == 200
    assert "直接导入本地人物卡" in response.text
    assert "COC七版规则空白卡.xlsx" in response.text
    assert 'enctype="multipart/form-data"' in response.text
    assert 'name="character_sheet_file"' in response.text
    assert 'accept=".xlsx,' in response.text
    assert "不需要登记路径或打开 PowerShell" in response.text
    assert "请保留原始工作簿以便后续修改" in response.text


def test_valid_xlsx_upload_persists_only_structured_reviewable_character_sheet(
    client: TestClient,
) -> None:
    response = _upload(client)

    assert response.status_code == 303, response.text
    assert "upload_result=created" in response.headers["location"]
    source_id = _source_id_from_redirect(response)
    source = client.app.state.knowledge_service.get_source(source_id)
    extraction = source.character_sheet_extraction
    review = source.character_sheet_review

    assert source.source_path is None
    assert source.raw_text is None
    assert source.normalized_text is None
    assert source.is_authoritative is False
    assert source.default_visibility.value == "kp_only"
    assert source.source_metadata["creation_origin"] == "xlsx_file_upload"
    assert source.source_metadata["source_workbook_filename"] == "Bruce vain.xlsx"
    assert source.source_metadata["raw_workbook_persisted"] == "false"
    assert source.source_metadata["upload_processing"] == "bounded_memory_only"
    assert len(source.source_metadata["upload_sha256"]) == 64
    assert extraction is not None
    assert extraction.investigator_name == "布鲁斯·维恩"
    assert extraction.field_provenance["investigator_name"].source_workbook == (
        "Bruce vain.xlsx"
    )
    assert extraction.derived_stats["luck"] == 80
    assert review is not None
    assert review.manual_review_required is True
    assert any("Keeper 必须在建局前复核" in warning for warning in review.warnings)

    detail = client.get(response.headers["location"])
    assert detail.status_code == 200
    assert "只保存结构化提取，原始工作簿未落盘" in detail.text
    assert "本地 XLSX 直接上传" in detail.text
    assert "raw_workbook_persisted=false" in detail.text
    assert "待 Keeper 人工复核" in detail.text
    assert extraction.secrets not in detail.text
    assert extraction.campaign_notes not in detail.text
    assert client.app.state.session_service.list_sessions() == []


def test_uploaded_character_sheet_survives_restart_without_original_workbook(
    client: TestClient,
) -> None:
    response = _upload(client)
    source_id = _source_id_from_redirect(response)
    db_url = str(client.app.state.settings.db_url)

    with TestClient(create_app(Settings(db_url=db_url))) as restarted:
        source = restarted.app.state.knowledge_service.get_source(source_id)
        detail = restarted.get(f"/app/knowledge/{source_id}")

    assert source.source_path is None
    assert source.character_sheet_extraction is not None
    assert source.character_sheet_extraction.investigator_name == "布鲁斯·维恩"
    assert detail.status_code == 200
    assert "人物卡已就绪" in detail.text
    assert "原始工作簿保存：否" in detail.text


def test_long_upload_identity_can_wrap_inside_metadata_lists(client: TestClient) -> None:
    response = _upload(client, content=GENERIC_CARD_PATH.read_bytes())
    detail = client.get(response.headers["location"])
    metadata_rules = " ".join(re.findall(r"\.meta-list\s*\{([^}]+)\}", detail.text))

    assert "min-width: 0" in metadata_rules
    assert "overflow-wrap: anywhere" in metadata_rules
    assert _source_id_from_redirect(response) in detail.text


def test_duplicate_upload_is_idempotent_and_does_not_create_second_source(
    client: TestClient,
) -> None:
    first = _upload(client)
    second = _upload(client, filename="same-content-different-name.xlsx")

    assert first.status_code == 303
    assert second.status_code == 303
    assert _source_id_from_redirect(second) == _source_id_from_redirect(first)
    assert "upload_result=existing" in second.headers["location"]
    sources = client.app.state.knowledge_service.list_sources()
    assert len(sources) == 1
    assert sources[0].source_metadata["source_workbook_filename"] == "Bruce vain.xlsx"


def test_blank_template_and_invalid_workbooks_fail_without_partial_source(
    client: TestClient,
) -> None:
    for filename, content, expected_code in (
        (
            "COC七版规则空白卡.xlsx",
            BLANK_CARD_PATH.read_bytes(),
            "character_sheet_upload_parse_failed",
        ),
        (
            "not-a-workbook.xlsx",
            b"not a zip archive",
            "character_sheet_upload_invalid_workbook",
        ),
        (
            "unsafe.xlsx",
            _unsafe_xlsx_bytes(),
            "character_sheet_upload_unsafe_archive",
        ),
    ):
        response = _upload(
            client,
            filename=filename,
            content=content,
            follow_redirects=True,
        )

        assert response.status_code == 400
        assert expected_code in response.text
        assert "直接导入本地人物卡" in response.text
        assert "人物卡未导入" in response.text
        assert response.text.index("人物卡未导入") < response.text.index(
            'id="knowledge-character-sheet-upload"'
        ) < response.text.index('id="knowledge-case-file-header"')
        assert client.app.state.knowledge_service.list_sources() == []


def test_upload_rejects_wrong_extension_type_size_duplicate_part_and_path_filename(
    client: TestClient,
) -> None:
    workbook_bytes = SAMPLE_CARD_PATH.read_bytes()
    cases = (
        (
            {"character_sheet_file": ("card.xls", workbook_bytes, XLSX_CONTENT_TYPE)},
            "character_sheet_upload_invalid_extension",
        ),
        (
            {"character_sheet_file": ("card.xlsx", workbook_bytes, "text/plain")},
            "character_sheet_upload_invalid_file_type",
        ),
        (
            {"character_sheet_file": ("../card.xlsx", workbook_bytes, XLSX_CONTENT_TYPE)},
            "character_sheet_upload_invalid_filename",
        ),
        (
            {
                "character_sheet_file": (
                    "large.xlsx",
                    b"x" * (4 * 1024 * 1024 + 1),
                    XLSX_CONTENT_TYPE,
                )
            },
            "character_sheet_upload_too_large",
        ),
    )
    for files, expected_code in cases:
        response = client.post(
            "/app/knowledge/import-character-sheet-file",
            files=files,
        )
        assert response.status_code == 400
        assert expected_code in response.text
        assert client.app.state.knowledge_service.list_sources() == []

    duplicate = client.post(
        "/app/knowledge/import-character-sheet-file",
        files=[
            (
                "character_sheet_file",
                ("first.xlsx", workbook_bytes, XLSX_CONTENT_TYPE),
            ),
            (
                "character_sheet_file",
                ("second.xlsx", workbook_bytes, XLSX_CONTENT_TYPE),
            ),
        ],
    )
    assert duplicate.status_code == 400
    assert "character_sheet_upload_missing" in duplicate.text
    assert client.app.state.knowledge_service.list_sources() == []


def test_uploaded_filename_is_escaped_and_private_fields_stay_out_of_setup_and_peer_view(
    client: TestClient,
) -> None:
    malicious_filename = "<img src=x onerror=alert(1)>.xlsx"
    response = _upload(client, filename=malicious_filename)
    source_id = _source_id_from_redirect(response)
    source = client.app.state.knowledge_service.get_source(source_id)
    extraction = source.character_sheet_extraction
    assert extraction is not None

    detail = client.get(response.headers["location"])
    setup = client.get(
        "/app/setup",
        params={"investigator_1_source_id": source_id},
    )

    assert malicious_filename not in detail.text
    assert "&lt;img src=x onerror=alert(1)&gt;.xlsx" in detail.text
    assert extraction.secrets not in detail.text
    assert extraction.secrets not in setup.text
    assert extraction.campaign_notes not in setup.text
    assert f'value="{source_id}" selected' in setup.text
    assert "待人工复核" in setup.text

    created = client.post(
        "/app/setup",
        data={
            "keeper_name": "人物卡上传 KP",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_source_id": source_id,
            "investigator_2_name": "同行调查员",
            "investigator_2_profile": "field_medic",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303, created.text
    session_id = created.headers["location"].rsplit("/", maxsplit=1)[-1]
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    imported_state = snapshot["character_states"]["investigator-1"]
    assert imported_state["import_review_pending"] is True
    assert imported_state["import_manual_review_required"] is True

    peer = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert peer.status_code == 200
    assert extraction.secrets not in peer.text
    assert extraction.campaign_notes not in peer.text


def _rewrite_zip(entries: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _generic_entries() -> dict[str, bytes]:
    with zipfile.ZipFile(GENERIC_CARD_PATH) as archive:
        return {entry.filename: archive.read(entry) for entry in archive.infolist()}


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_upload_rejects_xml_entities_before_extraction(
    client: TestClient, encoding: str,
) -> None:
    entries = _generic_entries()
    entries["xl/workbook.xml"] = (
        f'<?xml version="1.0" encoding="{encoding}"?>'
        '<!DOCTYPE workbook [<!ENTITY secret "PRIVATE-ENTITY-MARKER">]>'
        '<workbook>&secret;</workbook>'
    ).encode(encoding)
    response = _upload(client, content=_rewrite_zip(entries))
    assert response.status_code == 400
    assert "character_sheet_upload_unsafe_xml" in response.text
    assert "PRIVATE-ENTITY-MARKER" not in response.text
    assert client.app.state.knowledge_service.list_sources() == []


@pytest.mark.parametrize("has_doctype", [False, True])
def test_referenced_worksheet_content_is_validated_regardless_of_extension(
    client: TestClient, has_doctype: bool,
) -> None:
    entries = _generic_entries()
    worksheet = entries.pop("xl/worksheets/sheet1.xml")
    if has_doctype:
        worksheet = (
            b'<!DOCTYPE worksheet [<!ENTITY harmless "test">]>'
            + worksheet.split(b"?>", maxsplit=1)[-1]
        )
    entries["xl/worksheets/sheet1.bin"] = worksheet
    entries["xl/_rels/workbook.xml.rels"] = entries[
        "xl/_rels/workbook.xml.rels"
    ].replace(b"sheet1.xml", b"sheet1.bin")

    response = _upload(client, content=_rewrite_zip(entries))

    assert response.status_code == (400 if has_doctype else 303)
    if has_doctype:
        assert "character_sheet_upload_unsafe_xml" in response.text
        assert client.app.state.knowledge_service.list_sources() == []


@pytest.mark.parametrize("reference", ["ZZZZZZZZ1", "A999999999999"])
def test_integrated_template_snapshot_rejects_invalid_cell_reference(
    client: TestClient, reference: str,
) -> None:
    with zipfile.ZipFile(SAMPLE_CARD_PATH) as workbook:
        entries = {entry.filename: workbook.read(entry) for entry in workbook.infolist()}
        worksheet_path = KnowledgeIngestor._read_xlsx_sheet_paths(workbook)[
            KnowledgeIngestor.INTEGRATED_CHARACTER_MAIN_SHEET
        ]
    entries[worksheet_path] = entries[worksheet_path].replace(
        b"</sheetData>",
        f'<row r="999"><c r="{reference}"><v>1</v></c></row></sheetData>'.encode(),
    )
    response = _upload(client, content=_rewrite_zip(entries))

    assert response.status_code == 400
    assert "character_sheet_upload_parse_failed" in response.text
    assert client.app.state.knowledge_service.list_sources() == []


def test_sparse_occupation_helpers_visit_only_existing_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sheet = XlsxSheetSnapshot(
        name="sparse", cells={"A1048576": XlsxCellSnapshot(value="1")},
        merged_ranges=[],
    )
    visited: list[str] = []

    def value_at(_sheet: XlsxSheetSnapshot, cell: str) -> str | None:
        visited.append(cell)
        assert len(visited) <= 4
        return None

    monkeypatch.setattr(KnowledgeIngestor, "_sheet_optional_text", value_at)
    assert KnowledgeIngestor._find_integrated_occupation_reference(
        sheet, occupation_name="test", occupation_sequence_id=None,
    ) == (None, None)
    assert KnowledgeIngestor._extract_integrated_occupation_skill_expectations(
        sheet, occupation_column="B",
    ) == []
    assert visited == ["A1048576", "B1048576", "A1048576", "B1048576"]


def test_archive_limits_apply_to_compressed_contents_and_entry_count(
    client: TestClient,
) -> None:
    entries = _generic_entries()
    entries["xl/oversized.xml"] = b"x" * (MAX_CHARACTER_SHEET_ENTRY_BYTES + 1)
    oversized = _upload(client, content=_rewrite_zip(entries))
    assert oversized.status_code == 400
    assert "character_sheet_upload_entry_too_large" in oversized.text

    entries = _generic_entries()
    entries.update({f"padding/{index}": b"" for index in range(MAX_CHARACTER_SHEET_ARCHIVE_ENTRIES)})
    too_many = _upload(client, content=_rewrite_zip(entries))
    assert too_many.status_code == 400
    assert "character_sheet_upload_too_many_entries" in too_many.text
    assert client.app.state.knowledge_service.list_sources() == []


def test_duplicate_archive_members_fail_closed(client: TestClient) -> None:
    buffer = BytesIO(_rewrite_zip(_generic_entries()))
    with zipfile.ZipFile(buffer, "a") as archive:
        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr("xl/workbook.xml", b"<workbook />")
    response = _upload(client, content=buffer.getvalue())
    assert response.status_code == 400
    assert "character_sheet_upload_unsafe_archive" in response.text
    assert client.app.state.knowledge_service.list_sources() == []


@pytest.mark.parametrize("reference", ["ZZZZZZZZ1", "XFE1", "A1048577"])
def test_invalid_cell_reference_does_not_allocate_unbounded_rows(
    client: TestClient, reference: str,
) -> None:
    entries = _generic_entries()
    entries["xl/worksheets/sheet1.xml"] = entries["xl/worksheets/sheet1.xml"].replace(
        b'r="A1"', f'r="{reference}"'.encode()
    )
    response = _upload(client, content=_rewrite_zip(entries))
    assert response.status_code == 400
    assert "character_sheet_upload_parse_failed" in response.text
    assert client.app.state.knowledge_service.list_sources() == []


def test_valid_sparse_rows_remain_readable_and_formula_cache_is_not_executed(
    client: TestClient,
) -> None:
    entries = _generic_entries()
    entries["xl/worksheets/sheet1.xml"] = entries["xl/worksheets/sheet1.xml"].replace(
        b'r="A', b'r="XFD'
    )
    # Keep the field/value columns unchanged; an unrelated sparse cell stays bounded.
    entries["xl/worksheets/sheet1.xml"] = entries["xl/worksheets/sheet1.xml"].replace(
        b"</sheetData>",
        b'<row r="100"><c r="XFD100"><f>HYPERLINK("https://invalid.example")</f><v>0</v></c></row></sheetData>',
    )
    response = _upload(client, content=_rewrite_zip(entries))
    assert response.status_code == 303, response.text
    source = client.app.state.knowledge_service.get_source(_source_id_from_redirect(response))
    assert source.character_sheet_extraction.investigator_name == "许明"
    assert "invalid.example" not in source.model_dump_json()


def test_reimport_uploaded_source_uses_saved_extraction_without_path_read(
    client: TestClient,
) -> None:
    first = _upload(client)
    source_id = _source_id_from_redirect(first)
    service = client.app.state.knowledge_service
    before = service.get_source(source_id)
    result = service.import_character_sheet(CharacterSheetImportRequest(source_id=source_id))
    assert result.source == before
    assert service.get_source(source_id) == before


def test_concurrent_identical_uploads_create_exactly_one_complete_source(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = client.app.state.knowledge_service
    original_create = service.repository.create_source
    rendezvous = Barrier(2)

    def synchronized_create(source: KnowledgeSourceState) -> None:
        rendezvous.wait(timeout=10)
        original_create(source)

    monkeypatch.setattr(service.repository, "create_source", synchronized_create)
    content = SAMPLE_CARD_PATH.read_bytes()
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                service.import_uploaded_character_sheet,
                filename="card.xlsx",
                workbook_bytes=content,
            )
            for _ in range(2)
        ]
        results = [future.result(timeout=20) for future in futures]
    assert sorted(result.created for result in results) == [False, True]
    assert results[0].source == results[1].source
    assert len(service.list_sources()) == 1
    assert results[0].review.manual_review_required is True


def test_upload_does_not_overwrite_conflicting_registered_identity(
    client: TestClient,
) -> None:
    first = _upload(client)
    service = client.app.state.knowledge_service
    source = service.get_source(_source_id_from_redirect(first))
    other = source.model_copy(update={"source_metadata": {"creation_origin": "other"}})
    service.repository.save_source(other)
    with pytest.raises(ConflictError):
        service.import_uploaded_character_sheet(filename="card.xlsx", workbook_bytes=SAMPLE_CARD_PATH.read_bytes())
    assert service.get_source(source.source_id) == other


def test_bad_upload_transaction_leaves_no_partial_source(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = client.app.state.knowledge_service
    original_create = service.repository.create_source

    def invalid_record(source: KnowledgeSourceState) -> None:
        original_create(source.model_copy(update={"document_identity": None}))

    monkeypatch.setattr(service.repository, "create_source", invalid_record)
    with pytest.raises(IntegrityError):
        service.import_uploaded_character_sheet(filename="card.xlsx", workbook_bytes=SAMPLE_CARD_PATH.read_bytes())
    assert service.list_sources() == []


def test_upload_requires_same_origin_and_local_capability(client: TestClient) -> None:
    origin = "http://127.0.0.1:8765"
    with TestClient(client.app, base_url=origin, client=("127.0.0.1", 41000)) as network:
        assert _upload(network).status_code == 403
        assert network.get("/app/knowledge").status_code == 200
        denied = network.post(
            "/app/knowledge/import-character-sheet-file",
            files={"character_sheet_file": ("card.xlsx", SAMPLE_CARD_PATH.read_bytes(), XLSX_CONTENT_TYPE)},
            headers={"Origin": "http://untrusted.invalid"},
        )
        assert denied.status_code == 403
        assert client.app.state.knowledge_service.list_sources() == []
        accepted = network.post(
            "/app/knowledge/import-character-sheet-file",
            files={"character_sheet_file": ("card.xlsx", SAMPLE_CARD_PATH.read_bytes(), XLSX_CONTENT_TYPE)},
            headers={"Origin": origin},
            follow_redirects=False,
        )
        assert accepted.status_code == 303
