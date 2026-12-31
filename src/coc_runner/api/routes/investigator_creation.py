"""Making an investigator, and changing one that is already saved."""
from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.character_form import (
    apply_age_adjustment, apply_preset, clear_skill_rows, correct_skill_bases, default_form_values, draft_from_form,
    form_values_from_source, normalize_form_values, skill_grid_rows, undo_age_adjustment,
)
from coc_runner.api.dependencies import get_knowledge_service
from coc_runner.api.routes.web_app import (
    _exception_status_code, _render_app_knowledge_detail_from_service, _render_sidebar,
)
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, writer_token
from coc_runner.api.web_character_editor import render_character_editor
from coc_runner.api.web_character_rolls import (
    apply_initial_luck_to_form, apply_point_buy_to_form, apply_standard_roll_to_form, validate_initial_luck_form,
)
from coc_runner.api.web_forms import normalize_form_text, read_form_payload
from coc_runner.api.web_problems import explain
from coc_runner.application.investigator_creation import (
    manual_investigator_creation_fingerprint, manual_investigator_draft_from_source, manual_investigator_source_id,
)
from coc_runner.application.investigator_rolls import InvestigatorRollService
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.domain.errors import ConflictError


router = APIRouter()
_REFUSED = (ValidationError, LookupError, PermissionError, ConflictError, ValueError)


def editor(values: Mapping[str, str] | None = None, *, problem: str = "", refused: bool = False, notice: str = "",
           source_id: str | None = None, expected_fingerprint: str = "", status_code: int = 200) -> HTMLResponse:
    return render_character_editor(
        values, problem=problem, refused=refused, notice=notice, source_id=source_id,
        expected_fingerprint=expected_fingerprint, status_code=status_code,
        sidebar_html=_render_sidebar(active_section="knowledge"))


def _message(exc: BaseException) -> str:
    said = explain(exc)
    return str(said.get("message") or "") if isinstance(said, dict) else said


def _edit_table(intent: str, values: dict[str, str]) -> bool:
    """The changes both pages know that concern nothing but the form itself."""
    if intent == "recount":
        if not values["keeper_skill_rule_override_reason"].strip():
            correct_skill_bases(values, only_derived=True)
        return True
    if intent == "add_skill_rows":
        values["skill_grid_row_count"] = str(min(60, len(skill_grid_rows(values)) + 3))
        return True
    if intent == "correct_skill_bases":
        correct_skill_bases(values)
        return True
    return False


def _arrange(intent: str, values: dict[str, str], rolls: InvestigatorRollService) -> str | None:
    """Dice, points, age and starting points. Returns what to say, or nothing when the intent is another."""
    request_id = values["creation_request_id"]
    if intent.startswith("use_preset:"):
        apply_preset(values, intent.removeprefix("use_preset:"))
        return f"换成了{values['occupation']}。"
    if intent == "use_manual_attributes":
        if values.get("age_adjustment_applied") == "confirmed":
            raise ValueError("请先撤销年龄调整。")
        for key in ("standard_roll_receipt", "luck_roll_receipt", "point_buy_allocation",
                    "point_buy_minimum_exception_reason", "point_buy_current_values_reason"):
            values[key] = ""
        return "改成自己填了，数值没有变。"
    if intent == "roll_initial_luck":
        validate_initial_luck_form(values)
        apply_initial_luck_to_form(values, rolls.luck_for_draft(request_id))
        return f"幸运掷出 {values['starting_luck']}。"
    if intent == "roll_standard_attributes":
        if values.get("roll_replace_confirmed") != "confirmed":
            raise ValueError("掷骰会换掉现在的属性和加点，请再确认一次。")
        if values.get("age_adjustment_applied") == "confirmed":
            raise ValueError("请先撤销年龄调整，再掷属性。")
        apply_standard_roll_to_form(values, rolls.for_draft(request_id))
        clear_skill_rows(values)
        return "属性和幸运掷好了。下一步按年龄调整，再分技能点。"
    if values.get("standard_roll_receipt"):
        rolls.verify(request_id, values["standard_roll_receipt"])
    if values.get("luck_roll_receipt"):
        rolls.verify_luck(request_id, values["luck_roll_receipt"])
    if intent == "prepare_point_buy":
        apply_point_buy_to_form(values, verified_luck_receipt=(
            rolls.luck_for_draft(request_id) if values.get("standard_roll_receipt") else None))
        clear_skill_rows(values)
        return "属性买好了。下一步按年龄调整，再分技能点。"
    if intent == "apply_age_adjustment":
        own_dice = any(values.get(key) for key in (
            "standard_roll_receipt", "point_buy_allocation", "luck_roll_receipt", "external_luck_reference"))
        return apply_age_adjustment(values, roll=rolls.age_dice(request_id) if own_dice else None)
    if intent == "undo_age_adjustment":
        return undo_age_adjustment(values)
    return None


@router.get("/app/investigators/new", response_class=HTMLResponse)
def new_character(request: Request, preset: str | None = None) -> Response:
    return ensure_writer_cookie(request, editor(
        default_form_values(preset_id=normalize_form_text(preset) or "field_investigator")))


def _check_draft(request: Request, values: Mapping[str, str], knowledge: KnowledgeService) -> None:
    """The draft behind this page must still be the one that was opened."""
    if values.get("character_workcopy_revision") in {None, "", "0"}:
        return
    try:
        saved = request.app.state.investigator_workcopy_service.get(
            writer_token(request), values.get("character_workcopy_id", ""))
    except (LookupError, PermissionError) as exc:
        try:
            # Pressed twice: the first press saved the card and cleared the draft away.
            knowledge.get_source(manual_investigator_source_id(values["creation_request_id"]))
        except (LookupError, ValueError):
            raise ValueError("找不到这份草稿，可能已经删掉了。") from exc
        return
    if (str(saved.revision) != values["character_workcopy_revision"]
            or saved.content.fields["creation_request_id"] != values["creation_request_id"]):
        raise ConflictError("这份草稿在另一个窗口里改过了，这里没有保存。请复制要留的字，再从草稿里重新打开。")


@router.post("/app/investigators/new", response_class=HTMLResponse)
async def make_character(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    form = await read_form_payload(request)
    values = normalize_form_values(form)
    intent = normalize_form_text(form.get("intent")) or "recount"
    if _edit_table(intent, values):
        return editor(values)
    rolls: InvestigatorRollService = request.app.state.investigator_rolls
    try:
        _check_draft(request, values, knowledge)
        notice = _arrange(intent, values, rolls)
        if notice is not None:
            return editor(values, notice=notice)
        if intent != "save":
            raise ValueError("没有这个操作，人物卡没有保存。")
        draft = draft_from_form(values)
        if (draft.standard_roll_receipt or draft.point_buy_allocation or draft.luck_roll_receipt) and (
                values.get("age_adjustment_applied") != "confirmed"):
            raise ValueError("还没按年龄调整属性。")
        saved = knowledge.create_manual_investigator(draft)
    except _REFUSED as exc:
        return editor(values, problem=_message(exc), refused=intent == "save" and not isinstance(exc, ConflictError),
                      status_code=_exception_status_code(exc))
    try:
        # The finished card takes the draft's place.
        request.app.state.investigator_workcopy_service.delete(
            writer_token(request), values.get("character_workcopy_id", ""))
    except (LookupError, PermissionError):
        pass
    return RedirectResponse(f"/app/knowledge/{quote(saved.source.source_id)}", status_code=303)


@router.get("/app/knowledge/{source_id}/edit-investigator", response_class=HTMLResponse)
def edit_character(source_id: str, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> HTMLResponse:
    try:
        values, fingerprint, _ = form_values_from_source(knowledge.get_source(source_id))
    except (ValidationError, LookupError, ValueError) as exc:
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge, source_id=source_id, detail=explain(exc), status_code=_exception_status_code(exc))
    return editor(values, source_id=source_id, expected_fingerprint=fingerprint)


@router.post("/app/knowledge/{source_id}/edit-investigator", response_class=HTMLResponse)
async def change_character(
    source_id: str, request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    form = await read_form_payload(request)
    values = normalize_form_values(form)
    fingerprint = normalize_form_text(form.get("expected_fingerprint")) or ""
    intent = normalize_form_text(form.get("intent")) or "recount"

    def again(**said: object) -> HTMLResponse:
        return editor(values, source_id=source_id, expected_fingerprint=fingerprint, **said)  # type: ignore[arg-type]

    try:
        source = knowledge.get_source(source_id)
    except LookupError as exc:
        return _render_app_knowledge_detail_from_service(
            knowledge_service=knowledge, source_id=source_id, detail=explain(exc), status_code=_exception_status_code(exc))
    try:
        if fingerprint != manual_investigator_creation_fingerprint(source):
            raise ConflictError("人物卡在别的页面改过了，请重新打开再改。")
        # How the attributes came about is settled. The posted copy of those records is not evidence.
        original = manual_investigator_draft_from_source(source)
        bought = original.point_buy_allocation
        values |= {
            "standard_roll_receipt": original.standard_roll_receipt.model_dump_json() if original.standard_roll_receipt else "",
            "external_roll_reference": original.external_roll_reference.model_dump_json() if original.external_roll_reference else "",
            "luck_roll_receipt": original.luck_roll_receipt.model_dump_json() if original.luck_roll_receipt else "",
            "external_luck_reference": original.external_luck_reference.model_dump_json() if original.external_luck_reference else "",
            "point_buy_allocation": bought.model_dump_json() if bought else "",
            "point_buy_budget": str(bought.budget) if bought else "460",
            "point_buy_minimum_exception_reason": (bought.minimum_exception_reason or "") if bought else "",
        }
        if _edit_table(intent, values):
            return again()
        if intent != "save":
            raise ValueError("没有这个操作，人物卡没有保存。")
        draft = draft_from_form(values)
        if manual_investigator_source_id(draft.creation_request_id) != source_id:
            raise ValueError("人物卡对不上，没有保存。")
        result = knowledge.update_manual_investigator(source_id, draft, expected_fingerprint=fingerprint)
    except _REFUSED as exc:
        return again(problem=_message(exc), refused=intent == "save" and not isinstance(exc, ConflictError),
                     status_code=_exception_status_code(exc))
    outcome = "updated" if result.updated else "unchanged"
    return RedirectResponse(f"/app/knowledge/{quote(source_id)}?edit_result={outcome}", status_code=303)
