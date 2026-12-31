from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
import zipfile
from uuid import uuid4
from xml.etree import ElementTree as ET

from pydantic import ValidationError

from coc_runner.application.character_sheet_upload import (
    CharacterSheetUploadIdentity,
    validate_character_sheet_upload,
)
from coc_runner.application.investigator_creation import (
    ManualInvestigatorCreationResult,
    ManualInvestigatorDraft,
    ManualInvestigatorPreview,
    ManualInvestigatorUpdateResult,
    build_manual_investigator_source,
    manual_investigator_creation_fingerprint,
    manual_investigator_draft_from_source,
)
from coc_runner.application.imported_character_review import (
    ImportedCharacterReviewDraft,
    build_reviewed_imported_character,
)
from coc_runner.application.template_card_import import (
    parse_character_sheet_xlsx_bytes,
    parse_coc7th_template_card_source,
)
from knowledge.ingest import KnowledgeIngestor
from knowledge.investigator_workbook import UnreadableInvestigator
from knowledge.retrieval import KnowledgeRetriever
from knowledge.schemas import (
    CharacterImportReview, CharacterSheetExtraction, CharacterSheetImportRequest,
    CharacterSheetImportResponse, FileIngestRequest, FileIngestResponse, KnowledgeSourceRegistration,
    KnowledgeSourceResponse, KnowledgeSourceState, KnowledgeSourceFormat, KnowledgeIngestStatus,
    KnowledgeSourceKind, RuleQueryRequest, RuleQueryResult, TextIngestRequest, TextIngestResponse,
)

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import LanguagePreference, VisibilityScope
from coc_runner.error_details import build_structured_error_detail
from coc_runner.infrastructure.knowledge_repositories import KnowledgeRepository


@dataclass(frozen=True)
class UploadedCharacterSheetImportResult:
    source: KnowledgeSourceState
    extraction: CharacterSheetExtraction
    review: CharacterImportReview
    identity: CharacterSheetUploadIdentity
    created: bool


def _import_questions(notes: list[str]) -> list[str]:
    over = [note.split(":") for note in notes if note.startswith("value_capped:") and note.endswith(":100")]
    questions = [
        text for note in notes
        if len(over) < 2 or not (note.startswith("value_capped:") and note.endswith(":100"))
        if (text := _import_question(note))
    ]
    if len(over) >= 2:
        written = "、".join(f"{name} {score}" for _, name, score, _ in over)
        questions.append(f"这些技能超过 100，先都按 100 算：{written}。")
    return questions


def _import_question(note: str) -> str | None:
    """What the reader could not use as written, said to the person holding the card."""
    kind, _, rest = note.partition(":")
    parts = rest.split(":")
    if kind == "value_capped" and len(parts) == 3:
        return f"{parts[0]}写着 {parts[1]}，最多 {parts[2]}，先按 {parts[2]} 算。"
    if kind == "skill_placeholder":
        return f"“{parts[0]}”加了点，但没写具体是什么，没有读进来。要用就在技能里补上。"
    if kind == "weapon_unread":
        return f"“{rest.partition('（')[0]}”这件武器读不懂（{rest.partition('（')[2]}。可以在“武器”里补上。"
    if kind == "weapon_effect" and len(parts) == 2:
        return f"“{parts[0]}”的{parts[1]}效果没有算进伤害，用到时由主持人决定。"
    if kind == "weapon_bonus_counted" and len(parts) == 2:
        return f"“{parts[0]}”的伤害加值已经算进去了：{parts[1]}。带了几件，写在“备用弹药”里。"
    if kind == "armor_unread":
        return f"护甲写的是“{rest}”，不是数字，先按 0 算。"
    if kind == "formula_without_cached":
        return "有几格是公式，还没算出数。请在 Excel 里打开、保存一次，再传上来。"
    if kind == "notes_cut":
        return "笔记太长，后面的没有读进来。"
    return None


class KnowledgeService:
    def __init__(
        self,
        repository: KnowledgeRepository,
        *,
        default_language: LanguagePreference = LanguagePreference.ZH_CN,
    ) -> None:
        self.repository = repository
        self.default_language = default_language
        self.ingestor = KnowledgeIngestor(storage=repository)

    def register_source(
        self,
        request: KnowledgeSourceRegistration,
    ) -> KnowledgeSourceResponse:
        source = self.ingestor.register_source(request)
        return KnowledgeSourceResponse(
            message=self._message("source_registered"),
            source=source,
        )

    def ingest_text(
        self,
        request: TextIngestRequest,
    ) -> TextIngestResponse:
        source = self._load_source(request.source_id)
        updated_source, persisted_chunks = self.ingestor.ingest_text(source, request.content)
        return TextIngestResponse(
            message=self._message("text_ingested"),
            source=updated_source,
            persisted_chunk_count=len(persisted_chunks),
        )

    def ingest_file(
        self,
        request: FileIngestRequest,
    ) -> FileIngestResponse:
        source = self._load_source(request.source_id)
        updated_source, persisted_chunks = self.ingestor.ingest_file(source)
        return FileIngestResponse(
            message=self._message("file_ingested"),
            source=updated_source,
            persisted_chunk_count=len(persisted_chunks),
        )

    def import_character_sheet(
        self,
        request: CharacterSheetImportRequest,
    ) -> CharacterSheetImportResponse:
        source = self._load_source(request.source_id)
        if (
            source.source_metadata.get("creation_origin") == "xlsx_file_upload"
            or source.character_sheet_revisions
        ):
            if source.character_sheet_extraction is None or source.character_sheet_review is None:
                raise ValueError("人物卡没读完整，请重新上传 XLSX。")
            return CharacterSheetImportResponse(
                message="人物卡读好了。要改就在检查页改，或者改好 XLSX 再传一次。",
                source=source,
                extraction=source.character_sheet_extraction,
                review=source.character_sheet_review,
            )
        if source.source_format == KnowledgeSourceFormat.XLSX:
            try:
                extraction = parse_coc7th_template_card_source(source)
                updated_source = source.model_copy(
                    update={"character_sheet_extraction": extraction}
                )
            except ValueError:
                updated_source, extraction = self.ingestor.prepare_character_sheet_import(source)
        else:
            updated_source, extraction = self.ingestor.prepare_character_sheet_import(source)
        review = self._build_character_import_review(extraction)
        updated_source = updated_source.model_copy(
            update={"character_sheet_review": review}
        )
        if not self.repository.save_source_if_unchanged(updated_source, expected_source=source):
            raise ConflictError("人物卡刚刚变了，请重新打开。")
        return CharacterSheetImportResponse(
            message=self._message("character_sheet_imported"),
            source=updated_source,
            extraction=extraction,
            review=review,
        )

    def import_uploaded_character_sheet(
        self,
        *,
        filename: str,
        workbook_bytes: bytes,
    ) -> UploadedCharacterSheetImportResult:
        identity = validate_character_sheet_upload(
            filename=filename,
            content=workbook_bytes,
        )
        source_id = f"uploaded-character-sheet-{identity.sha256}"
        source = KnowledgeSourceState(
            source_id=source_id,
            source_kind=KnowledgeSourceKind.CHARACTER_SHEET,
            source_format=KnowledgeSourceFormat.XLSX,
            document_identity=f"xlsx-upload-sha256:{identity.sha256}",
            source_title_zh=f"导入人物卡 · {identity.filename}",
            source_metadata={
                "card_category": "investigator",
                "creation_origin": "xlsx_file_upload",
                "creation_status": "keeper_review_pending",
                "source_workbook_filename": identity.filename,
                "upload_sha256": identity.sha256,
                "upload_size_bytes": str(identity.size_bytes),
                "archive_entry_count": str(identity.archive_entry_count),
                "expanded_size_bytes": str(identity.expanded_size_bytes),
                "raw_workbook_persisted": "false",
                "upload_processing": "bounded_memory_only",
                "template_reference": "COC七版规则空白卡.xlsx",
            },
            default_visibility=VisibilityScope.KP_ONLY,
            is_authoritative=False,
        )
        existing = self.repository.get_source(source_id)
        if existing is not None:
            return self._resolve_existing_uploaded_character_sheet(
                existing=existing,
                identity=identity,
            )

        parse_errors = (
            ET.ParseError,
            KeyError,
            OverflowError,
            ValidationError,
            ValueError,
            zipfile.BadZipFile,
        )
        try:
            extraction = parse_character_sheet_xlsx_bytes(source, workbook_bytes)
        except parse_errors as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="character_sheet_upload_parse_failed",
                    message=(
                        str(exc) if isinstance(exc, UnreadableInvestigator) else
                        "这不是能读的 CoC 七版人物卡。请用“COC七版规则空白卡.xlsx”填好再传。"
                    ),
                    scope="character_sheet_upload",
                    field_name="character_sheet_file",
                )
            ) from exc
        review = self._build_character_import_review(extraction)
        review = review.model_copy(update={"manual_review_required": True})
        now = datetime.now(timezone.utc)
        source = source.model_copy(
            update={
                "source_title_zh": f"{extraction.investigator_name} 人物卡",
                "source_metadata": {
                    **source.source_metadata,
                    "template_profile": extraction.template_profile or "generic_xlsx",
                    "keeper_review_required": "true",
                },
                "character_sheet_extraction": extraction,
                "character_sheet_review": review,
                "ingest_status": KnowledgeIngestStatus.INGESTED,
                "updated_at": now,
                "last_ingested_at": now,
            }
        )
        try:
            self.repository.create_source(source)
        except ValueError:
            existing = self.repository.get_source(source_id)
            if existing is None:
                raise
            return self._resolve_existing_uploaded_character_sheet(
                existing=existing,
                identity=identity,
            )
        return UploadedCharacterSheetImportResult(
            source=source,
            extraction=extraction,
            review=review,
            identity=identity,
            created=True,
        )

    def review_imported_character(
        self,
        source_id: str,
        draft: ImportedCharacterReviewDraft,
        *,
        expected_fingerprint: str,
    ) -> KnowledgeSourceState:
        existing = self._load_source(source_id)
        candidate = build_reviewed_imported_character(
            existing, draft, expected_fingerprint=expected_fingerprint,
        )
        if not self.repository.save_source_if_unchanged(candidate, expected_source=existing):
            raise ConflictError("人物卡刚刚变了，这次没有保存。请重新打开。")
        return candidate

    def create_manual_investigator(
        self,
        draft: ManualInvestigatorDraft,
    ) -> ManualInvestigatorCreationResult:
        candidate, preview = build_manual_investigator_source(draft)
        existing = self.repository.get_source(candidate.source_id)
        if existing is not None:
            return self._resolve_existing_manual_investigator(
                candidate=candidate,
                existing=existing,
                preview=preview,
            )
        try:
            self.repository.create_source(candidate)
        except ValueError:
            existing = self.repository.get_source(candidate.source_id)
            if existing is None:
                raise
            return self._resolve_existing_manual_investigator(
                candidate=candidate,
                existing=existing,
                preview=preview,
            )
        return ManualInvestigatorCreationResult(
            source=candidate,
            preview=preview,
            created=True,
        )

    def update_manual_investigator(
        self,
        source_id: str,
        draft: ManualInvestigatorDraft,
        *,
        expected_fingerprint: str,
    ) -> ManualInvestigatorUpdateResult:
        existing = self._load_source(source_id)
        manual_investigator_draft_from_source(existing)
        current_fingerprint = manual_investigator_creation_fingerprint(existing)
        if expected_fingerprint.strip().lower() != current_fingerprint:
            raise ConflictError(
                build_structured_error_detail(
                    code="manual_character_edit_stale",
                    message=(
                        "这张人物卡在别的页面改过了，这次没有保存。请重新打开编辑页再改。"
                    ),
                    scope="manual_investigator_edit",
                    source_id=source_id,
                    expected_fingerprint=expected_fingerprint,
                    current_fingerprint=current_fingerprint,
                )
            )
        candidate, preview = build_manual_investigator_source(draft)
        if candidate.source_id != source_id:
            raise ValueError(
                build_structured_error_detail(
                    code="manual_character_edit_source_mismatch",
                    message="这不是同一张人物卡，没有保存。请重新打开编辑页。",
                    scope="manual_investigator_edit",
                    source_id=source_id,
                    candidate_source_id=candidate.source_id,
                )
            )
        candidate_fingerprint = manual_investigator_creation_fingerprint(candidate)
        if candidate_fingerprint == current_fingerprint:
            return ManualInvestigatorUpdateResult(
                source=existing,
                preview=preview,
                previous_fingerprint=current_fingerprint,
                updated=False,
            )
        try:
            current_revision = int(
                existing.source_metadata.get("manual_revision") or "1"
            )
        except ValueError as exc:
            raise ValueError(
                build_structured_error_detail(
                    code="manual_character_edit_revision_invalid",
                    message="编辑页太旧了，没有保存。请重新打开编辑页。",
                    scope="manual_investigator_edit",
                    source_id=source_id,
                )
            ) from exc
        next_revision = str(current_revision + 1)
        candidate_extraction = candidate.character_sheet_extraction
        assert candidate_extraction is not None
        candidate_extraction = candidate_extraction.model_copy(
            update={
                "source_metadata": {
                    **candidate_extraction.source_metadata,
                    "manual_revision": next_revision,
                    "previous_creation_fingerprint": current_fingerprint,
                }
            }
        )
        candidate = candidate.model_copy(
            update={
                "source_metadata": {
                    **candidate.source_metadata,
                    "manual_revision": next_revision,
                    "previous_creation_fingerprint": current_fingerprint,
                },
                "character_sheet_extraction": candidate_extraction,
                "registered_at": existing.registered_at,
                "ingest_status": existing.ingest_status,
                "chunk_ids": list(existing.chunk_ids),
                "chunk_count": existing.chunk_count,
                "raw_text": existing.raw_text,
                "normalized_text": existing.normalized_text,
                "last_ingested_at": existing.last_ingested_at,
            }
        )
        if not self.repository.save_source_if_unchanged(
            candidate,
            expected_source=existing,
        ):
            raise ConflictError(
                build_structured_error_detail(
                    code="manual_character_edit_race",
                    message=(
                        "这张人物卡刚刚被改过，这次没有保存。请重新打开编辑页再改。"
                    ),
                    scope="manual_investigator_edit",
                    source_id=source_id,
                )
            )
        return ManualInvestigatorUpdateResult(
            source=candidate,
            preview=preview,
            previous_fingerprint=current_fingerprint,
            updated=True,
        )

    @staticmethod
    def _resolve_existing_manual_investigator(
        *,
        candidate: KnowledgeSourceState,
        existing: KnowledgeSourceState,
        preview: ManualInvestigatorPreview,
    ) -> ManualInvestigatorCreationResult:
        candidate_fingerprint = candidate.source_metadata.get("creation_fingerprint")
        existing_fingerprint = existing.source_metadata.get("creation_fingerprint")
        if (
            existing.source_metadata.get("creation_origin") == "manual_web_builder"
            and candidate_fingerprint
            and existing_fingerprint == candidate_fingerprint
        ):
            return ManualInvestigatorCreationResult(
                source=existing,
                preview=preview,
                created=False,
            )
        raise ConflictError(
            build_structured_error_detail(
                code="manual_character_creation_request_conflict",
                message=(
                    "这张人物卡已经用别的内容存过了。请回到创建页重新开始。"
                ),
                scope="manual_investigator_creation",
                source_id=candidate.source_id,
            )
        )

    @staticmethod
    def _resolve_existing_uploaded_character_sheet(
        *,
        existing: KnowledgeSourceState,
        identity: CharacterSheetUploadIdentity,
    ) -> UploadedCharacterSheetImportResult:
        extraction = existing.character_sheet_extraction
        review = existing.character_sheet_review
        if (
            existing.source_metadata.get("creation_origin") == "xlsx_file_upload"
            and existing.source_metadata.get("upload_sha256") == identity.sha256
            and extraction is not None
            and review is not None
        ):
            return UploadedCharacterSheetImportResult(
                source=existing,
                extraction=extraction,
                review=review,
                identity=identity,
                created=False,
            )
        raise ConflictError(
            build_structured_error_detail(
                code="character_sheet_upload_identity_conflict",
                message="这个文件已经传过了，原来的资料没有动。",
                scope="character_sheet_upload",
                source_id=existing.source_id,
            )
        )

    def get_source(self, source_id: str) -> KnowledgeSourceState:
        return self._load_source(source_id)

    def delete_source(self, source_id: str) -> None:
        """Games keep their own copy of a card, so nothing at the table changes."""
        if not self.repository.delete_source(source_id):
            raise LookupError(self._message("source_not_found", source_id=source_id))

    def list_sources(self) -> list[KnowledgeSourceState]:
        return self.repository.list_sources()

    def query_rules(
        self,
        request: RuleQueryRequest,
    ) -> RuleQueryResult:
        persisted_chunks = self.repository.list_chunks()
        retriever = KnowledgeRetriever(persisted_chunks)
        result = retriever.query_rules(
            request.query_text,
            viewer_role=request.viewer_role,
            viewer_id=request.viewer_id,
            minimum_priority=request.minimum_priority,
            deterministic_resolution_required=request.deterministic_resolution_required,
        )
        result.structured_payload = {
            **result.structured_payload,
            "persisted_source_count": len(
                {chunk.source_id for chunk in persisted_chunks}
            ),
        }
        return result

    def save_note(
        self, *, title: str, kind: KnowledgeSourceKind, text: str, source_id: str | None = None,
    ) -> KnowledgeSourceState:
        """Add a keeper-written note, or replace the text of an existing one."""
        title, text = title.strip(), text.strip()
        if kind == KnowledgeSourceKind.CHARACTER_SHEET or not title or not text:
            raise ValueError("请填写标题和内容。")
        if len(title) > 120 or len(text) > 20_000:
            raise ValueError("标题最多 120 字，内容最多 20000 字。太长就拆成几条。")
        if source_id is None:
            source_id = f"note-{uuid4().hex}"
            source = self.ingestor.register_source(KnowledgeSourceRegistration(
                source_id=source_id, document_identity=source_id, source_kind=kind,
                source_title_zh=title, default_visibility=VisibilityScope.KP_ONLY, is_authoritative=False,
            ))
        else:
            source = self._load_source(source_id)
            if source.source_kind == KnowledgeSourceKind.CHARACTER_SHEET:
                raise ValueError("人物卡请在人物卡页面修改。")
            source = source.model_copy(update={"source_title_zh": title, "source_kind": kind})
        saved, _ = self.ingestor.ingest_text(source, text)
        return saved

    def _notes(self) -> list[KnowledgeSourceState]:
        return [source for source in self.list_sources()
                if source.source_kind != KnowledgeSourceKind.CHARACTER_SHEET and source.raw_text]

    def count_notes(self) -> int:
        return len(self._notes())

    def search_notes(self, query: str, *, limit: int = 8) -> list[tuple[KnowledgeSourceState, str]]:
        """Find the paragraphs that share the most wording with a question."""
        def terms(value: str) -> set[str]:
            found: set[str] = set()
            for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", value.lower()):
                found.update({word} if word.isascii() or len(word) == 1
                             else {word[i:i + 2] for i in range(len(word) - 1)})
            return found

        wanted = terms(query)
        matches: list[tuple[int, KnowledgeSourceState, str]] = []
        for source in self._notes():
            in_title = len(wanted & terms(source.source_title_zh or ""))
            for paragraph in filter(None, (line.strip() for line in (source.raw_text or "").splitlines())):
                score = 2 * len(wanted & terms(paragraph)) + in_title
                if score:
                    matches.append((score, source, paragraph))
        matches.sort(key=lambda match: -match[0])
        return [(source, paragraph) for _, source, paragraph in matches[:limit]]

    def _load_source(self, source_id: str) -> KnowledgeSourceState:
        source = self.repository.get_source(source_id)
        if source is None:
            raise LookupError(self._message("source_not_found", source_id=source_id))
        return source

    def _build_character_import_review(
        self,
        extraction: CharacterSheetExtraction,
    ) -> CharacterImportReview:
        ambiguous_fields = list(extraction.ambiguous_fields)
        warnings = _import_questions(ambiguous_fields)
        return CharacterImportReview(
            template_profile_used=extraction.template_profile,
            reliably_extracted_fields=self._collect_reliably_extracted_fields(extraction),
            ambiguous_fields=ambiguous_fields,
            manual_review_required=bool(
                extraction.template_profile is not None or ambiguous_fields or warnings
            ),
            warnings=warnings,
        )

    @staticmethod
    def _collect_reliably_extracted_fields(
        extraction: CharacterSheetExtraction,
    ) -> list[str]:
        reliable_fields: list[str] = []
        for field_name in (
            "investigator_name",
            "player_name",
            "occupation",
            "occupation_sequence_id",
            "era",
            "age",
            "sex",
            "residence",
            "hometown",
        ):
            value = getattr(extraction, field_name)
            if value not in {None, ""}:
                reliable_fields.append(field_name)
        for field_name in (
            "core_stats",
            "derived_stats",
            "skills",
            "weapons",
            "melee_weapons",
            "starting_inventory",
            "background_traits",
            "secrets",
            "campaign_notes",
        ):
            value = getattr(extraction, field_name)
            if value:
                reliable_fields.append(field_name)
        return reliable_fields

    def _message(self, key: str, **values: object) -> str:
        zh_messages = {
            "source_registered": "知识源已注册",
            "text_ingested": "文本知识已入库",
            "file_ingested": "文件知识已入库",
            "character_sheet_imported": "角色卡已导入",
            "source_not_found": "没有找到这份资料",
            "scenario_card_root_not_found": "未找到 scenario 母文件夹 {scenario_root_path}",
            "scenario_card_root_not_directory": "scenario_root_path {scenario_root_path} 不是可扫描的目录",
            "scenario_card_sources_registered": "已按 scenario 目录完成角色卡资料扫描：{registered_count} 条已登记，{skipped_count} 条跳过，{failed_count} 条失败。",
            "scenario_card_source_already_registered": "知识源已存在，不会自动同步或覆盖已登记 source。",
            "scenario_card_template_not_supported": "文件 {file_name} 不是受支持的固定模板卡家族，不会登记。",
        }
        en_messages = {
            "source_registered": "Knowledge source registered",
            "text_ingested": "Knowledge text ingested",
            "file_ingested": "Knowledge file ingested",
            "character_sheet_imported": "Character sheet imported",
            "source_not_found": "Knowledge source {source_id} was not found",
            "scenario_card_root_not_found": "Scenario root {scenario_root_path} was not found",
            "scenario_card_root_not_directory": "scenario_root_path {scenario_root_path} is not a directory",
            "scenario_card_sources_registered": "Scenario card scan completed: {registered_count} registered, {skipped_count} skipped, {failed_count} failed.",
            "scenario_card_source_already_registered": "Knowledge source already exists; this scan does not auto-sync or overwrite existing sources.",
            "scenario_card_template_not_supported": "File {file_name} is not a supported fixed template-card family and was not registered.",
        }
        catalog = (
            zh_messages
            if self.default_language == LanguagePreference.ZH_CN
            else en_messages
        )
        return catalog[key].format(**values)
