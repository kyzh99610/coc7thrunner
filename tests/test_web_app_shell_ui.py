from __future__ import annotations

import ast
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import coc_runner.api.routes.web_app as web_app_route
import coc_runner.application.local_llm_service as local_llm_service_module
import coc_runner.application.session_service as session_service_module
import pytest
from fastapi.testclient import TestClient
from coc_runner.api.keeper_operator_snapshot_panel import (
    render_keeper_operator_turn_snapshot_panel,
)
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.local_llm_service import (
    LlamaCppLocalLLMProvider,
    LocalLLMAssistantPayload,
    LocalLLMAssistantResult,
    LocalLLMRuntimeReadiness,
    LocalLLMService,
    OllamaLocalLLMProvider,
)
from coc_runner.domain.dice import D100Roll, RollOutcome
from coc_runner.domain.scenario_examples import (
    midnight_archive_payload,
    whispering_guesthouse_payload,
)

from tests.helpers import make_participant
from tests.test_investigator_playtest_ui import _start_investigator_ui_session
from tests.test_keeper_dashboard_ui import (
    _advance_keeper_dashboard_session,
    _enqueue_fake_keeper_ai_review,
    _start_keeper_dashboard_session,
)
from tests.test_session_import import KEEPER_ID, _get_snapshot
from tests.test_playtest_session_index_ui import _start_grouped_snapshot_session


def _collect_enclosing_functions_calling_helper(
    *,
    path: Path,
    helper_name: str,
) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    callers: set[str] = set()
    function_stack: list[str] = []

    class _Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            function_stack.append(node.name)
            self.generic_visit(node)
            function_stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            function_stack.append(node.name)
            self.generic_visit(node)
            function_stack.pop()

        def visit_Call(self, node: ast.Call) -> None:
            called_name = ""
            if isinstance(node.func, ast.Name):
                called_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                called_name = node.func.attr
            if called_name == helper_name and function_stack:
                callers.add(function_stack[-1])
            self.generic_visit(node)

    _Visitor().visit(tree)
    return callers


def _collect_enclosing_functions_touching_attribute(
    *,
    path: Path,
    attribute_name: str,
    context_names: tuple[str, ...],
) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    callers: set[str] = set()
    function_stack: list[str] = []
    allowed_context_names = set(context_names)

    class _Visitor(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            function_stack.append(node.name)
            self.generic_visit(node)
            function_stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            function_stack.append(node.name)
            self.generic_visit(node)
            function_stack.pop()

        def visit_Attribute(self, node: ast.Attribute) -> None:
            if (
                node.attr == attribute_name
                and type(node.ctx).__name__ in allowed_context_names
                and function_stack
            ):
                callers.add(function_stack[-1])
            self.generic_visit(node)

    _Visitor().visit(tree)
    return callers


class _HTTPChatResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


class _FakeLocalLLMService:
    def __init__(self) -> None:
        self.requests = []
        self.enabled = True
        self.provider_kind = "ollama"
        self.provider_name = "ollama_local"
        self.model = "stub-model"

    def generate_assistant(self, request):
        self.requests.append(request)
        source_object = request.context.get("source_object") or {}
        object_kind = source_object.get("object_kind")
        object_id = source_object.get("object_id")
        object_label = source_object.get("object_label")
        knowledge_source = request.context.get("source") or {}
        draft_kind = {
            "note_draft": "prompt_note_draft",
            "draft_review_note_draft": "draft_review_note_draft",
            "source_summary": "knowledge_summary_note_draft",
            "follow_up_questions": "knowledge_follow_up_note_draft",
            "scene_framing": "scene_framing_note_draft",
            "clue_beat": "clue_beat_note_draft",
            "npc_pressure": "npc_pressure_note_draft",
        }.get(request.task_key)
        suggested_target = {
            "note_draft": "prompt_note",
            "draft_review_note_draft": "draft_review_editor_notes",
            "source_summary": "knowledge_work_note",
            "follow_up_questions": "knowledge_work_note",
            "scene_framing": "narrative_work_note",
            "clue_beat": "narrative_work_note",
            "npc_pressure": "narrative_work_note",
        }.get(request.task_key)
        source_context_label = {
            "note_draft": "基于当前 keeper workspace 摘要与待处理 prompts。",
            "draft_review_note_draft": "基于当前 keeper workspace 摘要与待审草稿概览。",
            "source_summary": "基于当前资料摘要与预览。",
            "follow_up_questions": "基于当前资料摘要与预览。",
            "scene_framing": "基于当前 keeper workspace：旅店账房 / 核对账房记录。",
            "clue_beat": "基于当前 keeper workspace：旅店账房 / 核对账房记录。",
            "npc_pressure": "基于当前 keeper workspace：旅店账房 / 核对账房记录。",
        }.get(request.task_key)
        if object_kind == "prompt" and object_id and object_label:
            source_context_label = f"基于当前 prompt：{object_label}（{object_id}）。"
        if object_kind == "draft" and object_id and object_label:
            source_context_label = f"基于当前待审草稿：{object_label}（{object_id}）。"
        if request.workspace_key == "knowledge_detail":
            source_id = knowledge_source.get("source_id") or "source"
            source_label = knowledge_source.get("source_title_zh") or source_id
            source_context_label = f"基于当前资料：{source_label}（{source_id}）的摘要与预览。"
        if request.workspace_key == "experimental_ai_kp_demo":
            source_context_label = "基于当前 keeper-side compressed context 与近期事件摘要。"
        if request.workspace_key == "experimental_ai_investigator_demo":
            viewer = request.context.get("viewer") or {}
            viewer_label = viewer.get("display_name") or viewer.get("actor_id") or "调查员"
            source_context_label = f"基于 {viewer_label} 的可见状态摘要。"
        title = f"{request.task_label} 结果"
        summary = "这是非权威辅助输出。"
        draft_text = (
            "可先把当前资料的关键点整理成工作备注。"
            if request.task_key == "source_summary"
            else (
                "- 地下储物间和登记簿之间还有什么缺口？\n- 这条线索是否能指向失踪住客？"
                if request.task_key == "follow_up_questions"
                else (
                    "开场可先把账房里的旧账册、潮气和老板的目光压力压出来。"
                    if request.task_key == "scene_framing"
                    else (
                        "建议下一拍让缺页编号通过账册边角或店员反应被看见。"
                        if request.task_key == "clue_beat"
                        else (
                            "秦老板会先压低声音否认，再用催促离店制造时间压力。"
                            if request.task_key == "npc_pressure"
                            else "这是一段可继续编辑的草稿。"
                        )
                    )
                )
            )
        )
        bullets = ["关键点一", "关键点二"]
        suggested_questions = ["后续还要确认什么？"]
        safety_notes = ["不会直接改写 authoritative state。"]
        if request.workspace_key == "experimental_ai_kp_demo":
            title = "AI KP 剧情支架提案"
            summary = "这是 experimental / non-authoritative 的 AI KP 候选叙事输出。"
            bullets = ["先立起账房压迫感。", "让秦老板的反应制造下一拍压力。"]
            suggested_questions = ["是否先让调查员听见二楼动静？"]
            draft_text = "KP 可先用潮气、旧账册和老板的短暂失态开场，再把压力推向缺页登记。"
            safety_notes = ["不会自动推进剧情。", "不会写入 authoritative session state。"]
        if request.workspace_key == "experimental_ai_investigator_demo":
            title = "AI Investigator 行动提案"
            summary = "这是 experimental / non-authoritative 的调查员行动提案。"
            bullets = ["先确认账册缺页编号。", "再试探老板是否回避 204 房记录。"]
            suggested_questions = ["204 房登记是否和地窖搬运时间有关？"]
            draft_text = "调查员会先盯住账册缺页和住客编号，再顺势追问老板为何回避 204 房。"
            safety_notes = ["只基于可见信息。", "不会自动执行检定或推进状态。"]
        if request.workspace_key == "experimental_ai_keeper_continuity_draft":
            title = "Keeper continuity bridge 草稿"
            summary = "这是 experimental / non-authoritative 的 keeper continuity 草稿。"
            bullets = ["保留老板回避和二楼脚步声造成的下一轮压力。"]
            suggested_questions = ["下一轮是否继续把压力推向 204 房和二楼动静？"]
            draft_text = (
                "Keeper 暂定保留账册缺页、老板回避和二楼脚步声作为下一轮内部 continuity，"
                "并把压力从账房转向 204 房与楼上传来的异常动静。"
            )
            safety_notes = ["仅用于当前页 continuity bridge 起草。", "不会自动推进剧情或写入 authoritative state。"]
        if request.workspace_key == "experimental_ai_visible_continuity_draft":
            title = "Visible continuity bridge 草稿"
            summary = "这是 experimental / non-authoritative 的 visible continuity 草稿。"
            bullets = ["调查员只确认到账册缺页、老板回避和二楼脚步声。"]
            suggested_questions = ["下一轮是否继续公开追问 204 房记录？"]
            draft_text = (
                "调查员目前只确认了账册缺页、老板回避和二楼脚步声，"
                "下一轮可继续沿 204 房登记与楼上动静公开追问。"
            )
            safety_notes = ["只基于公开可见信息起草。", "不会自动推进剧情或写入 authoritative state。"]
        return LocalLLMAssistantResult(
            status="success",
            workspace_key=request.workspace_key,
            task_key=request.task_key,
            task_label=request.task_label,
            provider_name="stub-local",
            model="stub-model",
            assistant=LocalLLMAssistantPayload(
                title=title,
                summary=summary,
                bullets=bullets,
                suggested_questions=suggested_questions,
                draft_text=draft_text,
                draft_kind=draft_kind,
                suggested_target=suggested_target,
                source_context_label=source_context_label,
                safety_notes=safety_notes,
            ),
        )

    def probe_runtime_readiness(self) -> LocalLLMRuntimeReadiness:
        return LocalLLMRuntimeReadiness(
            status="ready",
            enabled=True,
            provider_kind=self.provider_kind,
            provider_name=self.provider_name,
            model=self.model,
            provider_configured=True,
            endpoint_reachable=True,
            model_available=True,
            live_playthrough_allowed=True,
        )


class _SequencedOneShotLocalLLMService:
    def __init__(self, *, focus_by_turn: dict[int, str] | None = None) -> None:
        self.requests = []
        self.enabled = True
        self.provider_kind = "ollama"
        self.provider_name = "ollama_local"
        self.model = "stub-model"
        self._workspace_counts: dict[str, int] = {}
        self._focus_by_turn = focus_by_turn or {
            1: "204 房登记",
            2: "二楼脚步声",
            3: "地窖门前异味",
            4: "封死地窖门",
        }

    def _turn_index_for(self, workspace_key: str) -> int:
        next_index = self._workspace_counts.get(workspace_key, 0) + 1
        self._workspace_counts[workspace_key] = next_index
        return next_index

    def generate_assistant(self, request):
        self.requests.append(request)
        turn_index = self._turn_index_for(request.workspace_key)
        focus = self._focus_by_turn.get(turn_index, f"第 {turn_index} 轮压力点")
        if request.workspace_key == "experimental_ai_kp_demo":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name="stub-local",
                model="stub-model",
                assistant=LocalLLMAssistantPayload(
                    title="AI KP 剧情支架提案",
                    summary=f"第 {turn_index} 轮把压力推进到{focus}。",
                    bullets=[f"KP 继续围绕{focus}压紧场景。"],
                    suggested_questions=[f"是否继续让调查员围绕{focus}追问？"],
                    draft_text=f"第 {turn_index} 轮 narrative note：先把焦点落到{focus}，再给出下一拍压力。",
                    safety_notes=["不会自动推进剧情。", "不会写入 authoritative state。"],
                ),
            )
        if request.workspace_key == "experimental_ai_investigator_demo":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name="stub-local",
                model="stub-model",
                assistant=LocalLLMAssistantPayload(
                    title="AI Investigator 行动提案",
                    summary=f"第 {turn_index} 轮公开追问方向是{focus}。",
                    bullets=[f"先确认{focus}。"],
                    suggested_questions=[f"{focus}是否和老板回避有关？"],
                    draft_text=f"第 {turn_index} 轮调查员会继续公开追问{focus}。",
                    safety_notes=["只基于可见信息。", "不会自动执行。"],
                ),
            )
        if request.workspace_key == "experimental_ai_keeper_continuity_draft":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name="stub-local",
                model="stub-model",
                assistant=LocalLLMAssistantPayload(
                    title="Keeper continuity bridge 草稿",
                    summary=f"第 {turn_index} 轮 keeper continuity 聚焦{focus}。",
                    bullets=[f"Keeper 内部继续保留{focus}造成的压力。"],
                    suggested_questions=[f"下一轮是否把压力继续挂在{focus}上？"],
                    draft_text=f"第 {turn_index} 轮 keeper continuity：内部继续保留{focus}，但仍不写入 authoritative state。",
                    safety_notes=["仅当前页临时使用。", "不会自动推进剧情。"],
                ),
            )
        if request.workspace_key == "experimental_ai_visible_continuity_draft":
            return LocalLLMAssistantResult(
                status="success",
                workspace_key=request.workspace_key,
                task_key=request.task_key,
                task_label=request.task_label,
                provider_name="stub-local",
                model="stub-model",
                assistant=LocalLLMAssistantPayload(
                    title="Visible continuity bridge 草稿",
                    summary=f"第 {turn_index} 轮 visible continuity 聚焦{focus}。",
                    bullets=[f"公开侧继续围绕{focus}推进。"],
                    suggested_questions=[f"下一轮是否继续公开追问{focus}？"],
                    draft_text=f"第 {turn_index} 轮 visible continuity：公开继续围绕{focus}追问。",
                    safety_notes=["只基于公开可见信息。", "不会自动推进剧情。"],
                ),
            )
        raise AssertionError(f"unexpected workspace key: {request.workspace_key}")

    def probe_runtime_readiness(self) -> LocalLLMRuntimeReadiness:
        return LocalLLMRuntimeReadiness(
            status="ready",
            enabled=True,
            provider_kind=self.provider_kind,
            provider_name=self.provider_name,
            model=self.model,
            provider_configured=True,
            endpoint_reachable=True,
            model_available=True,
            live_playthrough_allowed=True,
        )


class _SecretBreachOneShotLocalLLMService(_SequencedOneShotLocalLLMService):
    def generate_assistant(self, request):
        result = super().generate_assistant(request)
        if request.workspace_key == "experimental_ai_visible_continuity_draft":
            assert result.assistant is not None
            result.assistant.draft_text = "公开侧错误提到了储物间账本残页，这应该触发中止。"
        return result


def _start_midnight_archive_dashboard_session(client: TestClient) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": midnight_archive_payload(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    assert response.status_code == 201
    return response.json()["session_id"]


def _advance_midnight_archive_session(client: TestClient, session_id: str) -> None:
    response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我翻出夜间借阅目录，并顺着备注走向地下楼梯间。",
            "structured_action": {"type": "review_catalog"},
            "effects": {
                "scene_transitions": [{"scene_id": "scene.archive_basement_stairs"}],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.burned_memo",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "review_catalog",
                    }
                ],
            },
        },
    )
    assert response.status_code == 202


def test_experimental_midnight_archive_live_beta_start_state_seed_helper_advances_run_local_workspace_without_mutating_inputs(
    client: TestClient,
) -> None:
    session_id = _start_midnight_archive_dashboard_session(client)
    service = client.app.state.session_service
    session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    investigator_view = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=session_service_module.ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    snapshot = session.model_dump(mode="json")
    before_snapshot = json.loads(json.dumps(snapshot, ensure_ascii=False))
    before_investigator_view = json.loads(
        json.dumps(investigator_view, ensure_ascii=False)
    )

    seeded_snapshot, seeded_keeper_view, seeded_investigator_view, applied = (
        web_app_route._apply_experimental_midnight_archive_live_beta_start_state_seed(
            snapshot=snapshot,
            keeper_view=keeper_view,
            investigator_view=investigator_view,
            selected_investigator_id="investigator-1",
        )
    )

    assert applied is True
    assert snapshot == before_snapshot
    assert investigator_view == before_investigator_view
    assert seeded_snapshot["current_scene"]["scene_id"] == "scene.archive_basement_stairs"
    assert seeded_snapshot["progress_state"]["current_beat"] == "beat.archive_inspect_stairs"
    assert (
        "确认是否有人在档案馆关闭后进入地下区域"
        in seeded_snapshot["progress_state"]["completed_objectives"]
    )
    assert seeded_keeper_view.current_scene.scene_id == "scene.archive_basement_stairs"
    assert seeded_keeper_view.visible_events[-1].is_authoritative is False
    assert (
        seeded_keeper_view.visible_events[-1].structured_payload["seed_kind"]
        == "catalog_review_basement_entry"
    )
    assert seeded_investigator_view["current_scene"]["scene_id"] == "scene.archive_basement_stairs"
    assert seeded_investigator_view["visible_events"][-1]["is_authoritative"] is False
    assert seeded_investigator_view["scenario"]["clues"][0]["clue_id"] == "clue.burned_memo"
    assert all(
        clue["clue_id"] != "clue.burn_mark"
        for clue in seeded_investigator_view["scenario"]["clues"]
    )


def _make_experimental_result(
    *,
    workspace_key: str,
    task_label: str,
    title: str,
    summary: str,
) -> LocalLLMAssistantResult:
    return LocalLLMAssistantResult(
        status="success",
        workspace_key=workspace_key,
        task_key="demo_loop",
        task_label=task_label,
        provider_name="stub-local",
        model="stub-model",
        assistant=LocalLLMAssistantPayload(
            title=title,
            summary=summary,
            bullets=["要点一", "要点二"],
            suggested_questions=["下一步还要确认什么？"],
            draft_text="这是一段实验输出草稿。",
            safety_notes=["不会直接修改 authoritative state。"],
        ),
    )


def _run_finalized_experimental_one_shot_demo(
    *,
    client: TestClient,
    session_id: str,
    local_llm_service: object,
    investigator_id: str = "investigator-1",
    max_turns: int = 6,
) -> web_app_route.ExperimentalOneShotRunResult:
    service = client.app.state.session_service
    session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    snapshot = session.model_dump(mode="json")
    investigator_view = service.get_session_view(
        session_id,
        viewer_id=investigator_id,
        viewer_role=session_service_module.ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    run_result = web_app_route._run_experimental_one_shot_demo(
        service=service,
        local_llm_service=local_llm_service,
        session=session,
        keeper_view=keeper_view,
        snapshot=snapshot,
        investigator_view=investigator_view,
        investigator_id=investigator_id,
        max_turns=max_turns,
    )
    return web_app_route._finalize_experimental_one_shot_run_result_internal_tooling(
        snapshot=snapshot,
        run_result=run_result,
    )


def _make_empty_experimental_one_shot_run_result(
    *,
    scenario_preset_internal_diagnostic: (
        web_app_route.ExperimentalScenarioPresetInternalDiagnostic | None
    ) = None,
    scenario_preset_internal_diagnostic_json: str = "",
) -> web_app_route.ExperimentalOneShotRunResult:
    return web_app_route.ExperimentalOneShotRunResult(
        ending_status="success",
        ending_reason="completed_demo_arc",
        max_turns=1,
        turn_records=[],
        kp_result=None,
        investigator_result=None,
        keeper_draft_result=None,
        visible_draft_result=None,
        current_turn_index=0,
        narrative_work_note_value="",
        keeper_turn_note_value="",
        visible_turn_note_value="",
        kp_turn_bridge=None,
        investigator_turn_bridge=None,
        keeper_draft_applied=False,
        visible_draft_applied=False,
        scenario_preset_internal_diagnostic=scenario_preset_internal_diagnostic,
        scenario_preset_internal_diagnostic_json=scenario_preset_internal_diagnostic_json,
    )


def _register_text_source(
    client: TestClient,
    *,
    source_id: str,
    source_title_zh: str,
    content: str,
    source_kind: str = "rulebook",
) -> None:
    register_response = client.post(
        "/knowledge/register-source",
        json={
            "source_id": source_id,
            "source_kind": source_kind,
            "source_format": "plain_text",
            "source_title_zh": source_title_zh,
            "document_identity": source_id,
        },
    )
    assert register_response.status_code == 201
    ingest_response = client.post(
        "/knowledge/ingest-text",
        json={"source_id": source_id, "content": content},
    )
    assert ingest_response.status_code == 200


def test_web_app_sessions_and_group_pages_unify_navigation_shell(
    client: TestClient,
) -> None:
    group_name = "旅店线压力测试"
    grouped_session_id = _start_grouped_snapshot_session(
        client,
        playtest_group=group_name,
    )
    ungrouped_session_id = _start_grouped_snapshot_session(
        client,
        playtest_group=None,
    )

    response = client.get("/app/sessions")

    assert response.status_code == 200
    html = response.text
    assert "Local Web App Shell" in html
    assert "Launcher 只负责打开本地服务与 demo 入口" in html
    assert "会话工作区" in html
    assert "集中查看当前会话与分组" in html
    assert "Sessions" in html
    assert "Keeper" in html
    assert "Investigator" in html
    assert "Knowledge" in html
    assert "Recap / Review" in html
    assert grouped_session_id in html
    assert ungrouped_session_id in html
    assert f'/app/sessions/{grouped_session_id}"' in html
    assert f'/app/sessions/{grouped_session_id}/keeper"' in html
    assert f'/app/sessions/{grouped_session_id}/recap"' in html
    assert f'href="/app/groups/{quote(group_name)}"' in html
    assert 'href="/app/setup"' in html

    group_response = client.get(f"/app/groups/{quote(group_name)}")

    assert group_response.status_code == 200
    group_html = group_response.text
    assert f"分组：{group_name}" in group_html
    assert grouped_session_id in group_html
    assert ungrouped_session_id not in group_html
    assert f'href="/app/setup?playtest_group={quote(group_name)}"' in group_html


def test_web_app_setup_flow_creates_session_inside_app_shell(
    client: TestClient,
) -> None:
    response = client.get("/app/setup?playtest_group=%E7%AC%AC%E4%BA%8C%E9%98%B6%E6%AE%B5")

    assert response.status_code == 200
    html = response.text
    assert "创建新团" in html
    assert "开场配置" in html
    assert "原创场景" in html
    assert '<span class="tag">已选场景</span>' in html
    assert "创建新团并进入总览" in html
    assert "人物最终定稿须由主持人按房规复核" in html
    assert 'name="keeper_name"' in html
    assert 'name="scenario_template"' in html
    assert 'name="investigator_1_name"' in html
    assert "第二阶段" in html
    assert 'action="/app/setup"' in html

    create_response = client.post(
        "/app/setup",
        data={
            "keeper_name": "KP",
            "playtest_group": "第二阶段",
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "林舟",
            "investigator_2_name": "周岚",
        },
        follow_redirects=False,
    )

    assert create_response.status_code == 303
    location = create_response.headers["location"]
    assert location.startswith("/app/sessions/")

    overview_response = client.get(location)
    assert overview_response.status_code == 200
    overview_html = overview_response.text
    assert "Session Overview" in overview_html
    assert "雾港旅店的低语" in overview_html
    assert "第二阶段" in overview_html


def test_web_app_setup_demo_boot_prefills_demo_ready_defaults(
    client: TestClient,
) -> None:
    response = client.get("/app/setup?demo_boot=1")

    assert response.status_code == 200
    html = response.text
    assert "创建 Demo Session 并进入 Bounded Supervised Draft Demo" in html
    assert "Launcher Demo Boot" in html
    assert 'name="demo_boot" value="1"' in html
    assert 'name="launch_target" value="experimental_ai_demo"' in html
    assert 'name="autorun_one_shot" value="1"' in html
    assert 'name="keeper_name"' in html
    assert 'value="内部演示KP"' in html
    assert 'name="investigator_1_name"' in html
    assert 'value="演示调查员"' in html
    assert "创建 Demo Session 并运行 Bounded Supervised Draft Run" in html
    assert 'name="last_run_status"' not in html
    assert 'name="last_run_reason"' not in html
    assert 'name="last_run_provider"' not in html
    assert 'name="last_run_model"' not in html


def test_web_app_setup_demo_boot_preserves_last_run_recall_hidden_inputs(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/setup"
        "?demo_boot=1"
        "&fresh=1"
        "&last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3:14b"
    )

    assert response.status_code == 200
    html = response.text
    assert 'name="last_run_status" value="max_turns"' in html
    assert 'name="last_run_reason" value="turn_limit_reached"' in html
    assert 'name="last_run_provider" value="ollama_local"' in html
    assert 'name="last_run_model" value="qwen3:14b"' in html


def test_web_app_setup_live_beta_demo_boot_prefills_live_beta_defaults(
    client: TestClient,
) -> None:
    response = client.get("/app/setup?demo_boot=1&live_beta=1")

    assert response.status_code == 200
    html = response.text
    assert "创建 Demo Session 并运行 Supervised Review Playthrough Preview" in html
    assert "Supervised Review Playthrough Preview" in html
    assert 'name="demo_boot" value="1"' in html
    assert 'name="live_beta" value="1"' in html
    assert 'name="launch_target" value="experimental_ai_demo"' in html
    assert 'name="autorun_live_playthrough" value="1"' in html
    assert 'name="autorun_one_shot"' not in html
    assert "直到形成 terminal demo arc 或停在 beta batch cap；不会写入 authoritative state。" in html


def test_web_app_setup_live_beta_demo_boot_allows_midnight_archive_targeting_override(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/setup?demo_boot=1&live_beta=1&scenario_template=midnight_archive"
    )

    assert response.status_code == 200
    html = response.text
    assert "当前选择" in html
    assert '<span class="tag">midnight_archive</span>' in html
    assert "<strong>雨夜档案馆</strong>" in html
    assert 'name="live_beta" value="1"' in html
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    assert "keeper_workflow" not in html


def test_web_app_experimental_ai_demo_react_shell_page_serves_internal_renderer_scaffold(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo/react-shell?demo_boot=1&fresh=1&live_beta=1"
    )

    assert response.status_code == 200
    html = response.text
    assert 'id="experimental-react-shell-root"' in html
    assert '/app/experimental-ai-demo/react-shell-assets/react.js' in html
    assert '/app/experimental-ai-demo/react-shell-assets/react-dom.js' in html
    assert '/app/experimental-ai-demo/react-shell-assets/app.js' in html
    assert '"bootstrap_url": "/app/experimental-ai-demo/react-shell/bootstrap"' in html
    assert '"demo_boot": true' in html
    assert '"fresh": true' in html
    assert '"live_beta": true' in html
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    assert "keeper_workflow" not in html


def test_web_app_experimental_ai_demo_react_shell_page_embeds_midnight_archive_targeting(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo/react-shell?demo_boot=1&fresh=1&live_beta=1&scenario_template=midnight_archive"
    )

    assert response.status_code == 200
    html = response.text
    assert '"scenario_template": "midnight_archive"' in html
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    assert "keeper_workflow" not in html


def test_web_app_experimental_ai_demo_react_shell_asset_serves_local_renderer_app(
    client: TestClient,
) -> None:
    response = client.get("/app/experimental-ai-demo/react-shell-assets/app.js")

    assert response.status_code == 200
    assert "application/javascript" in response.headers["content-type"]
    body = response.text
    assert "Electron React Renderer Shell" in body
    assert "KP 第一屏工作台 Beta" in body
    assert "第一屏先聚合当前 preset、runtime、最近 checkpoint 与下一步主操作" in body
    assert "React Control Surface" not in body
    assert "Runtime / Local Backend Bridge" in body
    assert "Runtime / Ollama Bridge" not in body
    assert "这是 internal supervised review shell" in body
    assert "不能绕过人工 review gate" in body
    for misleading_copy in (
        "Live Autonomous",
        "live autonomous",
        "live beta",
        "Autopilot Request Token",
        "Autoplay Observer",
        "bounded autopilot",
        "production AI",
        "auto-run",
    ):
        assert misleading_copy not in body
    assert "renderer shell 只展示当前本地 backend readiness；" not in body
    assert "当前 backend 角色" in body
    assert 'runtime.provider_kind === "ollama"' in body
    assert 'runtime.provider_kind === "llamacpp"' in body
    assert 'runtime.provider_kind === "openai_compatible"' in body
    assert 'currentRuntimeRoleLabel =' in body
    assert 'currentRuntimeGateLabel =' in body
    assert "当前准入状态" in body
    assert 'label: runtimeBridgeState.currentRuntimeGateLabel' in body
    assert 'react-shell-runtime-role-group' in body
    assert 'tagLabel: currentRuntimeGateLabel' not in body
    assert '"桥接缺失"' in body
    assert '"准入未启用"' in body
    assert '"主线已开放"' in body
    assert '"future seam 阻止"' in body
    assert '"通用后端阻止"' in body
    assert 'label: runtimeBridgeState.currentRuntimeRoleLabel' in body
    assert '"正式主线"' in body
    assert '"future seam"' in body
    assert '"通用本地后端"' in body
    assert "当前下一步主操作" in body
    assert "当前恢复带" in body
    assert "当前为什么停在这里" in body
    assert "单一推荐恢复动作" in body
    assert 'recommendedActionExecuteMode' in body
    assert 'recommendedActionKey' in body
    assert 'recommendedActionBootstrap' in body
    assert 'recommendedActionButtonLabel' in body
    assert 'handoffActive' in body
    assert 'handoffLabel' in body
    assert 'handoffText' in body
    assert 'handoffProvenanceActive' in body
    assert 'handoffProvenanceText' in body
    assert 'recoveryOutcome' in body
    assert 'recoveryCarryOverText' in body
    assert 'outcomeActive' in body
    assert 'outcomeLabel' in body
    assert 'outcomeText' in body
    assert 'followThroughActive' in body
    assert 'followThroughBreadcrumbActive' in body
    assert 'followThroughBreadcrumbText' in body
    assert 'followThroughTitle' in body
    assert 'followThroughExecuteMode' in body
    assert 'followThroughButtonLabel' in body
    assert 'window.__cocReactShellRecoverySmoke =' in body
    assert 'recoveryBlockerLabel:' in body
    assert 'recoveryBlockerText:' in body
    assert 'primaryActionAvailable:' in body
    assert 'primaryActionKey:' in body
    assert 'primaryActionLabel:' in body
    assert 'pendingActionKey:' in body
    assert 'sessionLoopCanContinue:' in body
    assert 'currentSessionLoopLabel:' in body
    assert 'currentEndingLabel:' in body
    assert 'clickRecoveryAction:' in body
    assert 'clickFollowThroughAction:' in body
    assert 'clickPrimaryAction:' in body
    assert 'recoveryLaneVisible: Boolean(recoveryLane)' in body
    assert 'recoveryHandoffActive: Boolean(' in body
    assert 'recoveryOutcomeActive: Boolean(' in body
    assert 'executeMode: "action"' in body
    assert 'executeMode: "bootstrap"' in body
    assert 'executeKey: "one-shot"' in body
    assert 'executeKey: "continue"' in body
    assert 'executeKey: "live-playthrough"' in body
    assert 'recoveryLane.recommendedActionKey' in body
    assert 'recoveryLane.recommendedActionBootstrap' in body
    assert 'carryOverText: recoveryLane.followThroughBreadcrumbText' in body
    assert 'props.onRecoveryAction || props.onAction' in body
    assert 'props.onRecoveryBootstrap || props.onBootstrap' in body
    assert 'runPrimaryAction();' in body
    assert 'runRecoveryExecute(' in body
    assert "恢复动作执行中" in body
    assert "恢复动作已发出，正在切入 bounded supervised smoke；等待 observer / recap 刷新。" in body
    assert "恢复动作已发出，正在切入下一段 bounded batch；等待 checkpoint 与 observer 回填。" in body
    assert "恢复动作已发出，正在切入 supervised review shell；等待本轮结果与 ending judgment 收束，AI 草稿仍需人工审核。" in body
    assert "恢复动作已发出，正在重新进入 fresh demo bootstrap；等待第一屏切到新的 session。" in body
    assert "恢复结果回执" in body
    assert "已切回主线" in body
    assert "已进入下一段" in body
    assert "仍然阻塞" in body
    assert "已回到 fail closed" in body
    assert "已完成当前收尾" in body
    assert "结果后继续下一步" in body
    assert "这一步承接：" in body
    assert 'buildDashboardRecoveryOutcomeLatchState' in body
    assert "当前局面" in body
    assert "当前 runtime / backend" in body
    assert "最近 checkpoint / recap" in body
    assert 'buildDashboardPrimaryActionState' in body
    assert 'buildDashboardRecoveryLaneState' in body
    assert 'react-shell-dashboard-grid' in body
    assert 'react-shell-dashboard-recap-grid' in body
    assert 'react-shell-dashboard-next-action' in body
    assert 'react-shell-dashboard-recovery-lane' in body
    assert 'react-shell-dashboard-recovery-action' in body
    assert 'react-shell-dashboard-recovery-follow-through' in body
    assert 'react-shell-dashboard-recovery-breadcrumb' in body
    assert "React renderer 直接接住 recall + checkpoint recap 两条高频 strip" in body
    assert 'tokenSurface.stop_reason_text' in body
    assert 'observerSummary.stop_reason_text' in body
    assert 'sessionLoop.batch_stop_reason_text' in body
    assert 'runtime.gate_text' in body
    assert "当前 run 因公开侧触碰 keeper-only 禁区而被保护性中止。" in body
    assert 'currentLiveBetaScenarioTemplate === "midnight_archive"' in body
    assert 'alternateLiveBetaScenarioTemplate === "midnight_archive"' in body
    assert 'currentPresetBadgeText = session.scenario_title || currentLiveBetaLabel' in body
    assert 'currentPresetSlug = currentLiveBetaScenarioTemplate' in body
    assert "scenarioEnding = observerSummary.scenario_preset_ending || null" in body
    assert 'currentEndingJudgmentLabel = scenarioEnding' in body
    assert 'label: `当前收尾：${dashboardState.currentEndingJudgmentLabel}`' in body
    assert 'currentRequestPhaseLabel =' in body
    assert 'tokenSurface.phase === "running"' in body
    assert 'label: `当前请求阶段：${dashboardState.currentRequestPhaseLabel}`' in body
    assert "sessionLoop = shellState.session_loop || null" in body
    assert "sessionLoop.can_continue" in body
    assert 'label: `当前 session loop：${dashboardState.currentSessionLoopLabel}`' in body
    assert "当前 demo preset" in body
    assert '重新 fresh 启动${dashboardState.currentLiveBetaLabel} supervised shell' in body
    assert '切到${dashboardState.alternateLiveBetaLabel} supervised shell' in body
    assert '"midnight_archive"' in body
    assert "选择任意 preset" not in body
    assert "Diagnostics Dashboard" not in body


def test_web_app_experimental_ai_demo_react_shell_bootstrap_fail_closes_live_beta_when_ollama_not_ready(
    client: TestClient,
) -> None:
    before_session_count = len(client.app.state.session_service.list_sessions())

    response = client.post(
        "/app/experimental-ai-demo/react-shell/bootstrap",
        data={
            "demo_boot": "1",
            "fresh": "1",
            "live_beta": "1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["shell"]["mode"] == "electron-react-renderer-shell-mvp"
    assert payload["session"]["session_id"]
    assert payload["runtime"]["service_ready"] is True
    assert payload["runtime"]["live_playthrough_allowed"] is False
    assert payload["runtime"]["gate_status"] == "disabled"
    assert payload["runtime"]["status_text"] == "本地运行时未启用。不会自动进入 real-Ollama supervised preview。"
    assert payload["runtime"]["gate_text"] == "supervised preview 当前未开放。当前未启用本地 LLM。"
    assert payload["runtime"]["detail_text"] == "当前本地运行时仍受开关约束。renderer shell 不会绕过 local LLM 开关。"
    assert payload["token_surface"]["phase"] == "ready"
    assert (
        payload["notice"]
        == "React renderer shell 已创建 fresh demo session。 已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。"
    )
    assert payload["token_surface"]["status_text"] == "当前请求状态：尚未开始"
    assert payload["observer_summary"]["has_run_result"] is False
    assert payload["session_loop"] is None
    assert "当前未启用本地 LLM" in payload["detail"]
    assert "不会自动进入 real-Ollama supervised preview" in payload["detail"]
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    assert len(client.app.state.session_service.list_sessions()) == before_session_count + 1


def test_web_app_experimental_ai_demo_react_shell_bootstrap_fail_closes_midnight_archive_targeting_when_ollama_not_ready(
    client: TestClient,
) -> None:
    response = client.post(
        "/app/experimental-ai-demo/react-shell/bootstrap",
        data={
            "demo_boot": "1",
            "fresh": "1",
            "live_beta": "1",
            "scenario_template": "midnight_archive",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["scenario_id"] == "scenario.midnight_archive"
    assert payload["session"]["scenario_title"] == "雨夜档案馆"
    assert payload["runtime"]["live_playthrough_allowed"] is False
    assert payload["runtime"]["gate_status"] == "disabled"
    assert payload["runtime"]["status_text"] == "本地运行时未启用。不会自动进入 real-Ollama supervised preview。"
    assert payload["runtime"]["gate_text"] == "supervised preview 当前未开放。当前未启用本地 LLM。"
    assert payload["runtime"]["detail_text"] == "当前本地运行时仍受开关约束。renderer shell 不会绕过 local LLM 开关。"
    assert (
        payload["notice"]
        == "React renderer shell 已创建 fresh demo session。 已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。"
    )
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized


def test_web_app_setup_demo_boot_can_create_session_and_run_one_shot_observer(
    client: TestClient,
) -> None:
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_session_count = len(client.app.state.session_service.list_sessions())

    response = client.post(
        "/app/setup",
        data={
            "demo_boot": "1",
            "launch_target": "experimental_ai_demo",
            "autorun_one_shot": "1",
            "keeper_name": "内部演示KP",
            "playtest_group": "内部 Observer Demo",
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "演示调查员",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "AI KP + AI Investigator Demo Harness" in html
    assert "Local Web App Shell" in html
    assert 'id="experimental-demo-shell-identity"' in html
    assert "launcher / demo boot 已创建 sample session" in html
    assert "Supervised Draft Observer" in html
    assert "模式：bounded one-shot supervised draft run" in html
    assert "第 1 轮快照" in html
    assert "finalized object：turn_memo" in html
    assert '"keeper_only_explanatory_text"' not in html

    sessions = client.app.state.session_service.list_sessions()
    assert len(sessions) == before_session_count + 1
    new_session_id = sessions[0].session_id
    persisted_snapshot = str(_get_snapshot(client, new_session_id))
    assert "第 1 轮 keeper continuity" not in persisted_snapshot
    assert "整理为当前轮 finalized memo" not in persisted_snapshot


def test_web_app_experimental_ai_demo_react_shell_bootstrap_can_create_session_and_run_live_playthrough_beta(
    client: TestClient,
) -> None:
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_session_count = len(client.app.state.session_service.list_sessions())

    response = client.post(
        "/app/experimental-ai-demo/react-shell/bootstrap",
        data={
            "demo_boot": "1",
            "fresh": "1",
            "live_beta": "1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["shell"]["mode"] == "electron-react-renderer-shell-mvp"
    assert "不是 full frontend rewrite" in payload["shell"]["summary"]
    assert payload["session"]["session_id"]
    assert payload["session"]["scenario_id"] == "scenario.whispering_guesthouse"
    assert payload["runtime"]["live_playthrough_allowed"] is True
    assert payload["runtime"]["gate_status"] == "ready"
    assert payload["runtime"]["status_text"] == "本地运行时已就绪。ollama_local / stub-model。"
    assert payload["runtime"]["gate_text"] == "supervised preview 当前已开放。已满足 real-Ollama readiness。"
    assert (
        payload["runtime"]["detail_text"]
        == "当前 bridge 已完成 readiness 探测。正式 supervised preview 主线仍是 Ollama。"
    )
    assert payload["token_surface"]["phase"] == "done"
    assert payload["token_surface"]["status_text"] == "当前请求状态：成功"
    assert (
        payload["notice"]
        == "React renderer shell 已创建 fresh demo session。 已从 fresh demo 起点启动，supervised review playthrough preview 已连续运行 2 段 bounded batch，并收束为成功。"
    )
    assert (
        payload["observer_summary"]["scenario_preset_ending"]["judgment_label"]
        == "明确成功"
    )
    assert payload["session_loop"]["phase"] == "terminal"
    assert payload["session_loop"]["can_continue"] is False
    assert payload["observer_summary"]["has_run_result"] is True
    assert payload["observer_summary"]["latest_snapshot"]["title"] == "最近一轮内部快照"
    assert payload["observer_subheader"]["strips"][0]["tag_label"] == "last run"
    assert payload["observer_subheader"]["strips"][1]["tag_label"] == "checkpoint recap"
    assert payload["actions"]["legacy_web_shell_url"].startswith(
        f"/app/sessions/{payload['session']['session_id']}/experimental-ai-demo"
    )
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    assert len(fake_service.requests) == 12
    assert len(client.app.state.session_service.list_sessions()) == before_session_count + 1


def test_web_app_experimental_ai_demo_react_shell_bootstrap_can_target_midnight_archive_live_beta_without_picker_semantics(
    client: TestClient,
) -> None:
    fake_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "地下楼梯间的异常温热",
            2: "扶手余温与台阶擦痕",
            3: "地下保管柜方向的异常",
            4: "确认档案馆地下异常入口",
        }
    )
    client.app.state.local_llm_service = fake_service

    response = client.post(
        "/app/experimental-ai-demo/react-shell/bootstrap",
        data={
            "demo_boot": "1",
            "fresh": "1",
            "live_beta": "1",
            "scenario_template": "midnight_archive",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["scenario_id"] == "scenario.midnight_archive"
    assert payload["session"]["scenario_title"] == "雨夜档案馆"
    assert payload["runtime"]["gate_status"] == "ready"
    assert payload["runtime"]["live_playthrough_allowed"] is True
    assert payload["token_surface"]["phase"] == "done"
    assert payload["token_surface"]["status_text"] == "当前请求状态：成功"
    assert payload["session_loop"]["phase"] == "terminal"
    assert payload["session_loop"]["can_continue"] is False
    assert (
        payload["observer_summary"]["scenario_preset_ending"]["judgment_label"]
        in {"明确成功", "部分成功"}
    )
    assert len(fake_service.requests) == 12
    kp_request = fake_service.requests[0]
    investigator_request = fake_service.requests[1]
    assert kp_request.context["session"]["current_scene"] == "地下楼梯间"
    assert kp_request.context["session"]["current_beat"] == "beat.archive_inspect_stairs"
    assert investigator_request.context["session"]["current_scene"] == "地下楼梯间"
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized


def test_web_app_setup_demo_boot_can_create_session_and_run_live_playthrough_beta(
    client: TestClient,
) -> None:
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_session_count = len(client.app.state.session_service.list_sessions())

    response = client.post(
        "/app/setup",
        data={
            "demo_boot": "1",
            "live_beta": "1",
            "launch_target": "experimental_ai_demo",
            "autorun_live_playthrough": "1",
            "keeper_name": "内部演示KP",
            "playtest_group": "内部 Observer Demo",
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "演示调查员",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "AI KP + AI Investigator Demo Harness" in html
    assert "launcher / demo boot 已创建 sample session，并直接进入 supervised review playthrough preview。" in html
    assert "已从 fresh demo 起点启动，supervised review playthrough preview 已连续运行 2 段 bounded batch，并收束为成功。" in html
    assert 'id="experimental-demo-session-loop-surface"' in html
    assert 'id="experimental-demo-observer-session-loop-recap"' in html
    assert "当前 loop 状态：第 2 段 bounded batch 已收尾；当前 session 暂无继续入口。" in html
    assert "已完成批次：第 2 段。" in html
    assert "当前收尾轮次：第 3 轮。" in html
    assert "Turn 3" in html
    assert "不是 background runtime，也不会写入 authoritative state。" in html
    assert len(fake_service.requests) == 12

    sessions = client.app.state.session_service.list_sessions()
    assert len(sessions) == before_session_count + 1
    new_session_id = sessions[0].session_id
    persisted_snapshot = str(_get_snapshot(client, new_session_id))
    assert "第 1 轮 keeper continuity" not in persisted_snapshot
    assert "整理为当前轮 finalized memo" not in persisted_snapshot


def test_demo_boot_session_resolver_prefers_recent_reusable_demo_session() -> None:
    sessions = [
        {
            "session_id": "session-newer-non-demo",
            "playtest_group": "第二阶段",
            "keeper_id": "keeper",
            "participants": [
                {"actor_id": "investigator-1", "kind": "human"},
            ],
        },
        {
            "session_id": "session-reusable-demo",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "keeper_id": "keeper",
            "participants": [
                {"actor_id": "investigator-1", "kind": "human"},
            ],
        },
        {
            "session_id": "session-older-demo",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "keeper_id": "keeper",
            "participants": [
                {"actor_id": "investigator-2", "kind": "ai"},
            ],
        },
    ]

    assert (
        web_app_route._resolve_recent_demo_boot_session_id(sessions)
        == "session-reusable-demo"
    )


def test_demo_boot_session_resolver_returns_none_without_reusable_demo_session() -> None:
    sessions = [
        {
            "session_id": "session-non-demo",
            "playtest_group": "第二阶段",
            "keeper_id": "keeper",
            "participants": [
                {"actor_id": "investigator-1", "kind": "human"},
            ],
        },
        {
            "session_id": "session-empty-demo",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "keeper_id": "keeper",
            "participants": [
                {"actor_id": "keeper", "kind": "human"},
            ],
        },
    ]

    assert web_app_route._resolve_recent_demo_boot_session_id(sessions) is None


def test_web_app_keeper_assistant_block_defaults_to_disabled_without_breaking_workspace(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "Keeper Context Pack" in html
    assert "Compact Recap / 压缩工作摘要" in html
    assert "当前局势一句话" in html
    assert 'id="keeper-context-pack"' in html
    assert "AI-KP Narrative Scaffolding" in html
    assert "Keeper Assistant" in html
    assert f'href="/app/sessions/{session_id}/experimental-ai-demo"' in html
    assert "Local LLM 未启用" in html
    assert "不会直接修改 authoritative state" in html
    assert 'action="/app/sessions/' in html
    assert 'name="narrative_note"' in html


def test_web_app_experimental_ai_demo_page_loads_without_breaking_keeper_shell_when_llm_disabled(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo")

    assert response.status_code == 200
    html = response.text
    assert "AI KP + AI Investigator Demo Harness" in html
    assert "Local Web App Shell" in html
    assert "Experimental / Non-authoritative" in html
    for misleading_copy in (
        "一键 Bounded Autopilot",
        "Autopilot Request Token",
        "Autoplay Observer",
        "Bounded Autonomous Session Loop",
        "Live Autonomous Playthrough Beta",
        "live autonomous playthrough beta",
        "live beta 当前",
        "full autopilot runtime",
    ):
        assert misleading_copy not in html
    assert 'id="experimental-demo-workspace-strip"' in html
    assert 'id="experimental-demo-shell-identity"' in html
    assert 'id="experimental-demo-workflow-strip"' in html
    assert "Single-screen KP Workspace" in html
    assert "本地 Web App 壳身份" in html
    assert "Launcher 小窗只负责打开当前本地 Web 工作台" in html
    assert "Setup / Reuse" in html
    assert "Observer / 回看" in html
    assert "Demo Setup" in html
    assert "续看最近 Demo" in html
    assert "启动全新 Demo" in html
    assert "单轮 / 预演入口" in html
    assert "一键 Bounded Supervised Draft Run" in html
    assert 'id="experimental-demo-primary-workspace"' in html
    assert "不是完整 Keeper / investigator workspace，也不是最终消费者 app shell" in html
    assert "AI KP 输入：Compressed Context" in html
    assert "AI Investigator 输入摘要" in html
    assert "AI KP Demo Output" in html
    assert "AI Investigator Demo Output" in html
    assert 'id="experimental-demo-secondary-inputs"' in html
    assert 'id="experimental-demo-secondary-inputs" class="surface collapsible-surface" open' not in html
    assert 'id="experimental-demo-secondary-outputs"' in html
    assert 'id="experimental-demo-secondary-outputs" class="surface collapsible-surface" open' not in html
    assert "Local LLM 未启用" in html
    assert "不会自动写入主状态" in html
    assert "运行 self-play 预演链" in html
    assert "一键开始 bounded supervised draft run" in html
    assert 'id="experimental-demo-autopilot-token-surface"' in html
    assert 'data-autopilot-token-phase="ready"' in html
    assert "Supervised Request Token" in html
    assert "当前请求状态：尚未开始" in html
    assert html.count("当前请求状态：尚未开始") == 2
    assert "不是后台 job 系统" in html
    assert "cancel-like" in html
    assert (
        "当前请求不支持 mid-run cancel；如果已经发出，只能等待响应完成后再决定 rerun 或启动全新 Demo。"
        in html
    )
    assert 'id="experimental-demo-last-run-token-history"' not in html
    assert 'id="experimental-demo-observer-last-run-recall"' not in html
    assert 'data-running-status-form="bounded-autopilot"' in html
    assert 'data-running-status-label="running"' in html
    assert 'data-running-submit-text="running：正在等待当前响应"' in html
    assert "Supervised Draft Observer" in html
    assert "模式：bounded one-shot supervised draft run" in html
    assert "当前请求状态：尚未开始" in html
    assert "按轮快照：运行后会在这里追加 very small run-local snapshot 列表。" in html
    assert "按轮 finalized：运行后会在每轮卡片里附加 1 个代表性的 finalized internal object。" in html
    assert 'name="max_turns"' in html
    assert 'action="/app/sessions/' in html
    assert 'name="keeper_turn_outcome_note"' not in html
    assert 'name="visible_turn_outcome_note"' not in html
    assert "当前页实验评估" not in html


def test_web_app_experimental_ai_demo_page_demo_boot_surfaces_demo_ready_hint(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo?demo_boot=1")

    assert response.status_code == 200
    html = response.text
    assert 'id="experimental-demo-workspace-strip"' in html
    assert 'id="experimental-demo-shell-identity"' in html
    assert 'id="experimental-demo-primary-workspace"' in html
    assert "launcher / demo boot 已就绪" in html
    assert 'id="experimental-demo-one-shot-control"' in html
    assert 'id="experimental-demo-autopilot-token-surface"' in html
    assert 'data-autopilot-token-phase="ready"' in html
    assert 'name="demo_boot" value="1"' in html
    assert 'id="experimental-demo-observer"' in html
    assert "demo-ready：当前页已默认选好 sample investigator 与 bounded turn limit。" in html
    assert "一键开始 bounded supervised draft run" in html


def test_web_app_experimental_ai_demo_page_promotes_one_click_bounded_autopilot_before_manual_paths(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo")

    assert response.status_code == 200
    html = response.text
    assert "一键 Bounded Supervised Draft Run" in html
    assert "受控 bounded supervised draft run" in html
    assert f'action="/app/sessions/{session_id}/experimental-ai-demo/one-shot-run"' in html
    assert 'data-running-status-form="bounded-autopilot"' in html
    assert 'data-running-status-text-value="当前请求状态：运行中"' in html
    assert html.index("一键 Bounded Supervised Draft Run") < html.index("单轮 / 预演入口")
    assert "不是完整 Keeper / investigator workspace，也不是最终消费者 app shell" in html


def test_experimental_ai_demo_autopilot_token_surface_contract_stays_request_bounded_and_honest_about_cancel() -> None:
    ready_surface = web_app_route._build_experimental_ai_demo_autopilot_token_surface()
    running_surface = web_app_route._build_experimental_ai_demo_autopilot_token_surface(
        phase="running"
    )
    done_surface = web_app_route._build_experimental_ai_demo_autopilot_token_surface(
        run_result=web_app_route.ExperimentalOneShotRunResult(
            ending_status="max_turns",
            ending_reason="turn_limit_reached",
            max_turns=2,
            turn_records=[],
            kp_result=None,
            investigator_result=None,
            keeper_draft_result=None,
            visible_draft_result=None,
            current_turn_index=2,
            narrative_work_note_value="",
            keeper_turn_note_value="",
            visible_turn_note_value="",
            kp_turn_bridge=None,
            investigator_turn_bridge=None,
            keeper_draft_applied=False,
            visible_draft_applied=False,
        )
    )

    assert ready_surface.phase == "ready"
    assert ready_surface.badge_label == "ready"
    assert ready_surface.status_text == "当前请求状态：尚未开始"
    assert "request-bounded 页面请求" in ready_surface.detail_text
    assert "不是后台 job 系统" in ready_surface.detail_text
    assert "当前请求不支持 mid-run cancel" in ready_surface.cancel_like_text
    assert running_surface.phase == "running"
    assert running_surface.badge_label == "running"
    assert running_surface.badge_tone == "warn"
    assert running_surface.status_text == "当前请求状态：运行中"
    assert "当前请求仍是 request-bounded 页面请求" in running_surface.detail_text
    assert "当前请求不支持 mid-run cancel" in running_surface.cancel_like_text
    assert done_surface.phase == "done"
    assert done_surface.badge_label == "done"
    assert done_surface.badge_tone == "warn"
    assert done_surface.status_text == "当前请求状态：达到轮数上限"
    assert (
        "当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。"
        == done_surface.stop_reason_text
    )
    assert done_surface.runtime_text == ""


def test_experimental_ai_demo_last_run_recall_contract_stays_single_entry_and_small() -> None:
    run_result = web_app_route.ExperimentalOneShotRunResult(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        max_turns=2,
        turn_records=[],
        kp_result=LocalLLMAssistantResult(
            status="success",
            workspace_key="experimental_ai_kp_demo",
            task_key="demo_loop",
            task_label="AI KP Demo Loop",
            provider_name="stub-local",
            model="stub-model",
        ),
        investigator_result=None,
        keeper_draft_result=None,
        visible_draft_result=None,
        current_turn_index=2,
        narrative_work_note_value="",
        keeper_turn_note_value="",
        visible_turn_note_value="",
        kp_turn_bridge=None,
        investigator_turn_bridge=None,
        keeper_draft_applied=False,
        visible_draft_applied=False,
    )

    recall = web_app_route._build_experimental_autopilot_last_run_recall_from_run_result(
        run_result
    )
    params = web_app_route._experimental_autopilot_last_run_recall_query_params(recall)

    assert recall == web_app_route.ExperimentalAutopilotLastRunRecall(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="stub-local",
        model="stub-model",
    )
    assert params == {
        "last_run_status": "max_turns",
        "last_run_reason": "turn_limit_reached",
        "last_run_provider": "stub-local",
        "last_run_model": "stub-model",
    }
    assert "turn_records" not in params
    assert "current_turn_index" not in params
    assert "ending_judgment" not in params


def test_experimental_ai_demo_last_run_copy_mapping_aligns_status_reason_and_runtime_wording() -> None:
    current_copy = web_app_route._build_experimental_autopilot_runtime_copy(
        subject_label="当前请求",
        status_label="达到轮数上限",
        reason_label="达到当前受控 one-shot demo run 的最大轮数上限。",
        provider_name="ollama_local",
        model="qwen3:14b",
    )
    recall_copy = web_app_route._build_experimental_autopilot_last_run_copy(
        web_app_route.ExperimentalAutopilotLastRunRecall(
            ending_status="max_turns",
            ending_reason="turn_limit_reached",
            provider_name="ollama_local",
            model="qwen3:14b",
        )
    )

    assert current_copy == web_app_route.ExperimentalAutopilotRuntimeCopy(
        status_text="当前请求状态：达到轮数上限",
        stop_reason_text="当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
        runtime_text="当前请求 runtime：provider：ollama_local / model：qwen3:14b",
    )
    assert recall_copy == web_app_route.ExperimentalAutopilotRuntimeCopy(
        status_text="上一轮状态：达到轮数上限",
        stop_reason_text="上一轮停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
        runtime_text="上一轮 runtime：provider：ollama_local / model：qwen3:14b",
    )


def test_experimental_ai_demo_observer_current_state_copy_reuses_current_request_runtime_wording() -> None:
    idle_copy = web_app_route._build_experimental_observer_current_state_copy()
    done_copy = web_app_route._build_experimental_observer_current_state_copy(
        run_result=web_app_route.ExperimentalOneShotRunResult(
            ending_status="max_turns",
            ending_reason="turn_limit_reached",
            max_turns=2,
            turn_records=[],
            kp_result=None,
            investigator_result=None,
            keeper_draft_result=None,
            visible_draft_result=None,
            current_turn_index=2,
            narrative_work_note_value="",
            keeper_turn_note_value="",
            visible_turn_note_value="",
            kp_turn_bridge=None,
            investigator_turn_bridge=None,
            keeper_draft_applied=False,
            visible_draft_applied=False,
        )
    )

    assert idle_copy == web_app_route.ExperimentalAutopilotRuntimeCopy(
        status_text="当前请求状态：尚未开始",
        stop_reason_text="",
        runtime_text="",
    )
    assert done_copy == web_app_route.ExperimentalAutopilotRuntimeCopy(
        status_text="当前请求状态：达到轮数上限",
        stop_reason_text="当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
        runtime_text="",
    )


def test_experimental_autonomous_session_loop_surface_reuses_runtime_phrase_source_and_stays_small() -> None:
    checkpoint = web_app_route.ExperimentalAutonomousSessionLoopCheckpoint(
        selected_investigator_id="investigator-1",
        current_turn_index=2,
        last_batch_max_turns=2,
        continuation_count=1,
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="ollama_local",
        model="qwen3:14b",
        keeper_turn_note_value="keeper continuity",
        visible_turn_note_value="visible continuity",
        previous_kp_payload={"summary": "KP 摘要"},
        previous_investigator_payload={"summary": "调查员摘要"},
        successful_turn_streak=2,
        previous_signature="sig",
    )

    surface = web_app_route._build_experimental_autonomous_session_loop_surface(
        checkpoint
    )

    assert web_app_route._experimental_autonomous_session_loop_can_continue(
        checkpoint
    ) is True
    assert surface == web_app_route.ExperimentalAutonomousSessionLoopSurface(
        phase="continuation_ready",
        badge_label="continuation ready",
        badge_tone="warn",
        loop_status_text="当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。",
        detail_text=(
            "继续时会从第 3 轮开始，并复用当前 internal-only continuity checkpoint；"
            "仍然是 request-bounded 响应，不是 background job system，也不是 history platform。"
        ),
        batch_status_text="上一段状态：达到轮数上限",
        batch_stop_reason_text="上一段停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
        batch_runtime_text="上一段 runtime：provider：ollama_local / model：qwen3:14b",
    )


def test_experimental_autonomous_session_loop_checkpoint_recap_copy_stays_single_entry_and_small() -> None:
    checkpoint = web_app_route.ExperimentalAutonomousSessionLoopCheckpoint(
        selected_investigator_id="investigator-1",
        current_turn_index=2,
        last_batch_max_turns=2,
        continuation_count=1,
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="ollama_local",
        model="qwen3:14b",
    )

    recap_copy = web_app_route._build_experimental_autonomous_session_loop_recap_copy(
        checkpoint
    )
    recap_html = (
        web_app_route._render_experimental_observer_session_loop_checkpoint_recap_row(
            checkpoint
        )
    )

    assert recap_copy == web_app_route.ExperimentalAutonomousSessionLoopRecapCopy(
        loop_status_text="当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。",
        continuation_count_text="已完成批次：第 1 段。",
        next_turn_text="下一段起点：第 3 轮。",
        batch_status_text="上一段状态：达到轮数上限",
        batch_stop_reason_text="上一段停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
    )
    assert 'id="experimental-demo-observer-session-loop-recap"' in recap_html
    assert "当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。" in recap_html
    assert "上一段状态：达到轮数上限" in recap_html
    assert "上一段停止原因：达到当前受控 one-shot demo run 的最大轮数上限。" in recap_html
    assert "已完成批次：第 1 段。" in recap_html
    assert "下一段起点：第 3 轮。" in recap_html
    assert (
        "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，"
        "不是 history system，也不是 background runtime。"
        in recap_html
    )
    assert "Turn 1" not in recap_html
    assert "finalized object" not in recap_html
    assert "private_notes" not in recap_html


def test_experimental_ai_demo_observer_subheader_boundary_wording_helper_stays_shared_and_tiny() -> None:
    recall_boundary = web_app_route._build_experimental_observer_subheader_boundary_text(
        focus_text="上一轮结果",
        single_entry_label="recall",
        excluded_surface_label="diagnostics dashboard",
    )
    checkpoint_boundary = (
        web_app_route._build_experimental_observer_subheader_boundary_text(
            focus_text="session continuation 上下文",
            single_entry_label="checkpoint recap",
            excluded_surface_label="background runtime",
        )
    )

    assert (
        recall_boundary
        == "observer subheader：只保留上一轮结果的 single-entry recall，不是 history system，也不是 diagnostics dashboard。"
    )
    assert (
        checkpoint_boundary
        == "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，不是 history system，也不是 background runtime。"
    )
    assert recall_boundary.startswith("observer subheader：只保留")
    assert checkpoint_boundary.startswith("observer subheader：只保留")
    assert "history system" in recall_boundary
    assert "history system" in checkpoint_boundary


def test_experimental_ai_demo_observer_header_recall_stays_single_entry_and_small() -> None:
    recall = web_app_route.ExperimentalAutopilotLastRunRecall(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="ollama_local",
        model="qwen3:14b",
    )
    recall_strip = web_app_route._build_experimental_observer_last_run_recall_strip(
        recall
    )
    recall_html = web_app_route._render_experimental_observer_last_run_recall_row(
        recall
    )

    assert recall_strip == web_app_route.ExperimentalObserverSubheaderStrip(
        element_id="experimental-demo-observer-last-run-recall",
        tag_label="last run",
        tag_tone="",
        item_texts=(
            "上一轮状态：达到轮数上限",
            "上一轮停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
            "上一轮 runtime：provider：ollama_local / model：qwen3:14b",
        ),
        boundary_text=(
            "observer subheader：只保留上一轮结果的 single-entry recall，不是 history system，"
            "也不是 diagnostics dashboard。"
        ),
    )
    assert recall_strip is not None
    assert recall_html == web_app_route._render_experimental_observer_subheader_strip(
        recall_strip
    )
    assert 'id="experimental-demo-observer-last-run-recall"' in recall_html
    assert "上一轮状态：达到轮数上限" in recall_html
    assert "上一轮停止原因：达到当前受控 one-shot demo run 的最大轮数上限。" in recall_html
    assert "上一轮 runtime：provider：ollama_local / model：qwen3:14b" in recall_html
    assert (
        "observer subheader：只保留上一轮结果的 single-entry recall，不是 history system，"
        "也不是 diagnostics dashboard。"
        in recall_html
    )
    assert "Turn 1" not in recall_html
    assert "finalized object" not in recall_html


def test_experimental_ai_demo_observer_subheader_shared_render_stays_tiny_and_single_entry() -> None:
    recall = web_app_route.ExperimentalAutopilotLastRunRecall(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="ollama_local",
        model="qwen3:14b",
    )
    checkpoint = web_app_route.ExperimentalAutonomousSessionLoopCheckpoint(
        selected_investigator_id="investigator-1",
        current_turn_index=2,
        last_batch_max_turns=2,
        continuation_count=1,
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        provider_name="ollama_local",
        model="qwen3:14b",
    )

    checkpoint_strip = (
        web_app_route._build_experimental_observer_session_loop_checkpoint_recap_strip(
            checkpoint
        )
    )
    cluster_html = web_app_route._render_experimental_observer_subheader_cluster(
        last_run_recall=recall,
        session_loop_checkpoint=checkpoint,
    )

    assert checkpoint_strip == web_app_route.ExperimentalObserverSubheaderStrip(
        element_id="experimental-demo-observer-session-loop-recap",
        tag_label="checkpoint recap",
        tag_tone="warn",
        item_texts=(
            "当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。",
            "上一段状态：达到轮数上限",
            "上一段停止原因：达到当前受控 one-shot demo run 的最大轮数上限。",
            "已完成批次：第 1 段。",
            "下一段起点：第 3 轮。",
        ),
        boundary_text=(
            "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，"
            "不是 history system，也不是 background runtime。"
        ),
    )
    assert checkpoint_strip is not None
    assert (
        web_app_route._render_experimental_observer_session_loop_checkpoint_recap_row(
            checkpoint
        )
        == web_app_route._render_experimental_observer_subheader_strip(
            checkpoint_strip
        )
    )
    assert 'id="experimental-demo-observer-subheader"' in cluster_html
    assert cluster_html.count('class="experimental-observer-recall-strip"') == 2
    assert 'id="experimental-demo-observer-last-run-recall"' in cluster_html
    assert 'id="experimental-demo-observer-session-loop-recap"' in cluster_html
    assert "上一轮 runtime：provider：ollama_local / model：qwen3:14b" in cluster_html
    assert "下一段起点：第 3 轮。" in cluster_html
    assert (
        "observer subheader：只保留上一轮结果的 single-entry recall，不是 history system，"
        "也不是 diagnostics dashboard。"
        in cluster_html
    )
    assert (
        "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，"
        "不是 history system，也不是 background runtime。"
        in cluster_html
    )
    assert cluster_html.count("observer subheader：只保留") == 2
    assert "Turn 1" not in cluster_html
    assert "finalized object" not in cluster_html
    assert "private_notes" not in cluster_html


def test_web_app_experimental_ai_demo_page_can_recall_last_autopilot_run_near_current_token_surface(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(
        f"/app/sessions/{session_id}/experimental-ai-demo"
        "?last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3:14b"
    )

    assert response.status_code == 200
    html = response.text
    assert 'id="experimental-demo-last-run-token-history"' in html
    assert 'id="experimental-demo-observer-subheader"' in html
    assert 'id="experimental-demo-observer-last-run-recall"' in html
    assert 'id="experimental-demo-observer-session-loop-recap"' not in html
    assert "Last Supervised Run Recall" in html
    assert html.count("上一轮状态：达到轮数上限") == 2
    assert html.count("上一轮停止原因：达到当前受控 one-shot demo run 的最大轮数上限。") == 2
    assert html.count("上一轮 runtime：provider：ollama_local / model：qwen3:14b") == 2
    assert (
        "observer subheader：只保留上一轮结果的 single-entry recall，不是 history system，"
        "也不是 diagnostics dashboard。"
        in html
    )
    assert (
        "只保留最近一次 supervised draft run 的 very small recall，不是 full runtime history，也不是 diagnostics dashboard。"
        in html
    )
    assert html.index('id="experimental-demo-last-run-token-history"') < html.index(
        'id="experimental-demo-one-shot-control"'
    )
    assert html.index('id="experimental-demo-observer-last-run-recall"') > html.index(
        'id="experimental-demo-observer"'
    )


def test_web_app_experimental_ai_demo_launcher_entry_redirects_to_latest_session_demo(
    client: TestClient,
) -> None:
    latest_session_id = _start_keeper_dashboard_session(client)
    older_session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, latest_session_id)

    response = client.get("/app/experimental-ai-demo", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/app/sessions/{latest_session_id}/experimental-ai-demo"
    )
    assert response.headers["location"] != (
        f"/app/sessions/{older_session_id}/experimental-ai-demo"
    )


def test_web_app_experimental_ai_demo_launcher_entry_falls_back_to_sessions_index_without_session(
    client: TestClient,
) -> None:
    response = client.get("/app/experimental-ai-demo", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/app/sessions"


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_redirects_to_setup_without_session(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/app/setup?demo_boot=1"


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_preserves_last_run_recall_when_redirecting_to_setup(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo"
        "?demo_boot=1"
        "&last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3:14b",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == (
        "/app/setup?demo_boot=1"
        "&last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3%3A14b"
    )


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_fresh_redirects_to_setup_without_session(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1&fresh=1",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/app/setup?demo_boot=1&fresh=1"


def test_web_app_experimental_ai_demo_launcher_entry_live_beta_preserves_midnight_archive_targeting(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1&live_beta=1&scenario_template=midnight_archive",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert (
        response.headers["location"]
        == "/app/setup?demo_boot=1&fresh=1&live_beta=1&scenario_template=midnight_archive"
    )


def test_web_app_experimental_ai_demo_launcher_entry_live_beta_redirects_to_fresh_setup_with_recall(
    client: TestClient,
) -> None:
    response = client.get(
        "/app/experimental-ai-demo"
        "?demo_boot=1"
        "&live_beta=1"
        "&last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3:14b",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == (
        "/app/setup?demo_boot=1"
        "&fresh=1"
        "&live_beta=1"
        "&last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3%3A14b"
    )


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_falls_back_to_setup_without_reusable_demo_session(
    client: TestClient,
) -> None:
    _start_keeper_dashboard_session(client)

    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/app/setup?demo_boot=1"


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_fresh_bypasses_recent_demo_session_reuse(
    client: TestClient,
) -> None:
    demo_create_response = client.post(
        "/app/setup",
        data={
            "keeper_name": "内部演示KP",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "演示调查员",
        },
        follow_redirects=False,
    )
    assert demo_create_response.status_code == 303

    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1&fresh=1",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/app/setup?demo_boot=1&fresh=1"


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_reuses_recent_demo_session_before_newer_non_demo_session(
    client: TestClient,
) -> None:
    demo_create_response = client.post(
        "/app/setup",
        data={
            "keeper_name": "内部演示KP",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "演示调查员",
        },
        follow_redirects=False,
    )
    assert demo_create_response.status_code == 303
    demo_session_location = demo_create_response.headers["location"]
    demo_session_id = demo_session_location.rsplit("/", 1)[-1]

    non_demo_session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, non_demo_session_id)

    response = client.get(
        "/app/experimental-ai-demo?demo_boot=1",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/app/sessions/{demo_session_id}/experimental-ai-demo"
        "?demo_boot=1#experimental-demo-one-shot-control"
    )
    assert response.headers["location"] != (
        f"/app/sessions/{non_demo_session_id}/experimental-ai-demo"
        "?demo_boot=1#experimental-demo-one-shot-control"
    )


def test_web_app_experimental_ai_demo_launcher_entry_demo_boot_reuse_preserves_last_run_recall(
    client: TestClient,
) -> None:
    demo_create_response = client.post(
        "/app/setup",
        data={
            "keeper_name": "内部演示KP",
            "playtest_group": web_app_route.DEMO_BOOT_PLAYTEST_GROUP,
            "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "演示调查员",
        },
        follow_redirects=False,
    )
    assert demo_create_response.status_code == 303
    demo_session_location = demo_create_response.headers["location"]
    demo_session_id = demo_session_location.rsplit("/", 1)[-1]

    response = client.get(
        "/app/experimental-ai-demo"
        "?demo_boot=1"
        "&last_run_status=success"
        "&last_run_reason=completed_demo_arc"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3:14b",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == (
        f"/app/sessions/{demo_session_id}/experimental-ai-demo"
        "?demo_boot=1"
        "&last_run_status=success"
        "&last_run_reason=completed_demo_arc"
        "&last_run_provider=ollama_local"
        "&last_run_model=qwen3%3A14b"
        "#experimental-demo-one-shot-control"
    )


def test_keeper_compressed_context_builder_stays_short_and_secret_safe(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    service = client.app.state.session_service
    session, keeper_view, _, _ = service.get_keeper_workspace(session_id)
    runtime_assistance = service.get_keeper_runtime_assistance(keeper_view=keeper_view)
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=keeper_view,
        runtime_assistance=runtime_assistance,
        narrative_work_note="先把账房里的旧账册、潮气和秦老板的反应压成一条开场说明。",
    )
    compressed_context = service.build_keeper_compressed_context_from_context_pack(context_pack)

    serialized_pack = str(context_pack.model_dump(mode="json"))
    serialized_compressed = str(compressed_context.model_dump(mode="json"))

    assert compressed_context.situation_summary
    assert compressed_context.immediate_pressures
    assert compressed_context.next_focus
    assert len(serialized_compressed) < len(serialized_pack)
    assert "private_notes" not in serialized_compressed
    assert "secret_state_refs" not in serialized_compressed
    assert "participants" not in serialized_compressed


def test_web_app_experimental_ai_demo_run_keeps_kp_and_investigator_inputs_isolated(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/run",
        data={"investigator_id": "investigator-1"},
    )

    assert response.status_code == 200
    html = response.text
    assert "AI KP + AI Investigator Demo Harness" in html
    assert "Local Web App Shell" in html
    assert 'id="experimental-demo-shell-identity"' in html
    assert "已生成第 1 轮 isolated experimental AI demo 输出" in html
    assert "AI KP Demo Output" in html
    assert "AI KP 剧情支架提案" in html
    assert "AI KP 输入来源" in html
    assert "本次 AI KP 实验输出仅基于 keeper-side Compressed Context 与最多 3 条近期事件摘要。" in html
    assert "AI Investigator Demo Output" in html
    assert "AI Investigator 行动提案" in html
    assert "AI Investigator 输入来源" in html
    assert "本次 AI investigator 实验输出只基于所选调查员的可见状态摘要。" in html
    assert "本轮 continuity 来源" not in html
    assert "不含 keeper-only 信息" in html
    assert "experimental / non-authoritative" in html
    assert "为下一轮补充上一轮实际结果 / Keeper 采纳情况" in html
    assert "当前页实验评估" in html
    assert "AI KP：scene framing 连贯性" in html
    assert 'action="/app/sessions/' in html
    assert 'name="narrative_work_note"' in html
    assert 'name="evaluation_label"' in html
    assert 'name="evaluation_note"' in html
    assert 'name="keeper_turn_outcome_note"' in html
    assert 'name="visible_turn_outcome_note"' in html
    assert 'name="current_turn_index" value="1"' in html
    assert len(fake_service.requests) == 2
    kp_request = fake_service.requests[0]
    investigator_request = fake_service.requests[1]
    assert kp_request.workspace_key == "experimental_ai_kp_demo"
    assert kp_request.task_key == "demo_loop"
    assert "compressed_context" in kp_request.context
    assert "recent_event_lines" in kp_request.context
    assert "private_notes" not in str(kp_request.context)
    assert "secret_state_refs" not in str(kp_request.context)
    assert "participants" not in str(kp_request.context)
    assert investigator_request.workspace_key == "experimental_ai_investigator_demo"
    assert investigator_request.task_key == "demo_loop"
    assert investigator_request.context["viewer"]["actor_id"] == "investigator-1"
    assert investigator_request.context["session"]["current_scene"] == "旅店账房"
    assert investigator_request.context["visible_clues"]
    assert investigator_request.context["recent_events"]
    assert "compressed_context" not in investigator_request.context
    assert "context_pack" not in investigator_request.context
    serialized_investigator_context = str(investigator_request.context)
    assert "private_notes" not in serialized_investigator_context
    assert "secret_state_refs" not in serialized_investigator_context
    assert "own_private_state" not in serialized_investigator_context
    assert "keeper_workflow" not in serialized_investigator_context
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_react_shell_bootstrap_fail_closes_when_llamacpp_provider_is_configured(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    client.app.state.local_llm_service = LocalLLMService(
        LlamaCppLocalLLMProvider(
            base_url="http://127.0.0.1:8080/v1",
            model="qwen3-14b-q4_k_m.gguf",
        ),
        configured_provider_kind="llamacpp",
        enabled=True,
    )
    before_snapshot = _get_snapshot(client, session_id)

    with patch(
        "coc_runner.application.local_llm_service.httpx.get",
        return_value=_HTTPChatResponse(
            {"data": [{"id": "qwen3-14b-q4_k_m.gguf"}]}
        ),
    ):
        response = client.post(
            f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/live-playthrough",
            data={
                "demo_boot": "1",
                "investigator_id": "investigator-1",
                "max_turns": "2",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["runtime"]["provider_kind"] == "llamacpp"
    assert payload["runtime"]["provider_name"] == "llama_cpp_local"
    assert payload["runtime"]["endpoint_reachable"] is True
    assert payload["runtime"]["model_available"] is True
    assert payload["runtime"]["live_playthrough_allowed"] is False
    assert payload["runtime"]["gate_status"] == "provider_unsupported"
    assert (
        payload["runtime"]["status_text"]
        == "当前 backend 不是 Ollama 主线。llama_cpp_local 仍按本地 backend 处理。"
    )
    assert (
        payload["runtime"]["detail_text"]
        == "当前 llama.cpp backend 已连通且目标模型可见。supervised preview 仍保持 fail closed。"
    )
    assert (
        payload["notice"]
        == "已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。"
    )
    assert (
        payload["runtime"]["gate_text"]
        == "supervised preview 当前未开放。当前 llama.cpp 仍只是 future seam。"
    )
    assert "如果只是验证 future seam，可继续保留 llama.cpp 配置" in payload["runtime"]["guidance_text"]
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_react_shell_bootstrap_fail_closes_when_openai_compatible_provider_is_configured(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    client.app.state.local_llm_service = LocalLLMService(
        local_llm_service_module.OpenAICompatibleLocalLLMProvider(
            base_url="http://127.0.0.1:12345/v1",
            model="stub-openai-model",
        ),
        configured_provider_kind="openai_compatible",
        enabled=True,
    )
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/live-playthrough",
        data={
            "demo_boot": "1",
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["runtime"]["provider_kind"] == "openai_compatible"
    assert payload["runtime"]["provider_name"] == "openai_compatible_local"
    assert payload["runtime"]["live_playthrough_allowed"] is False
    assert payload["runtime"]["gate_status"] == "provider_unsupported"
    assert (
        payload["runtime"]["status_text"]
        == "当前 backend 不是 Ollama 主线。openai_compatible_local 仍按本地 backend 处理。"
    )
    assert (
        payload["runtime"]["detail_text"]
        == "当前 backend 仍走非 Ollama 路径。readiness gate 不会把它伪装成 real-Ollama 成功链。"
    )
    assert (
        payload["runtime"]["gate_text"]
        == "supervised preview 当前未开放。当前 provider 不是受控本地 Ollama。"
    )
    assert (
        payload["runtime"]["guidance_text"]
        == "如果要走 real-Ollama 成功链，请把本地 provider 切到 Ollama 并保留现有 restriction contract。"
    )
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_run_can_use_ollama_service_on_controlled_path(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    recorded_calls: list[dict[str, object]] = []

    def _fake_post(url: str, **kwargs):
        payload = kwargs["json"]
        recorded_calls.append(
            {
                "url": url,
                "headers": kwargs["headers"],
                "json": payload,
                "timeout": kwargs["timeout"],
            }
        )
        user_prompt = payload["messages"][1]["content"]
        if "isolated experimental AI KP demo harness" in user_prompt:
            content = {
                "title": "AI KP 剧情支架提案",
                "summary": "这是 experimental / non-authoritative 的 AI KP 候选叙事输出。",
                "bullets": ["先立起账房压迫感。"],
                "suggested_questions": ["是否先让老板回避 204 房登记？"],
                "draft_text": "KP 可先用潮气、旧账册和老板的短暂失态开场。",
                "source_context_label": "基于当前 keeper-side compressed context 与近期事件摘要。",
                "safety_notes": ["不会自动推进剧情。"],
            }
        elif "isolated experimental AI investigator demo harness" in user_prompt:
            content = {
                "title": "AI Investigator 行动提案",
                "summary": "这是 experimental / non-authoritative 的调查员行动提案。",
                "bullets": ["先确认账册缺页编号。"],
                "suggested_questions": ["老板为何回避 204 房？"],
                "draft_text": "调查员会先追问账册缺页和 204 房登记。",
                "source_context_label": "基于林舟的可见状态摘要。",
                "safety_notes": ["只基于可见信息。"],
            }
        else:  # pragma: no cover - defensive test guard
            raise AssertionError(user_prompt)
        return _HTTPChatResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(content, ensure_ascii=False)
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(local_llm_service_module.httpx, "post", _fake_post)
    client.app.state.local_llm_service = LocalLLMService(
        OllamaLocalLLMProvider(
            base_url="http://127.0.0.1:11434",
            model="qwen2.5:7b",
            timeout_seconds=12.5,
        ),
        enabled=True,
        max_output_tokens=1200,
    )
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/run",
        data={"investigator_id": "investigator-1"},
    )

    assert response.status_code == 200
    html = response.text
    assert "AI KP 剧情支架提案" in html
    assert "AI Investigator 行动提案" in html
    assert len(recorded_calls) == 2
    assert all(
        call["url"] == "http://127.0.0.1:11434/v1/chat/completions"
        for call in recorded_calls
    )
    assert all(call["timeout"] == 12.5 for call in recorded_calls)
    assert all(call["json"]["max_tokens"] == 700 for call in recorded_calls)
    assert all(call["json"]["temperature"] == 0.2 for call in recorded_calls)
    assert all("Authorization" not in call["headers"] for call in recorded_calls)
    assert '"keeper_only_explanatory_text"' not in html
    assert "private_notes" not in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_next_turn_uses_page_local_continuity_bridge_without_secret_leak(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    first_response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/run",
        data={"investigator_id": "investigator-1"},
    )

    assert first_response.status_code == 200

    second_response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/run",
        data={
            "investigator_id": "investigator-1",
            "current_turn_index": "1",
            "previous_kp_title": "AI KP 剧情支架提案",
            "previous_kp_summary": "这是 experimental / non-authoritative 的 AI KP 候选叙事输出。",
            "previous_kp_draft_excerpt": "KP 可先用潮气、旧账册和老板的短暂失态开场。",
            "previous_investigator_title": "AI Investigator 行动提案",
            "previous_investigator_summary": "这是 experimental / non-authoritative 的调查员行动提案。",
            "previous_investigator_draft_excerpt": "调查员会先盯住账册缺页和住客编号。",
            "keeper_turn_outcome_note": "Keeper 实际采纳了老板先否认、再对 204 房登记表现回避，并把压力推进到二楼脚步声。",
            "visible_turn_outcome_note": "老板回避 204 房登记，调查员注意到账册缺页和二楼脚步声。",
        },
    )

    assert second_response.status_code == 200
    html = second_response.text
    assert "已生成第 2 轮 isolated experimental AI demo 输出" in html
    assert "页内 continuity bridge" in html
    assert html.count("本轮 continuity 来源") == 2
    assert "本轮已参考上一轮 continuity bridge。" in html
    assert "已纳入 keeper-side continuity note。" in html
    assert "已纳入公开可见 continuity note。" in html
    assert "本轮已参考上一轮公开 continuity bridge。" in html
    assert "输入只含当前页公开可见 continuity 摘要，不含 keeper-side continuity。" in html
    assert 'name="current_turn_index" value="2"' in html
    assert len(fake_service.requests) == 4
    kp_request = fake_service.requests[2]
    investigator_request = fake_service.requests[3]
    assert kp_request.workspace_key == "experimental_ai_kp_demo"
    assert investigator_request.workspace_key == "experimental_ai_investigator_demo"
    assert kp_request.context["turn_bridge"]["previous_turn_index"] == 1
    assert kp_request.context["turn_bridge"]["keeper_adoption_and_outcome_note"].startswith("Keeper 实际采纳了")
    assert kp_request.context["turn_bridge"]["public_outcome_note"].startswith("老板回避 204 房登记")
    assert kp_request.context["turn_bridge"]["previous_ai_kp"]["title"] == "AI KP 剧情支架提案"
    assert kp_request.context["turn_bridge"]["previous_ai_investigator"]["title"] == "AI Investigator 行动提案"
    assert investigator_request.context["turn_bridge"]["previous_turn_index"] == 1
    assert investigator_request.context["turn_bridge"]["public_outcome_note"].startswith("老板回避 204 房登记")
    serialized_investigator_context = str(investigator_request.context)
    assert "keeper_adoption_and_outcome_note" not in serialized_investigator_context
    assert "Keeper 实际采纳了" not in serialized_investigator_context
    assert "compressed_context" not in serialized_investigator_context
    assert "private_notes" not in serialized_investigator_context
    assert "secret_state_refs" not in serialized_investigator_context
    assert "Keeper 实际采纳了老板先否认" not in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_result_page_can_trigger_continuity_bridge_drafting(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/run",
        data={"investigator_id": "investigator-1"},
    )

    assert response.status_code == 200
    html = response.text
    assert 'formaction="/app/sessions/' in html
    assert '/experimental-ai-demo/draft-continuity"' in html
    assert "起草 continuity bridge 草稿" in html
    assert 'name="current_kp_result_json"' in html
    assert 'name="current_investigator_result_json"' in html
    assert 'name="narrative_work_note"' in html
    assert 'name="keeper_turn_outcome_note"' in html
    assert 'name="visible_turn_outcome_note"' in html
    assert "keeper draft 起草来源" not in html
    assert "visible draft 起草来源" not in html
    assert "运行 self-play 预演链" in html
    assert len(fake_service.requests) == 2


def test_web_app_experimental_ai_demo_self_play_preview_runs_ordered_chain_and_prefills_dual_drafts(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/self-play-preview",
        data={
            "investigator_id": "investigator-1",
            "current_turn_index": "1",
            "previous_kp_title": "AI KP 剧情支架提案",
            "previous_kp_summary": "这是 experimental / non-authoritative 的 AI KP 候选叙事输出。",
            "previous_kp_draft_excerpt": "KP 可先用潮气、旧账册和老板的短暂失态开场。",
            "previous_investigator_title": "AI Investigator 行动提案",
            "previous_investigator_summary": "这是 experimental / non-authoritative 的调查员行动提案。",
            "previous_investigator_draft_excerpt": "调查员会先盯住账册缺页和住客编号。",
            "keeper_turn_outcome_note": "Keeper 实际采纳了老板先否认、再对 204 房登记表现回避，并把压力推进到二楼脚步声。",
            "visible_turn_outcome_note": "老板回避 204 房登记，调查员注意到账册缺页和二楼脚步声。",
            "evaluation_label": "self-play preview / continuity 写法 2",
            "evaluation_note": "观察一次点击串联后的连续性是否更顺。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "已串行预演第 2 轮 self-play preview chain，并将 dual continuity drafts 回填到当前页 textarea；仍需 Keeper 人工审阅，不会自动提交或继续下一轮。" in html
    assert "Self-play Orchestration Preview" in html
    assert "Step 1 · AI KP preview" in html
    assert "Step 2 · AI investigator preview" in html
    assert "Step 3 · keeper continuity draft" in html
    assert "Step 4 · visible continuity draft" in html
    assert "来源：直接运行自 experimental AI KP demo block。" in html
    assert "来源：直接运行自 experimental AI investigator demo block。" in html
    assert "来源：直接运行自 experimental keeper continuity drafting block。" in html
    assert "来源：直接运行自 experimental visible continuity drafting block。" in html
    assert html.count("说明：这是当前页 orchestration preview step，不是已执行结果。") == 4
    assert f'data-adopt-target="experimental-narrative-work-note-{session_id}"' in html
    assert f'data-adopt-target="experimental-keeper-turn-outcome-note-{session_id}"' in html
    assert f'data-adopt-target="experimental-visible-turn-outcome-note-{session_id}"' in html
    assert "当前 handoff 目标：当前页 narrative_work_note。" in html
    assert "preview 完成后已回填该 textarea；如需用当前预演版本覆盖 working text，可重新带入。" in html
    assert "keeper draft 起草来源" in html
    assert "visible draft 起草来源" in html
    assert "已填入 keeper continuity bridge 草稿；仍需人工审阅、修改或清空。" in html
    assert "已填入公开 continuity bridge 草稿；仍需人工审阅、修改或清空。" in html
    assert "Keeper 暂定保留账册缺页、老板回避和二楼脚步声作为下一轮内部 continuity" in html
    assert "调查员目前只确认了账册缺页、老板回避和二楼脚步声" in html
    assert 'name="current_narrative_work_note" value=""' in html
    assert 'name="current_turn_index" value="2"' in html
    assert "生成下一轮实验回合" in html
    assert len(fake_service.requests) == 4
    kp_request = fake_service.requests[0]
    investigator_request = fake_service.requests[1]
    keeper_draft_request = fake_service.requests[2]
    visible_draft_request = fake_service.requests[3]
    assert kp_request.workspace_key == "experimental_ai_kp_demo"
    assert investigator_request.workspace_key == "experimental_ai_investigator_demo"
    assert keeper_draft_request.workspace_key == "experimental_ai_keeper_continuity_draft"
    assert visible_draft_request.workspace_key == "experimental_ai_visible_continuity_draft"
    assert kp_request.context["turn_bridge"]["previous_turn_index"] == 1
    assert kp_request.context["turn_bridge"]["keeper_adoption_and_outcome_note"].startswith("Keeper 实际采纳了")
    assert kp_request.context["turn_bridge"]["public_outcome_note"].startswith("老板回避 204 房登记")
    assert "compressed_context" not in investigator_request.context
    serialized_investigator_context = str(investigator_request.context)
    assert "private_notes" not in serialized_investigator_context
    assert "secret_state_refs" not in serialized_investigator_context
    assert "keeper_workflow" not in serialized_investigator_context
    assert "compressed_context" in keeper_draft_request.context
    assert "current_ai_kp_output" in keeper_draft_request.context
    assert "current_ai_investigator_output" in keeper_draft_request.context
    assert keeper_draft_request.context["evaluation_hint"]["label"] == "self-play preview / continuity 写法 2"
    assert "compressed_context" not in visible_draft_request.context
    assert "current_ai_kp_output" not in visible_draft_request.context
    serialized_visible_context = str(visible_draft_request.context)
    assert "private_notes" not in serialized_visible_context
    assert "secret_state_refs" not in serialized_visible_context
    assert "keeper_workflow" not in serialized_visible_context
    assert "Keeper 实际采纳了" not in serialized_visible_context
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_preview_narrative_handoff_stays_manual_and_page_local(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)
    manual_note = "手工 narrative 备注：先压潮气和旧账册，再把压力推向 204 房。"

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/self-play-preview",
        data={
            "investigator_id": "investigator-1",
            "narrative_work_note": manual_note,
        },
    )

    assert response.status_code == 200
    html = response.text
    assert 'name="narrative_work_note"' in html
    narrative_section = html.split(
        f'id="experimental-narrative-work-note-{session_id}"',
        1,
    )[1].split("</textarea>", 1)[0]
    assert manual_note in narrative_section
    assert "KP 可先用潮气、旧账册和老板的短暂失态开场，再把压力推向缺页登记。" not in narrative_section
    assert "KP 可先用潮气、旧账册和老板的短暂失态开场，再把压力推向缺页登记。" in html
    assert (
        f'name="current_narrative_work_note" value="{manual_note}"'
        in html
    )
    assert f'data-adopt-target="experimental-narrative-work-note-{session_id}"' in html
    for llm_request in fake_service.requests:
        assert manual_note not in str(llm_request.context)
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_can_finish_with_demo_success_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "6",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "One-click Bounded Supervised Draft Run" in html
    assert "Single-screen KP Workspace" in html
    assert 'id="experimental-demo-primary-workspace"' in html
    assert 'id="experimental-demo-autopilot-token-surface"' in html
    assert 'data-autopilot-token-phase="done"' in html
    assert ">done</span>" in html
    assert "当前请求状态：成功" in html
    assert 'id="experimental-demo-autopilot-stop-reason"' in html
    assert (
        "当前请求已完成；如果你想放弃这次结果，请直接点击“启动全新 Demo”重新开始。"
        in html
    )
    assert 'id="experimental-demo-autopilot-runtime-text"' in html
    assert "当前请求 runtime：provider：stub-local / model：stub-model" in html
    assert 'name="last_run_status" value="success"' in html
    assert 'name="last_run_reason" value="completed_demo_arc"' in html
    assert 'name="last_run_provider" value="stub-local"' in html
    assert 'name="last_run_model" value="stub-model"' in html
    assert (
        'href="/app/setup?demo_boot=1&amp;last_run_status=success&amp;last_run_reason=completed_demo_arc&amp;last_run_provider=stub-local&amp;last_run_model=stub-model"'
        in html
    )
    assert (
        'href="/app/experimental-ai-demo?demo_boot=1&amp;last_run_status=success&amp;last_run_reason=completed_demo_arc&amp;last_run_provider=stub-local&amp;last_run_model=stub-model"'
        in html
    )
    assert (
        'href="/app/setup?demo_boot=1&amp;fresh=1&amp;last_run_status=success&amp;last_run_reason=completed_demo_arc&amp;last_run_provider=stub-local&amp;last_run_model=stub-model"'
        in html
    )
    assert "bounded supervised draft run 已结束：成功。" in html
    assert "结束状态：成功。" in html
    assert "结束原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。" in html
    assert "Scenario Preset Ending Judge" in html
    assert "Supervised Draft Observer" in html
    assert "模式：bounded one-shot supervised draft run" in html
    assert "当前只显示 4 个代表性 internal helper object" in html
    assert "最近一轮内部快照" in html
    assert 'id="experimental-demo-observer-chain"' in html
    assert 'id="experimental-demo-observer-chain" class="assistant-source-echo experimental-collapsible-block" open' not in html
    assert 'id="experimental-demo-observer-turn-history"' in html
    assert 'id="experimental-demo-observer-turn-history" class="assistant-source-echo experimental-collapsible-block" open' not in html
    assert "按轮内部快照" in html
    assert "第 1 轮快照" in html
    assert "第 2 轮快照" in html
    assert "第 3 轮快照" in html
    assert "轮次阶段：结束轮" in html
    assert "finalized object：turn_memo" in html
    assert "finalized 摘要：整理为当前轮 finalized memo：" in html
    assert "finalized object：input_pin_focus" not in html
    assert "当前请求停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。" in html
    assert (
        html.count("当前请求停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。")
        == 4
    )
    assert "种子上下文" in html
    assert "跟进提示" in html
    assert "执行意图" in html
    assert "Memo 输入" in html
    assert "场景 preset：雾港旅店的低语（scenario.whispering_guesthouse）" in html
    assert "场景结局判定：明确成功。" in html
    assert "ending judgment：明确成功" in html
    assert (
        "ending reason：run 已从账房记录推进到地窖入口级别的异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。"
        in html
    )
    assert (
        "ending recap：这次雾港旅店 demo 最终从账房缺页和 204 房异常一路推进到地窖门前异味，形成了一个足以指向封死地窖入口的收尾。"
        in html
    )
    assert "共自动运行 3 轮 / 最大 6 轮。" in html
    assert 'id="experimental-demo-run-transcript"' in html
    assert 'id="experimental-demo-run-transcript" class="assistant-source-echo experimental-collapsible-block" open' not in html
    assert "Turn 1" in html
    assert "Turn 2" in html
    assert "Turn 3" in html
    assert "最终 keeper continuity" in html
    assert "最终 visible continuity" in html
    assert "不会写入 authoritative state" in html
    assert len(fake_service.requests) == 12
    assert [request.workspace_key for request in fake_service.requests] == [
        "experimental_ai_kp_demo",
        "experimental_ai_investigator_demo",
        "experimental_ai_keeper_continuity_draft",
        "experimental_ai_visible_continuity_draft",
        "experimental_ai_kp_demo",
        "experimental_ai_investigator_demo",
        "experimental_ai_keeper_continuity_draft",
        "experimental_ai_visible_continuity_draft",
        "experimental_ai_kp_demo",
        "experimental_ai_investigator_demo",
        "experimental_ai_keeper_continuity_draft",
        "experimental_ai_visible_continuity_draft",
    ]
    for llm_request in fake_service.requests:
        serialized_context = str(llm_request.context)
        if llm_request.workspace_key in {
            "experimental_ai_investigator_demo",
            "experimental_ai_visible_continuity_draft",
        }:
            assert "private_notes" not in serialized_context
            assert "secret_state_refs" not in serialized_context
            assert "keeper_workflow" not in serialized_context
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_stops_at_turn_limit_when_demo_arc_not_complete(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert 'id="experimental-demo-autopilot-token-surface"' in html
    assert 'data-autopilot-token-phase="done"' in html
    assert ">done</span>" in html
    assert "当前请求状态：达到轮数上限" in html
    assert (
        "当前请求已完成；如果你想放弃这次结果，请直接点击“启动全新 Demo”重新开始。"
        in html
    )
    assert "当前请求 runtime：provider：stub-local / model：stub-model" in html
    assert 'name="last_run_status" value="max_turns"' in html
    assert 'name="last_run_reason" value="turn_limit_reached"' in html
    assert 'name="last_run_provider" value="stub-local"' in html
    assert 'name="last_run_model" value="stub-model"' in html
    assert "bounded supervised draft run 已结束：达到轮数上限。" in html
    assert "Supervised Draft Observer" in html
    assert "模式：bounded one-shot supervised draft run" in html
    assert html.count("当前请求状态：达到轮数上限") == 2
    assert html.count("当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。") == 4
    assert "按轮内部快照" in html
    assert "第 1 轮快照" in html
    assert "第 2 轮快照" in html
    assert "finalized object：turn_memo" in html
    assert "finalized 摘要：整理为当前轮 finalized memo：" in html
    assert "finalized object：input_advance_focus" not in html
    assert "当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。" in html
    assert "结束状态：达到轮数上限。" in html
    assert "结束原因：达到当前受控 one-shot demo run 的最大轮数上限。" in html
    assert "场景结局判定：部分成功。" in html
    assert "ending judgment：部分成功" in html
    assert (
        "ending reason：调查已经把旅店疑点推进到账房记录、204 房或更深一层的异常，但在轮数上限前没有完成更明确的收束，因此按部分成功解释。"
        in html
    )
    assert (
        "ending recap：这次雾港旅店 demo 已经把疑点从账房推进到旅店异常链上，但仍在真正收尾前被轮数上限截住。"
        in html
    )
    assert "共自动运行 2 轮 / 最大 2 轮。" in html
    assert len(fake_service.requests) == 8
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_session_loop_checkpoint_survives_refresh_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    run_response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert run_response.status_code == 200
    run_html = run_response.text
    assert 'id="experimental-demo-session-loop-surface"' in run_html
    assert 'id="experimental-demo-observer-session-loop-recap"' in run_html
    assert "Bounded Supervised Session Loop" in run_html
    assert "当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。" in run_html
    assert "已完成批次：第 1 段。" in run_html
    assert "下一段起点：第 3 轮。" in run_html
    assert "上一段状态：达到轮数上限" in run_html
    assert "上一段停止原因：达到当前受控 one-shot demo run 的最大轮数上限。" in run_html
    assert (
        "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，"
        "不是 history system，也不是 background runtime。"
        in run_html
    )
    assert (
        f'action="/app/sessions/{session_id}/experimental-ai-demo/continue-bounded-session"'
        in run_html
    )
    assert "不会后台续跑，也不会写入 authoritative state。" in run_html

    refresh_response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo")

    assert refresh_response.status_code == 200
    refresh_html = refresh_response.text
    assert 'id="experimental-demo-session-loop-surface"' in refresh_html
    assert 'id="experimental-demo-observer-subheader"' in refresh_html
    assert 'id="experimental-demo-observer-session-loop-recap"' in refresh_html
    assert "当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。" in refresh_html
    assert "已完成批次：第 1 段。" in refresh_html
    assert "下一段起点：第 3 轮。" in refresh_html
    assert "上一段 runtime：provider：stub-local / model：stub-model" in refresh_html
    assert (
        "request-bounded 响应，不是 background job system，也不是 history platform。"
        in refresh_html
    )
    investigator_response = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_response.status_code == 200
    investigator_html = investigator_response.text
    assert "Bounded Supervised Session Loop" not in investigator_html
    assert 'id="experimental-demo-session-loop-surface"' not in investigator_html
    assert 'id="experimental-demo-observer-subheader"' not in investigator_html
    assert 'id="experimental-demo-observer-session-loop-recap"' not in investigator_html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_observer_header_can_show_last_run_recall_and_checkpoint_recap_together(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    first_batch = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert first_batch.status_code == 200
    response = client.get(
        f"/app/sessions/{session_id}/experimental-ai-demo"
        "?last_run_status=max_turns"
        "&last_run_reason=turn_limit_reached"
        "&last_run_provider=stub-local"
        "&last_run_model=stub-model"
    )

    assert response.status_code == 200
    html = response.text
    assert 'id="experimental-demo-observer-subheader"' in html
    assert 'id="experimental-demo-observer-last-run-recall"' in html
    assert 'id="experimental-demo-observer-session-loop-recap"' in html
    assert "上一轮状态：达到轮数上限" in html
    assert "当前 loop 状态：第 1 段 bounded batch 已到达边界，可继续第 2 段。" in html
    assert "下一段起点：第 3 轮。" in html
    assert html.index('id="experimental-demo-observer-session-loop-recap"') > html.index(
        'id="experimental-demo-observer-last-run-recall"'
    )
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_continue_bounded_session_advances_from_checkpoint_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    first_batch = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert first_batch.status_code == 200
    continue_response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/continue-bounded-session",
        data={"max_turns": "2"},
    )

    assert continue_response.status_code == 200
    html = continue_response.text
    assert "已基于当前 session loop checkpoint 继续第 2 段 bounded batch。" in html
    assert 'id="experimental-demo-observer-subheader"' in html
    assert 'id="experimental-demo-observer-session-loop-recap"' in html
    assert "当前请求状态：成功" in html
    assert "共自动运行 1 轮 / 最大 2 轮。" in html
    assert "Turn 3" in html
    assert "第 3 轮快照" in html
    assert "Turn 1" not in html
    assert "第 1 轮快照" not in html
    assert "当前 loop 状态：第 2 段 bounded batch 已收尾；当前 session 暂无继续入口。" in html
    assert "已完成批次：第 2 段。" in html
    assert "当前 session 已推进到第 3 轮。" in html
    assert "当前收尾轮次：第 3 轮。" in html
    assert "上一段状态：成功" in html
    assert "上一段停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。" in html
    assert (
        "observer subheader：只保留session continuation 上下文的 single-entry checkpoint recap，"
        "不是 history system，也不是 background runtime。"
        in html
    )
    assert 'id="experimental-demo-session-loop-continue"' not in html
    assert len(fake_service.requests) == 12
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_live_playthrough_advances_from_checkpoint_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    first_batch = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert first_batch.status_code == 200
    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/live-playthrough",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "已从当前 session loop checkpoint 接续，supervised review playthrough preview 已连续运行 1 段 bounded batch，并收束为成功。" in html
    assert 'id="experimental-demo-observer-subheader"' in html
    assert 'id="experimental-demo-observer-session-loop-recap"' in html
    assert "当前请求状态：成功" in html
    assert "Turn 3" in html
    assert "当前 loop 状态：第 2 段 bounded batch 已收尾；当前 session 暂无继续入口。" in html
    assert "已完成批次：第 2 段。" in html
    assert "上一段状态：成功" in html
    assert "上一段停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。" in html
    assert "不是 background runtime，也不会写入 authoritative state。" in html
    assert len(fake_service.requests) == 12
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_react_shell_actions_can_continue_from_checkpoint_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    first_batch = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/one-shot",
        data={
            "demo_boot": "1",
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert first_batch.status_code == 200
    first_payload = first_batch.json()
    assert first_payload["token_surface"]["status_text"] == "当前请求状态：达到轮数上限"
    assert first_payload["session_loop"]["phase"] == "continuation_ready"
    assert first_payload["session_loop"]["can_continue"] is True
    assert first_payload["observer_summary"]["has_run_result"] is True
    assert len(first_payload["observer_summary"]["turn_snapshots"]) == 2

    continue_response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/continue",
        data={
            "demo_boot": "1",
            "max_turns": "2",
        },
    )

    assert continue_response.status_code == 200
    payload = continue_response.json()
    assert payload["token_surface"]["status_text"] == "当前请求状态：成功"
    assert payload["session_loop"]["phase"] == "terminal"
    assert payload["session_loop"]["can_continue"] is False
    assert (
        payload["notice"]
        == "已基于当前 session loop checkpoint 继续第 2 段 bounded batch。"
    )
    assert payload["observer_summary"]["latest_snapshot"]["title"] == "最近一轮内部快照"
    assert payload["observer_summary"]["turn_snapshots"][-1]["title"] == "第 3 轮快照"
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    assert len(fake_service.requests) == 12

    state_response = client.get(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-state?demo_boot=1"
    )

    assert state_response.status_code == 200
    state_payload = state_response.json()
    assert state_payload["session"]["session_id"] == session_id
    assert state_payload["session_loop"]["phase"] == "terminal"
    assert state_payload["observer_summary"]["has_run_result"] is False
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_experimental_ai_demo_live_playthrough_max_batches_uses_single_batch_for_protective_abort_continuation_smoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT", "1")
    monkeypatch.setenv(
        "COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT_PROFILE",
        "continuation",
    )

    assert (
        web_app_route._resolve_experimental_live_playthrough_max_batches(
            web_app_route.EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
        )
        == 1
    )


def test_experimental_ai_demo_live_playthrough_max_batches_uses_single_batch_for_real_ready_whispering_guesthouse_smoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COC_RUNNER_ELECTRON_SMOKE_REAL_READY_RECOVERY", "1")
    monkeypatch.setenv(
        "COC_RUNNER_ELECTRON_SMOKE_REAL_READY_SCENARIO_TEMPLATE",
        "whispering_guesthouse",
    )

    assert (
        web_app_route._resolve_experimental_live_playthrough_max_batches(
            web_app_route.EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
        )
        == 1
    )


def test_experimental_ai_demo_live_playthrough_max_batches_preserves_default_for_non_guesthouse_real_ready_smoke(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COC_RUNNER_ELECTRON_SMOKE_REAL_READY_RECOVERY", "1")
    monkeypatch.setenv(
        "COC_RUNNER_ELECTRON_SMOKE_REAL_READY_SCENARIO_TEMPLATE",
        "midnight_archive",
    )

    assert (
        web_app_route._resolve_experimental_live_playthrough_max_batches(
            web_app_route.EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
        )
        == web_app_route.EXPERIMENTAL_LIVE_PLAYTHROUGH_BETA_MAX_BATCHES
    )


def test_web_app_experimental_ai_demo_react_shell_live_playthrough_action_fail_closes_when_gate_blocked_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/live-playthrough",
        data={
            "demo_boot": "1",
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["session_id"] == session_id
    assert payload["runtime"]["live_playthrough_allowed"] is False
    assert payload["runtime"]["gate_status"] == "disabled"
    assert payload["runtime"]["status_text"] == "本地运行时未启用。不会自动进入 real-Ollama supervised preview。"
    assert payload["runtime"]["gate_text"] == "supervised preview 当前未开放。当前未启用本地 LLM。"
    assert payload["runtime"]["detail_text"] == "当前本地运行时仍受开关约束。renderer shell 不会绕过 local LLM 开关。"
    assert (
        payload["notice"]
        == "已完成 real-Ollama readiness 检查；当前 supervised preview 未启动，保持 fail closed。"
    )
    assert payload["token_surface"]["status_text"] == "当前请求状态：尚未开始"
    assert payload["observer_summary"]["has_run_result"] is False
    assert payload["session_loop"] is None
    assert "当前未启用本地 LLM" in payload["detail"]
    assert "不会自动进入 real-Ollama supervised preview" in payload["detail"]
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "private_notes" not in serialized
    assert "secret_state_refs" not in serialized
    assert "keeper_workflow" not in serialized
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_react_shell_live_playthrough_advances_midnight_archive_seed_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_midnight_archive_dashboard_session(client)
    fake_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "地下楼梯间的异常温热",
            2: "扶手余温与台阶擦痕",
            3: "地下保管柜方向的异常",
            4: "是否继续下探",
        }
    )
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/react-shell-actions/live-playthrough",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["observer_summary"]["has_run_result"] is True
    assert len(fake_service.requests) == 12
    kp_request = fake_service.requests[0]
    investigator_request = fake_service.requests[1]
    assert kp_request.context["session"]["current_scene"] == "地下楼梯间"
    assert kp_request.context["session"]["current_beat"] == "beat.archive_inspect_stairs"
    assert investigator_request.context["session"]["current_scene"] == "地下楼梯间"
    assert investigator_request.context["visible_clues"]
    serialized_investigator_context = str(investigator_request.context)
    assert "地下保管柜被临时加锁" in serialized_investigator_context
    assert "楼梯灼痕" not in serialized_investigator_context
    assert "private_notes" not in serialized_investigator_context
    assert "secret_state_refs" not in serialized_investigator_context
    assert "keeper_workflow" not in serialized_investigator_context
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_can_fail_on_stagnation_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "6",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "bounded supervised draft run 已结束：失败。" in html
    assert "结束状态：失败。" in html
    assert "结束原因：连续多轮没有出现新的 run-local 推进点，判定为空转。" in html
    assert "场景结局判定：停滞 / 未决。" in html
    assert "ending judgment：停滞 / 未决" in html
    assert (
        "ending reason：调查一直围绕账房记录、缺页与老板回避打转，没有把压力继续推进到更明确的异常入口，因此按停滞 / 未决收尾。"
        in html
    )
    assert (
        "ending recap：这次雾港旅店 demo 反复停在账册缺页与老板回避周围，没有真正把收尾推进到地窖入口层级。"
        in html
    )
    assert "共自动运行 3 轮 / 最大 6 轮。" in html
    assert len(fake_service.requests) == 12
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_aborts_on_visible_secret_breach(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SecretBreachOneShotLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "4",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "bounded supervised draft run 已结束：中止。" in html
    assert "结束状态：中止。" in html
    assert "结束原因：visible-side 输出触碰 keeper-only 线索标题，当前 run 中止。" in html
    assert "场景结局判定：中止。" in html
    assert "ending judgment：中止" in html
    assert (
        "ending reason：当前 demo run 因公开侧触碰 keeper-only 禁区而被保护性中止，不能继续把这次输出解释成场景结局。"
        in html
    )
    assert (
        "ending recap：这次雾港旅店 demo 在形成稳定收尾前就触发了 secret boundary；当前 transcript 只保留为实验记录。"
        in html
    )
    assert "可见侧命中禁区词：储物间账本残页" in html
    assert len(fake_service.requests) == 4
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_aborts_cleanly_when_llm_disabled(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "3",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "bounded supervised draft run 已结束：中止。" in html
    assert "结束状态：中止。" in html
    assert "结束原因：实验块未返回可用结构化输出，当前 run 中止。" in html
    assert "场景结局判定：中止。" in html
    assert "ending judgment：中止" in html
    assert (
        "ending reason：当前 demo run 没有拿到可用实验输出，未能形成足够的调查推进，因此只能按中止处理。"
        in html
    )
    assert (
        "ending recap：这次雾港旅店 demo 在形成稳定调查弧线前就已中止，没有得到可解释的场景收尾。"
        in html
    )
    assert "错误摘要：当前未启用本地 LLM；主流程不依赖它。" in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_reuses_ending_judge_for_midnight_archive_success(
    client: TestClient,
) -> None:
    session_id = _start_midnight_archive_dashboard_session(client)
    _advance_midnight_archive_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "夜间借阅目录",
            2: "守夜人低声回避",
            3: "扶手余温与焦味",
            4: "地下保管柜方向的金属摩擦声",
        }
    )
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "6",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "bounded supervised draft run 已结束：成功。" in html
    assert "结束状态：成功。" in html
    assert "Scenario Preset Ending Judge" in html
    assert "场景 preset：雨夜档案馆（scenario.midnight_archive）" in html
    assert "场景结局判定：明确成功。" in html
    assert "ending judgment：明确成功" in html
    assert (
        "ending reason：run 已从阅览室目录推进到地下楼梯间的灼热擦痕、余温或金属摩擦声异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。"
        in html
    )
    assert (
        "ending recap：这次雨夜档案馆 demo 最终从借阅目录与守夜人口供一路推进到楼梯间的灼热擦痕和扶手余温，形成了一个足以指向地下异常入口的收尾。"
        in html
    )
    assert "Turn 3" in html
    assert len(fake_service.requests) == 12
    for llm_request in fake_service.requests:
        serialized_context = str(llm_request.context)
        if llm_request.workspace_key in {
            "experimental_ai_investigator_demo",
            "experimental_ai_visible_continuity_draft",
        }:
            assert "private_notes" not in serialized_context
            assert "secret_state_refs" not in serialized_context
            assert "keeper_workflow" not in serialized_context
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_one_shot_run_reuses_ending_judge_for_midnight_archive_turn_limit(
    client: TestClient,
) -> None:
    session_id = _start_midnight_archive_dashboard_session(client)
    _advance_midnight_archive_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "夜间借阅目录",
            2: "守夜人低声回避",
            3: "扶手余温与焦味",
            4: "地下保管柜方向的金属摩擦声",
        }
    )
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "2",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "bounded supervised draft run 已结束：达到轮数上限。" in html
    assert "结束状态：达到轮数上限。" in html
    assert "场景 preset：雨夜档案馆（scenario.midnight_archive）" in html
    assert "场景结局判定：部分成功。" in html
    assert "ending judgment：部分成功" in html
    assert (
        "ending reason：调查已经把档案馆疑点推进到借阅目录、守夜人口供或地下楼梯间异常，但在轮数上限前没有完成更明确的收束，因此按部分成功解释。"
        in html
    )
    assert (
        "ending recap：这次雨夜档案馆 demo 已经把疑点从阅览室推进到地下楼梯间线索上，但仍在真正收尾前被轮数上限截住。"
        in html
    )
    assert len(fake_service.requests) == 8
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_experimental_one_shot_preset_config_contract_stays_small_and_bounded() -> None:
    configs = web_app_route.EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS
    web_app_route._validate_experimental_one_shot_preset_configs_visible_safe()

    assert set(configs) == {
        "scenario.whispering_guesthouse",
        "scenario.midnight_archive",
    }
    whispering = configs["scenario.whispering_guesthouse"]
    archive = configs["scenario.midnight_archive"]
    assert whispering.label == "雾港旅店的低语"
    assert archive.label == "雨夜档案馆"
    assert whispering.visible_safe_cues.decisive
    assert whispering.visible_safe_cues.progress
    assert archive.visible_safe_cues.decisive
    assert archive.visible_safe_cues.progress
    assert whispering.visible_safe_endings.success_decisive.reason
    assert archive.visible_safe_endings.max_turns_partial.recap
    assert "旅店旧图纸" in whispering.keeper_only_explanatory_text
    assert "储物间账本残页" in whispering.keeper_only_explanatory_text
    assert "储物间" in whispering.visible_safe_cues.progress
    assert "扶手的异常温热" in archive.visible_safe_cues.decisive
    assert "台阶边缘的擦痕" in archive.visible_safe_cues.decisive
    assert "烧焦便笺" in archive.keeper_only_explanatory_text
    assert "楼梯灼痕" in archive.keeper_only_explanatory_text


def test_experimental_one_shot_preset_ending_aligns_terminal_success_anchor_with_progress_cue_for_whispering_guesthouse() -> None:
    run_result = replace(
        _make_empty_experimental_one_shot_run_result(),
        successful_turn_streak=web_app_route.EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET,
        narrative_work_note_value=(
            "老板对储物间的问题避而不谈，账房一角的旧木箱与模糊符号把压力继续往更深处推进。"
        ),
    )

    ending = web_app_route._judge_experimental_one_shot_scenario_preset_ending(
        snapshot={"scenario": whispering_guesthouse_payload()},
        run_result=run_result,
    )

    assert ending.preset_id == "scenario.whispering_guesthouse"
    assert ending.judgment == "decisive_success"
    assert (
        ending.reason
        == "run 已从账房记录推进到地窖入口级别的异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。"
    )
    assert "score" not in ending.reason.lower()
    assert "dashboard" not in ending.recap.lower()


def test_experimental_one_shot_preset_ending_keeps_terminal_success_without_visible_anchor_at_partial_success() -> None:
    run_result = replace(
        _make_empty_experimental_one_shot_run_result(),
        successful_turn_streak=web_app_route.EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET,
        narrative_work_note_value="老板神情紧张，但当前 transcript 仍缺少更明确的 preset 外显锚点。",
    )

    ending = web_app_route._judge_experimental_one_shot_scenario_preset_ending(
        snapshot={"scenario": whispering_guesthouse_payload()},
        run_result=run_result,
    )

    assert ending.preset_id == "scenario.whispering_guesthouse"
    assert ending.judgment == "partial_success"
    assert (
        ending.reason
        == "run 虽形成了连续 mini-arc，但主要停留在账房记录、204 房与旅店动静这一层，因此按部分成功解释。"
    )


def test_experimental_one_shot_preset_ending_aligns_terminal_success_anchor_with_midnight_archive_late_stage_visible_cues() -> None:
    run_result = replace(
        _make_empty_experimental_one_shot_run_result(),
        successful_turn_streak=web_app_route.EXPERIMENTAL_ONE_SHOT_SUCCESS_STREAK_TARGET,
        narrative_work_note_value="楼梯间的扶手的异常温热还没散去，台阶边缘的擦痕一路指向地下保管柜。",
        keeper_turn_note_value="守夜人退到一旁，不再阻拦继续下探。",
    )

    ending = web_app_route._judge_experimental_one_shot_scenario_preset_ending(
        snapshot={"scenario": midnight_archive_payload()},
        run_result=run_result,
    )

    assert ending.preset_id == "scenario.midnight_archive"
    assert ending.judgment == "decisive_success"
    assert (
        ending.reason
        == "run 已从阅览室目录推进到地下楼梯间的灼热擦痕、余温或金属摩擦声异常，并保持连续 continuity，当前 preset 下可视为一次明确成功的 demo 收尾。"
    )


def test_experimental_one_shot_preset_ending_keeps_midnight_archive_failure_honest_even_with_late_stage_visible_cues() -> None:
    run_result = replace(
        _make_empty_experimental_one_shot_run_result(),
        ending_status="failure",
        ending_reason="stagnation_threshold",
        successful_turn_streak=0,
        narrative_work_note_value="楼梯间的扶手的异常温热仍在，台阶边缘的擦痕却没有继续把调查推进下去。",
    )

    ending = web_app_route._judge_experimental_one_shot_scenario_preset_ending(
        snapshot={"scenario": midnight_archive_payload()},
        run_result=run_result,
    )

    assert ending.preset_id == "scenario.midnight_archive"
    assert ending.judgment == "stalled_or_inconclusive"
    assert (
        ending.reason
        == "调查一直围绕借阅目录与守夜人的回避打转，没有把压力继续推进到地下楼梯间异常，因此按停滞 / 未决收尾。"
    )


def test_experimental_one_shot_preset_config_visible_safe_lint_rejects_keeper_only_clue_title() -> None:
    archive = web_app_route.EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS[
        "scenario.midnight_archive"
    ]
    unsafe_visible_safe_cues = replace(
        archive.visible_safe_cues,
        progress=(*archive.visible_safe_cues.progress, "楼梯灼痕"),
    )
    unsafe_config = replace(
        archive,
        visible_safe_cues=unsafe_visible_safe_cues,
    )
    forbidden_terms = web_app_route._build_experimental_visible_safe_config_forbidden_terms(
        scenario_payload=midnight_archive_payload()
    )

    with pytest.raises(ValueError, match="楼梯灼痕"):
        web_app_route._lint_experimental_visible_safe_preset_config(
            config=unsafe_config,
            forbidden_terms=forbidden_terms,
        )


def test_experimental_one_shot_preset_config_keeper_only_explanatory_text_is_not_visible_safe_linted() -> None:
    archive = web_app_route.EXPERIMENTAL_ONE_SHOT_PRESET_ENDING_CONFIGS[
        "scenario.midnight_archive"
    ]
    keeper_only_config = replace(
        archive,
        keeper_only_explanatory_text="Keeper 内部可把楼梯灼痕视作更明确的 clue 锚点。",
    )
    forbidden_terms = web_app_route._build_experimental_visible_safe_config_forbidden_terms(
        scenario_payload=midnight_archive_payload()
    )

    web_app_route._lint_experimental_visible_safe_preset_config(
        config=keeper_only_config,
        forbidden_terms=forbidden_terms,
    )


def test_experimental_one_shot_preset_internal_diagnostic_exposes_keeper_only_text_without_public_render(
    client: TestClient,
) -> None:
    session_id = _start_midnight_archive_dashboard_session(client)
    _advance_midnight_archive_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)
    internal_tooling_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "夜间借阅目录",
            2: "守夜人低声回避",
            3: "扶手余温与焦味",
            4: "地下保管柜方向的金属摩擦声",
        }
    )
    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=internal_tooling_service,
    )
    assert before_snapshot == _get_snapshot(client, session_id)
    internal_diagnostic = (
        web_app_route._read_experimental_one_shot_internal_diagnostic_for_internal_helper(
            run_result=run_result
        )
    )
    seed_context = web_app_route._build_experimental_one_shot_internal_autopilot_seed_context(
        run_result=run_result
    )
    follow_up_hint = web_app_route._build_experimental_one_shot_internal_autopilot_follow_up_hint(
        run_result=run_result
    )
    next_step_recommendation = (
        web_app_route._build_experimental_one_shot_internal_autopilot_next_step_recommendation(
            run_result=run_result
        )
    )
    micro_action = web_app_route._build_experimental_one_shot_internal_autopilot_micro_action(
        run_result=run_result
    )
    execution_intent = (
        web_app_route._build_experimental_one_shot_internal_autopilot_execution_intent(
            run_result=run_result
        )
    )
    executable_step_payload = (
        web_app_route._build_experimental_one_shot_internal_autopilot_executable_step_payload(
            run_result=run_result
        )
    )
    agent_input_envelope = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_input_envelope(
            run_result=run_result
        )
    )
    agent_turn_brief = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_brief(
            run_result=run_result
        )
    )
    agent_turn_note = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_note(
            run_result=run_result
        )
    )
    agent_turn_memo = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_memo(
            run_result=run_result
        )
    )
    agent_memo_input = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_memo_input(
            run_result=run_result
        )
    )
    agent_turn_input = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_input(
            run_result=run_result
        )
    )
    assert internal_diagnostic is not None
    assert internal_diagnostic == {
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": (
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert seed_context == {
        "ending_status": "success",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": (
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert follow_up_hint == {
        "follow_up_kind": "preserve_anchor",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_anchor_text": (
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert next_step_recommendation == {
        "recommendation_kind": "hold_anchor",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "recommended_focus_text": (
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert micro_action == {
        "action_kind": "pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "action_text": (
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert execution_intent == {
        "intent_kind": "execute_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "intent_text": (
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert executable_step_payload == {
        "payload_kind": "payload_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "payload_text": (
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_input_envelope == {
        "envelope_kind": "envelope_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "envelope_text": (
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_turn_input == {
        "turn_input_kind": "turn_input_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "turn_input_text": (
            "整理为 internal agent 单轮输入："
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_turn_brief == {
        "brief_kind": "brief_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "brief_text": (
            "整理为 internal agent 单轮摘要："
            "整理为 internal agent 单轮输入："
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_turn_note == {
        "note_kind": "note_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "note_text": (
            "整理为 internal agent 单轮便签："
            "整理为 internal agent 单轮摘要："
            "整理为 internal agent 单轮输入："
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_turn_memo == {
        "memo_kind": "memo_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "memo_text": (
            "整理为 internal agent 单轮 memo："
            "整理为 internal agent 单轮便签："
            "整理为 internal agent 单轮摘要："
            "整理为 internal agent 单轮输入："
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    assert agent_memo_input == {
        "input_kind": "input_pin_focus",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "input_text": (
            "封装为 internal agent memo 输入："
            "整理为 internal agent 单轮 memo："
            "整理为 internal agent 单轮便签："
            "整理为 internal agent 单轮摘要："
            "整理为 internal agent 单轮输入："
            "封装为 internal agent 单步输入："
            "按当前 keeper-only 执行意图形成单步 payload："
            "按当前 keeper-only 微动作执行："
            "先做一条 keeper-only 聚焦动作："
            "优先保持当前 keeper 锚点："
            "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
            "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
        ),
    }
    internal_diagnostic_json = run_result.scenario_preset_internal_diagnostic_json
    seed_context_json = json.dumps(seed_context, ensure_ascii=False, separators=(",", ":"))
    follow_up_hint_json = json.dumps(
        follow_up_hint,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    next_step_recommendation_json = json.dumps(
        next_step_recommendation,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    micro_action_json = json.dumps(
        micro_action,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    execution_intent_json = json.dumps(
        execution_intent,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    executable_step_payload_json = json.dumps(
        executable_step_payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_input_envelope_json = json.dumps(
        agent_input_envelope,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_turn_input_json = json.dumps(
        agent_turn_input,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_turn_brief_json = json.dumps(
        agent_turn_brief,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_turn_note_json = json.dumps(
        agent_turn_note,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_turn_memo_json = json.dumps(
        agent_turn_memo,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    agent_memo_input_json = json.dumps(
        agent_memo_input,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    assert json.loads(internal_diagnostic_json) == internal_diagnostic
    assert run_result.scenario_preset_internal_diagnostic == internal_diagnostic
    assert (
        web_app_route._roundtrip_experimental_one_shot_scenario_preset_internal_diagnostic(
            internal_diagnostic
        )
        == internal_diagnostic
    )
    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            internal_diagnostic_json
        )
        == internal_diagnostic
    )
    assert set(json.loads(internal_diagnostic_json)) == {
        "preset_id",
        "preset_label",
        "keeper_only_explanatory_text",
    }
    assert "visible_safe_cues" not in internal_diagnostic_json
    assert "visible_safe_endings" not in internal_diagnostic_json
    assert "ending_reason" not in internal_diagnostic_json

    fake_service = _SequencedOneShotLocalLLMService(
        focus_by_turn={
            1: "夜间借阅目录",
            2: "守夜人低声回避",
            3: "扶手余温与焦味",
            4: "地下保管柜方向的金属摩擦声",
        }
    )
    client.app.state.local_llm_service = fake_service

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/one-shot-run",
        data={
            "investigator_id": "investigator-1",
            "max_turns": "6",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert before_snapshot == _get_snapshot(client, session_id)
    assert "Supervised Draft Observer" in html
    assert "模式：bounded one-shot supervised draft run" in html
    assert "当前只显示 4 个代表性 internal helper object" in html
    assert "按轮内部快照" in html
    assert "第 1 轮快照" in html
    assert "第 2 轮快照" in html
    assert "第 3 轮快照" in html
    assert "finalized object：turn_memo" in html
    assert "finalized 摘要：整理为当前轮 finalized memo：" in html
    assert "finalized object：input_pin_focus" not in html
    assert "种子上下文" in html
    assert "跟进提示" in html
    assert "执行意图" in html
    assert "Memo 输入" in html
    assert "烧焦便笺" in html
    assert "楼梯灼痕" in html
    assert "封装为 internal agent memo 输入" in html
    assert internal_diagnostic_json not in html
    assert seed_context_json not in html
    assert follow_up_hint_json not in html
    assert next_step_recommendation_json not in html
    assert micro_action_json not in html
    assert execution_intent_json not in html
    assert executable_step_payload_json not in html
    assert agent_input_envelope_json not in html
    assert agent_turn_input_json not in html
    assert agent_turn_brief_json not in html
    assert agent_turn_note_json not in html
    assert agent_turn_memo_json not in html
    assert agent_memo_input_json not in html
    assert '"keeper_only_explanatory_text"' not in html

    investigator_response = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )

    assert investigator_response.status_code == 200
    investigator_html = investigator_response.text
    assert internal_diagnostic["keeper_only_explanatory_text"] not in investigator_html
    assert "Keeper 内部说明" not in investigator_html
    assert "封装为 internal agent memo 输入" not in investigator_html
    assert "finalized object：turn_memo" not in investigator_html
    assert "finalized 摘要：整理为当前轮 finalized memo：" not in investigator_html
    assert "Supervised Draft Observer" not in investigator_html


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (
            web_app_route.ExperimentalOneShotTurnRecord(
                turn_index=1,
                kp_summary="KP 摘要",
                investigator_summary="调查员摘要",
                keeper_continuity="第 1 轮 keeper continuity：内部继续保留 204 房登记。",
                visible_continuity="第 1 轮 visible continuity：公开继续围绕 204 房登记追问。",
                narrative_work_note="第 1 轮 narrative note：先把焦点落到 204 房登记。",
                signature="KP 摘要 | 调查员摘要",
            ),
            {
                "kind": "turn_memo",
                "text": "整理为当前轮 finalized memo：第 1 轮 keeper continuity：内部继续保留 204 房登记。",
            },
        ),
        (
            web_app_route.ExperimentalOneShotTurnRecord(
                turn_index=2,
                kp_summary="KP 摘要",
                investigator_summary="调查员摘要",
                keeper_continuity="",
                visible_continuity="第 2 轮 visible continuity：公开继续围绕二楼脚步声追问。",
                narrative_work_note="第 2 轮 narrative note：先把焦点落到二楼脚步声。",
                signature="KP 摘要 | 调查员摘要",
            ),
            {
                "kind": "turn_note",
                "text": "整理为当前轮 finalized note：第 2 轮 narrative note：先把焦点落到二楼脚步声。",
            },
        ),
        (
            web_app_route.ExperimentalOneShotTurnRecord(
                turn_index=3,
                kp_summary="KP 摘要",
                investigator_summary="调查员摘要",
                keeper_continuity="",
                visible_continuity="",
                narrative_work_note="",
                signature="KP 摘要 | 调查员摘要 | 第 3 轮签名",
            ),
            {
                "kind": "run_local_signature",
                "text": "回落到当前轮 run-local signature：KP 摘要 | 调查员摘要 | 第 3 轮签名",
            },
        ),
    ],
)
def test_experimental_one_shot_turn_finalized_internal_snapshot_helper_prefers_keeper_local_settled_text(
    record: web_app_route.ExperimentalOneShotTurnRecord,
    expected: web_app_route.ExperimentalOneShotTurnFinalizedInternalSnapshot,
) -> None:
    assert (
        web_app_route._build_experimental_one_shot_turn_finalized_internal_snapshot(
            record=record
        )
        == expected
    )


def test_experimental_one_shot_recent_turn_finalized_snapshot_contract_returns_stable_small_items(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    contract_items = (
        web_app_route._build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert len(contract_items) == 3
    assert set(contract_items[0]) == {
        "turn_index",
        "status_label",
        "finalized_kind",
        "finalized_text",
        "stop_reason",
    }
    assert contract_items[0]["turn_index"] == 1
    assert contract_items[0]["status_label"] == "已完成"
    assert contract_items[0]["finalized_kind"] == "turn_memo"
    assert "整理为当前轮 finalized memo：" in contract_items[0]["finalized_text"]
    assert "第 1 轮 keeper continuity" in contract_items[0]["finalized_text"]
    assert contract_items[0]["stop_reason"] == ""
    assert contract_items[-1]["turn_index"] == 3
    assert contract_items[-1]["status_label"] == "成功"
    assert contract_items[-1]["finalized_kind"] == "turn_memo"
    assert (
        contract_items[-1]["stop_reason"]
        == "当前请求停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。"
    )
    assert "keeper_only_explanatory_text" not in str(contract_items)
    assert "旅店旧图纸" not in str(contract_items)
    assert "储物间账本残页" not in str(contract_items)
    assert "input_pin_focus" not in str(contract_items)


def test_experimental_one_shot_recent_turn_finalized_snapshot_contract_reuses_current_request_stop_reason_wording() -> None:
    run_result = web_app_route.ExperimentalOneShotRunResult(
        ending_status="max_turns",
        ending_reason="turn_limit_reached",
        max_turns=2,
        turn_records=[
            web_app_route.ExperimentalOneShotTurnRecord(
                turn_index=2,
                kp_summary="KP 摘要",
                investigator_summary="调查员摘要",
                keeper_continuity="keeper continuity",
                visible_continuity="visible continuity",
                narrative_work_note="narrative note",
                signature="KP 摘要 | 调查员摘要",
            )
        ],
        kp_result=None,
        investigator_result=None,
        keeper_draft_result=None,
        visible_draft_result=None,
        current_turn_index=2,
        narrative_work_note_value="",
        keeper_turn_note_value="",
        visible_turn_note_value="",
        kp_turn_bridge=None,
        investigator_turn_bridge=None,
        keeper_draft_applied=False,
        visible_draft_applied=False,
    )

    contract_items = (
        web_app_route._build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
            run_result=run_result
        )
    )

    assert [item["turn_index"] for item in contract_items] == [2]
    assert contract_items[0]["stop_reason"] == (
        web_app_route._build_experimental_observer_current_state_copy(
            run_result=run_result
        ).stop_reason_text
    )
    assert contract_items[0]["stop_reason"] == (
        "当前请求停止原因：达到当前受控 one-shot demo run 的最大轮数上限。"
    )


def test_experimental_one_shot_recent_turn_finalized_snapshot_contract_can_limit_to_latest_turns(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    contract_items = (
        web_app_route._build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
            run_result=run_result,
            limit=2,
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert [item["turn_index"] for item in contract_items] == [2, 3]
    assert contract_items[0]["status_label"] == "已完成"
    assert contract_items[-1]["status_label"] == "成功"
    assert (
        contract_items[-1]["stop_reason"]
        == "当前请求停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。"
    )


def test_experimental_one_shot_autoplay_turn_observer_snapshot_helper_returns_bounded_run_local_snapshots(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService()
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    contract_items = (
        web_app_route._build_experimental_one_shot_recent_turn_finalized_snapshot_contract(
            run_result=run_result
        )
    )
    turn_snapshots = (
        web_app_route._build_experimental_one_shot_autoplay_turn_observer_snapshots(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert len(turn_snapshots) == 3
    assert set(turn_snapshots[0]) == {
        "title",
        "badge",
        "phase",
        "run_local_summary",
        "continuity_summary",
        "finalized_kind",
        "finalized_text",
        "stop_reason",
    }
    assert turn_snapshots[0]["title"] == "第 1 轮快照"
    assert turn_snapshots[0]["badge"] == "已完成"
    assert turn_snapshots[0]["phase"] == "中间轮"
    assert "第 1 轮把压力推进到204 房登记" in turn_snapshots[0]["run_local_summary"]
    assert "204 房" in turn_snapshots[0]["run_local_summary"]
    assert "第 1 轮 keeper continuity" in turn_snapshots[0]["continuity_summary"]
    assert turn_snapshots[0]["badge"] == contract_items[0]["status_label"]
    assert turn_snapshots[0]["finalized_kind"] == contract_items[0]["finalized_kind"]
    assert turn_snapshots[0]["finalized_text"] == contract_items[0]["finalized_text"]
    assert "第 1 轮 keeper continuity" in turn_snapshots[0]["finalized_text"]
    assert turn_snapshots[0]["stop_reason"] == contract_items[0]["stop_reason"]
    assert turn_snapshots[-1]["title"] == "第 3 轮快照"
    assert turn_snapshots[-1]["badge"] == contract_items[-1]["status_label"]
    assert turn_snapshots[-1]["phase"] == "结束轮"
    assert turn_snapshots[-1]["finalized_kind"] == contract_items[-1]["finalized_kind"]
    assert turn_snapshots[-1]["finalized_text"] == contract_items[-1]["finalized_text"]
    assert (
        turn_snapshots[-1]["stop_reason"]
        == contract_items[-1]["stop_reason"]
    )
    assert (
        turn_snapshots[-1]["stop_reason"]
        == "当前请求停止原因：已形成连续、可读且带 continuity 的受控 demo mini-arc。"
    )
    assert "keeper_only_explanatory_text" not in str(turn_snapshots)
    assert "旅店旧图纸" not in str(turn_snapshots)
    assert "储物间账本残页" not in str(turn_snapshots)
    assert "input_pin_focus" not in str(turn_snapshots)
    assert "封装为 internal agent memo 输入：" not in str(turn_snapshots)


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_run_result_internal_diagnostic_snapshot_accessor_returns_bounded_internal_contract(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalScenarioPresetInternalDiagnostic,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    internal_snapshot = (
        web_app_route._read_experimental_one_shot_internal_diagnostic_for_internal_helper(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert internal_snapshot == expected
    assert run_result.scenario_preset_internal_diagnostic == expected
    assert run_result.scenario_preset_internal_diagnostic_json
    assert json.loads(run_result.scenario_preset_internal_diagnostic_json) == expected
    assert set(internal_snapshot) == {
        "preset_id",
        "preset_label",
        "keeper_only_explanatory_text",
    }
    assert "visible_safe_cues" not in run_result.scenario_preset_internal_diagnostic_json
    assert "visible_safe_endings" not in run_result.scenario_preset_internal_diagnostic_json
    assert "ending_reason" not in run_result.scenario_preset_internal_diagnostic_json
    for llm_request in fake_service.requests:
        if llm_request.workspace_key in {
            "experimental_ai_investigator_demo",
            "experimental_ai_visible_continuity_draft",
        }:
            assert expected["keeper_only_explanatory_text"] not in str(
                llm_request.context
            )


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "ending_status": "success",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "ending_status": "success",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_seed_context_helper_returns_bounded_context_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotSeedContext,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    seed_context = web_app_route._build_experimental_one_shot_internal_autopilot_seed_context(
        run_result=run_result
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert seed_context == expected
    assert set(seed_context) == {
        "ending_status",
        "preset_id",
        "preset_label",
        "keeper_only_explanatory_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "follow_up_kind": "preserve_anchor",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "keeper_anchor_text": (
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "follow_up_kind": "preserve_anchor",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "keeper_anchor_text": (
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_follow_up_hint_helper_returns_bounded_hint_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotFollowUpHint,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    follow_up_hint = (
        web_app_route._build_experimental_one_shot_internal_autopilot_follow_up_hint(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert follow_up_hint == expected
    assert set(follow_up_hint) == {
        "follow_up_kind",
        "preset_id",
        "preset_label",
        "keeper_anchor_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "recommendation_kind": "hold_anchor",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "recommended_focus_text": (
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "recommendation_kind": "hold_anchor",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "recommended_focus_text": (
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_next_step_recommendation_helper_returns_bounded_recommendation_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotNextStepRecommendation,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    recommendation = (
        web_app_route._build_experimental_one_shot_internal_autopilot_next_step_recommendation(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert recommendation == expected
    assert set(recommendation) == {
        "recommendation_kind",
        "preset_id",
        "preset_label",
        "recommended_focus_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "action_kind": "pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "action_text": (
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "action_kind": "pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "action_text": (
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_micro_action_helper_returns_bounded_micro_action_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotMicroAction,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    micro_action = web_app_route._build_experimental_one_shot_internal_autopilot_micro_action(
        run_result=run_result
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert micro_action == expected
    assert set(micro_action) == {
        "action_kind",
        "preset_id",
        "preset_label",
        "action_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "intent_kind": "execute_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "intent_text": (
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "intent_kind": "execute_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "intent_text": (
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_execution_intent_helper_returns_bounded_intent_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotExecutionIntent,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    execution_intent = (
        web_app_route._build_experimental_one_shot_internal_autopilot_execution_intent(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert execution_intent == expected
    assert set(execution_intent) == {
        "intent_kind",
        "preset_id",
        "preset_label",
        "intent_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "payload_kind": "payload_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "payload_text": (
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "payload_kind": "payload_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "payload_text": (
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_executable_step_payload_helper_returns_bounded_payload_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotExecutableStepPayload,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    executable_step_payload = (
        web_app_route._build_experimental_one_shot_internal_autopilot_executable_step_payload(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert executable_step_payload == expected
    assert set(executable_step_payload) == {
        "payload_kind",
        "preset_id",
        "preset_label",
        "payload_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "envelope_kind": "envelope_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "envelope_text": (
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "envelope_kind": "envelope_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "envelope_text": (
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_input_envelope_helper_returns_bounded_envelope_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentInputEnvelope,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_input_envelope = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_input_envelope(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_input_envelope == expected
    assert set(agent_input_envelope) == {
        "envelope_kind",
        "preset_id",
        "preset_label",
        "envelope_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "turn_input_kind": "turn_input_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "turn_input_text": (
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "turn_input_kind": "turn_input_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "turn_input_text": (
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_input_helper_returns_bounded_turn_input_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnInput,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_turn_input = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_input(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_turn_input == expected
    assert set(agent_turn_input) == {
        "turn_input_kind",
        "preset_id",
        "preset_label",
        "turn_input_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "204 房登记",
                2: "二楼脚步声",
                3: "地窖门前异味",
                4: "封死地窖门",
            },
            {
                "brief_kind": "brief_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "brief_text": (
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "brief_kind": "brief_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "brief_text": (
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_brief_helper_returns_bounded_brief_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnBrief,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_turn_brief = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_brief(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_turn_brief == expected
    assert set(agent_turn_brief) == {
        "brief_kind",
        "preset_id",
        "preset_label",
        "brief_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "门廊潮湿脚印",
                2: "前台账册缺页",
                3: "204 房门后的低语",
                4: "地窖门前混杂的煤灰与盐痕",
            },
            {
                "note_kind": "note_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "note_text": (
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "note_kind": "note_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "note_text": (
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_note_helper_returns_bounded_note_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnNote,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_turn_note = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_note(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_turn_note == expected
    assert set(agent_turn_note) == {
        "note_kind",
        "preset_id",
        "preset_label",
        "note_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "门廊潮湿脚印",
                2: "前台账册缺页",
                3: "204 房门后的低语",
                4: "地窖门前混杂的煤灰与盐痕",
            },
            {
                "memo_kind": "memo_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "memo_text": (
                    "整理为 internal agent 单轮 memo："
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "memo_kind": "memo_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "memo_text": (
                    "整理为 internal agent 单轮 memo："
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_memo_helper_returns_bounded_memo_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnMemo,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_turn_memo = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_memo(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_turn_memo == expected
    assert set(agent_turn_memo) == {
        "memo_kind",
        "preset_id",
        "preset_label",
        "memo_text",
    }


@pytest.mark.parametrize(
    ("start_session", "advance_session", "focus_by_turn", "expected"),
    [
        (
            _start_keeper_dashboard_session,
            _advance_keeper_dashboard_session,
            {
                1: "门廊潮湿脚印",
                2: "前台账册缺页",
                3: "204 房门后的低语",
                4: "地窖门前混杂的煤灰与盐痕",
            },
            {
                "input_kind": "input_pin_focus",
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "input_text": (
                    "封装为 internal agent memo 输入："
                    "整理为 internal agent 单轮 memo："
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            _start_midnight_archive_dashboard_session,
            _advance_midnight_archive_session,
            {
                1: "夜间借阅目录",
                2: "守夜人低声回避",
                3: "扶手余温与焦味",
                4: "地下保管柜方向的金属摩擦声",
            },
            {
                "input_kind": "input_pin_focus",
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "input_text": (
                    "封装为 internal agent memo 输入："
                    "整理为 internal agent 单轮 memo："
                    "整理为 internal agent 单轮便签："
                    "整理为 internal agent 单轮摘要："
                    "整理为 internal agent 单轮输入："
                    "封装为 internal agent 单步输入："
                    "按当前 keeper-only 执行意图形成单步 payload："
                    "按当前 keeper-only 微动作执行："
                    "先做一条 keeper-only 聚焦动作："
                    "优先保持当前 keeper 锚点："
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_memo_input_helper_returns_bounded_input_for_supported_presets(
    client: TestClient,
    start_session,
    advance_session,
    focus_by_turn: dict[int, str],
    expected: web_app_route.ExperimentalOneShotInternalAutopilotAgentMemoInput,
) -> None:
    session_id = start_session(client)
    advance_session(client, session_id)
    fake_service = _SequencedOneShotLocalLLMService(focus_by_turn=focus_by_turn)
    before_snapshot = _get_snapshot(client, session_id)

    run_result = _run_finalized_experimental_one_shot_demo(
        client=client,
        session_id=session_id,
        local_llm_service=fake_service,
    )
    agent_memo_input = (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_memo_input(
            run_result=run_result
        )
    )

    assert before_snapshot == _get_snapshot(client, session_id)
    assert agent_memo_input == expected
    assert set(agent_memo_input) == {
        "input_kind",
        "preset_id",
        "preset_label",
        "input_text",
    }


@pytest.mark.parametrize(
    "raw_value",
    [
        "",
        "{not-json}",
        json.dumps(
            {
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "keeper_only_explanatory_text": "Keeper 内部说明",
                "visible_safe_cues": ["借阅目录"],
            },
            ensure_ascii=False,
        ),
    ],
)
def test_experimental_one_shot_run_result_internal_diagnostic_snapshot_accessor_is_json_first_and_rejects_non_snapshot_payload(
    raw_value: str,
) -> None:
    diagnostic = {
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": "Keeper 内部说明",
    }
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=diagnostic,
        scenario_preset_internal_diagnostic_json=raw_value,
    )

    assert (
        web_app_route._read_experimental_one_shot_run_result_internal_diagnostic_snapshot(
            run_result
        )
        is None
    )


def test_experimental_one_shot_internal_helper_onboarding_template_delegates_to_snapshot_accessor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = {
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": "onboarding sentinel",
    }
    accessor_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_accessor(
        patched_run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalScenarioPresetInternalDiagnostic:
        accessor_calls.append(patched_run_result)
        return sentinel

    monkeypatch.setattr(
        web_app_route,
        "_read_experimental_one_shot_run_result_internal_diagnostic_snapshot",
        _fake_accessor,
    )

    assert (
        web_app_route._read_experimental_one_shot_internal_diagnostic_for_internal_helper(
            run_result=run_result
        )
        == sentinel
    )
    assert accessor_calls == [run_result]


def test_experimental_one_shot_internal_autopilot_seed_context_helper_delegates_to_onboarding_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    onboarding_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_onboarding_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalScenarioPresetInternalDiagnostic:
        onboarding_calls.append(run_result)
        return {
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "keeper_only_explanatory_text": "seed sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_read_experimental_one_shot_internal_diagnostic_for_internal_helper",
        _fake_onboarding_helper,
    )

    assert web_app_route._build_experimental_one_shot_internal_autopilot_seed_context(
        run_result=run_result
    ) == {
        "ending_status": "success",
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": "seed sentinel",
    }
    assert onboarding_calls == [run_result]


@pytest.mark.parametrize(
    ("ending_status", "expected_follow_up_kind"),
    [
        ("success", "preserve_anchor"),
        ("max_turns", "continue_anchor"),
        ("failure", "stabilize_anchor"),
        ("aborted", "stabilize_anchor"),
    ],
)
def test_experimental_one_shot_internal_autopilot_follow_up_hint_helper_delegates_to_seed_context_helper(
    monkeypatch: pytest.MonkeyPatch,
    ending_status: str,
    expected_follow_up_kind: str,
) -> None:
    seed_context_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_seed_context_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotSeedContext:
        seed_context_calls.append(run_result)
        return {
            "ending_status": ending_status,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "keeper_only_explanatory_text": "follow-up sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_seed_context",
        _fake_seed_context_helper,
    )

    assert web_app_route._build_experimental_one_shot_internal_autopilot_follow_up_hint(
        run_result=run_result
    ) == {
        "follow_up_kind": expected_follow_up_kind,
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_anchor_text": "follow-up sentinel",
    }
    assert seed_context_calls == [run_result]


@pytest.mark.parametrize(
    ("follow_up_kind", "expected_recommendation_kind", "expected_prefix"),
    [
        ("preserve_anchor", "hold_anchor", "优先保持当前 keeper 锚点："),
        ("continue_anchor", "push_anchor", "优先沿当前 keeper 锚点继续推进："),
        ("stabilize_anchor", "recover_anchor", "优先先回到 keeper 锚点并稳定推进："),
    ],
)
def test_experimental_one_shot_internal_autopilot_next_step_recommendation_helper_delegates_to_follow_up_hint_helper(
    monkeypatch: pytest.MonkeyPatch,
    follow_up_kind: str,
    expected_recommendation_kind: str,
    expected_prefix: str,
) -> None:
    follow_up_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_follow_up_hint_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotFollowUpHint:
        follow_up_calls.append(run_result)
        return {
            "follow_up_kind": follow_up_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "keeper_anchor_text": "next-step sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_follow_up_hint",
        _fake_follow_up_hint_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_next_step_recommendation(
            run_result=run_result
        )
        == {
            "recommendation_kind": expected_recommendation_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "recommended_focus_text": f"{expected_prefix}next-step sentinel",
        }
    )
    assert follow_up_calls == [run_result]


@pytest.mark.parametrize(
    ("recommendation_kind", "expected_action_kind", "expected_prefix"),
    [
        ("hold_anchor", "pin_focus", "先做一条 keeper-only 聚焦动作："),
        ("push_anchor", "advance_focus", "先做一条 keeper-only 微推进："),
        ("recover_anchor", "stabilize_focus", "先做一条 keeper-only 稳定动作："),
    ],
)
def test_experimental_one_shot_internal_autopilot_micro_action_helper_delegates_to_recommendation_helper(
    monkeypatch: pytest.MonkeyPatch,
    recommendation_kind: str,
    expected_action_kind: str,
    expected_prefix: str,
) -> None:
    recommendation_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_recommendation_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotNextStepRecommendation:
        recommendation_calls.append(run_result)
        return {
            "recommendation_kind": recommendation_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "recommended_focus_text": "micro-action sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_next_step_recommendation",
        _fake_recommendation_helper,
    )

    assert web_app_route._build_experimental_one_shot_internal_autopilot_micro_action(
        run_result=run_result
    ) == {
        "action_kind": expected_action_kind,
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "action_text": f"{expected_prefix}micro-action sentinel",
    }
    assert recommendation_calls == [run_result]


@pytest.mark.parametrize(
    ("action_kind", "expected_intent_kind"),
    [
        ("pin_focus", "execute_pin_focus"),
        ("advance_focus", "execute_advance_focus"),
        ("stabilize_focus", "execute_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_execution_intent_helper_delegates_to_micro_action_helper(
    monkeypatch: pytest.MonkeyPatch,
    action_kind: str,
    expected_intent_kind: str,
) -> None:
    micro_action_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_micro_action_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotMicroAction:
        micro_action_calls.append(run_result)
        return {
            "action_kind": action_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "action_text": "execution-intent sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_micro_action",
        _fake_micro_action_helper,
    )

    assert web_app_route._build_experimental_one_shot_internal_autopilot_execution_intent(
        run_result=run_result
    ) == {
        "intent_kind": expected_intent_kind,
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "intent_text": "按当前 keeper-only 微动作执行：execution-intent sentinel",
    }
    assert micro_action_calls == [run_result]


@pytest.mark.parametrize(
    ("intent_kind", "expected_payload_kind"),
    [
        ("execute_pin_focus", "payload_pin_focus"),
        ("execute_advance_focus", "payload_advance_focus"),
        ("execute_stabilize_focus", "payload_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_executable_step_payload_helper_delegates_to_execution_intent_helper(
    monkeypatch: pytest.MonkeyPatch,
    intent_kind: str,
    expected_payload_kind: str,
) -> None:
    execution_intent_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_execution_intent_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotExecutionIntent:
        execution_intent_calls.append(run_result)
        return {
            "intent_kind": intent_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "intent_text": "payload sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_execution_intent",
        _fake_execution_intent_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_executable_step_payload(
            run_result=run_result
        )
        == {
            "payload_kind": expected_payload_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "payload_text": "按当前 keeper-only 执行意图形成单步 payload：payload sentinel",
        }
    )
    assert execution_intent_calls == [run_result]


@pytest.mark.parametrize(
    ("payload_kind", "expected_envelope_kind"),
    [
        ("payload_pin_focus", "envelope_pin_focus"),
        ("payload_advance_focus", "envelope_advance_focus"),
        ("payload_stabilize_focus", "envelope_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_input_envelope_helper_delegates_to_executable_step_payload_helper(
    monkeypatch: pytest.MonkeyPatch,
    payload_kind: str,
    expected_envelope_kind: str,
) -> None:
    payload_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_payload_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotExecutableStepPayload:
        payload_calls.append(run_result)
        return {
            "payload_kind": payload_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "payload_text": "input-envelope sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_executable_step_payload",
        _fake_payload_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_input_envelope(
            run_result=run_result
        )
        == {
            "envelope_kind": expected_envelope_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "envelope_text": "封装为 internal agent 单步输入：input-envelope sentinel",
        }
    )
    assert payload_calls == [run_result]


@pytest.mark.parametrize(
    ("envelope_kind", "expected_turn_input_kind"),
    [
        ("envelope_pin_focus", "turn_input_pin_focus"),
        ("envelope_advance_focus", "turn_input_advance_focus"),
        ("envelope_stabilize_focus", "turn_input_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_input_helper_delegates_to_agent_input_envelope_helper(
    monkeypatch: pytest.MonkeyPatch,
    envelope_kind: str,
    expected_turn_input_kind: str,
) -> None:
    envelope_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_agent_input_envelope_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotAgentInputEnvelope:
        envelope_calls.append(run_result)
        return {
            "envelope_kind": envelope_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "envelope_text": "turn-input sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_agent_input_envelope",
        _fake_agent_input_envelope_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_input(
            run_result=run_result
        )
        == {
            "turn_input_kind": expected_turn_input_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "turn_input_text": "整理为 internal agent 单轮输入：turn-input sentinel",
        }
    )
    assert envelope_calls == [run_result]


@pytest.mark.parametrize(
    ("turn_input_kind", "expected_brief_kind"),
    [
        ("turn_input_pin_focus", "brief_pin_focus"),
        ("turn_input_advance_focus", "brief_advance_focus"),
        ("turn_input_stabilize_focus", "brief_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_brief_helper_delegates_to_agent_turn_input_helper(
    monkeypatch: pytest.MonkeyPatch,
    turn_input_kind: str,
    expected_brief_kind: str,
) -> None:
    turn_input_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_agent_turn_input_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnInput:
        turn_input_calls.append(run_result)
        return {
            "turn_input_kind": turn_input_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "turn_input_text": "turn-brief sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_agent_turn_input",
        _fake_agent_turn_input_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_brief(
            run_result=run_result
        )
        == {
            "brief_kind": expected_brief_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "brief_text": "整理为 internal agent 单轮摘要：turn-brief sentinel",
        }
    )
    assert turn_input_calls == [run_result]


@pytest.mark.parametrize(
    ("brief_kind", "expected_note_kind"),
    [
        ("brief_pin_focus", "note_pin_focus"),
        ("brief_advance_focus", "note_advance_focus"),
        ("brief_stabilize_focus", "note_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_note_helper_delegates_to_agent_turn_brief_helper(
    monkeypatch: pytest.MonkeyPatch,
    brief_kind: str,
    expected_note_kind: str,
) -> None:
    turn_brief_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_agent_turn_brief_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnBrief:
        turn_brief_calls.append(run_result)
        return {
            "brief_kind": brief_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "brief_text": "turn-note sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_agent_turn_brief",
        _fake_agent_turn_brief_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_note(
            run_result=run_result
        )
        == {
            "note_kind": expected_note_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "note_text": "整理为 internal agent 单轮便签：turn-note sentinel",
        }
    )
    assert turn_brief_calls == [run_result]


@pytest.mark.parametrize(
    ("note_kind", "expected_memo_kind"),
    [
        ("note_pin_focus", "memo_pin_focus"),
        ("note_advance_focus", "memo_advance_focus"),
        ("note_stabilize_focus", "memo_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_turn_memo_helper_delegates_to_agent_turn_note_helper(
    monkeypatch: pytest.MonkeyPatch,
    note_kind: str,
    expected_memo_kind: str,
) -> None:
    turn_note_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_agent_turn_note_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnNote:
        turn_note_calls.append(run_result)
        return {
            "note_kind": note_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "note_text": "turn-memo sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_agent_turn_note",
        _fake_agent_turn_note_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_memo(
            run_result=run_result
        )
        == {
            "memo_kind": expected_memo_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "memo_text": "整理为 internal agent 单轮 memo：turn-memo sentinel",
        }
    )
    assert turn_note_calls == [run_result]


@pytest.mark.parametrize(
    ("memo_kind", "expected_input_kind"),
    [
        ("memo_pin_focus", "input_pin_focus"),
        ("memo_advance_focus", "input_advance_focus"),
        ("memo_stabilize_focus", "input_stabilize_focus"),
    ],
)
def test_experimental_one_shot_internal_autopilot_agent_memo_input_helper_delegates_to_agent_turn_memo_helper(
    monkeypatch: pytest.MonkeyPatch,
    memo_kind: str,
    expected_input_kind: str,
) -> None:
    turn_memo_calls: list[web_app_route.ExperimentalOneShotRunResult] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    def _fake_agent_turn_memo_helper(
        *,
        run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalOneShotInternalAutopilotAgentTurnMemo:
        turn_memo_calls.append(run_result)
        return {
            "memo_kind": memo_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "memo_text": "memo-input sentinel",
        }

    monkeypatch.setattr(
        web_app_route,
        "_build_experimental_one_shot_internal_autopilot_agent_turn_memo",
        _fake_agent_turn_memo_helper,
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_memo_input(
            run_result=run_result
        )
        == {
            "input_kind": expected_input_kind,
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "input_text": "封装为 internal agent memo 输入：memo-input sentinel",
        }
    )
    assert turn_memo_calls == [run_result]


def test_experimental_one_shot_internal_autopilot_seed_context_helper_returns_none_without_internal_diagnostic(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_seed_context(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_follow_up_hint_helper_returns_none_without_seed_context(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_follow_up_hint(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_next_step_recommendation_helper_returns_none_without_follow_up_hint(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_next_step_recommendation(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_micro_action_helper_returns_none_without_recommendation(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_micro_action(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_execution_intent_helper_returns_none_without_micro_action(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_execution_intent(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_executable_step_payload_helper_returns_none_without_execution_intent(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_executable_step_payload(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_input_envelope_helper_returns_none_without_executable_step_payload(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_input_envelope(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_turn_input_helper_returns_none_without_agent_input_envelope(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_input(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_turn_brief_helper_returns_none_without_agent_turn_input(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_brief(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_turn_note_helper_returns_none_without_agent_turn_brief(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_note(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_turn_memo_helper_returns_none_without_agent_turn_note(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_turn_memo(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_internal_autopilot_agent_memo_input_helper_returns_none_without_agent_turn_memo(
) -> None:
    run_result = _make_empty_experimental_one_shot_run_result(
        scenario_preset_internal_diagnostic=None,
        scenario_preset_internal_diagnostic_json="",
    )

    assert (
        web_app_route._build_experimental_one_shot_internal_autopilot_agent_memo_input(
            run_result=run_result
        )
        is None
    )


def test_experimental_one_shot_runtime_internal_diagnostic_snapshot_builder_is_confined_to_finalize_helper() -> None:
    callers = _collect_enclosing_functions_calling_helper(
        path=Path(web_app_route.__file__),
        helper_name="_serialize_experimental_one_shot_scenario_preset_internal_diagnostic",
    )

    assert callers == {"_finalize_experimental_one_shot_run_result_internal_tooling"}


def test_experimental_one_shot_runtime_internal_diagnostic_json_is_only_read_via_snapshot_accessor() -> None:
    callers = _collect_enclosing_functions_touching_attribute(
        path=Path(web_app_route.__file__),
        attribute_name="scenario_preset_internal_diagnostic_json",
        context_names=("Load",),
    )

    assert callers == {"_read_experimental_one_shot_run_result_internal_diagnostic_snapshot"}


def test_experimental_one_shot_runtime_internal_diagnostic_fields_are_only_written_during_finalize() -> None:
    json_callers = _collect_enclosing_functions_touching_attribute(
        path=Path(web_app_route.__file__),
        attribute_name="scenario_preset_internal_diagnostic_json",
        context_names=("Store",),
    )
    contract_callers = _collect_enclosing_functions_touching_attribute(
        path=Path(web_app_route.__file__),
        attribute_name="scenario_preset_internal_diagnostic",
        context_names=("Store",),
    )

    assert json_callers == {"_finalize_experimental_one_shot_run_result_internal_tooling"}
    assert contract_callers == {"_finalize_experimental_one_shot_run_result_internal_tooling"}


def test_experimental_one_shot_runtime_production_helpers_do_not_read_internal_contract_directly() -> None:
    callers = _collect_enclosing_functions_touching_attribute(
        path=Path(web_app_route.__file__),
        attribute_name="scenario_preset_internal_diagnostic",
        context_names=("Load",),
    )

    assert callers == set()


def test_experimental_one_shot_runtime_test_helpers_do_not_reintroduce_snapshot_based_internal_diagnostic_reads() -> None:
    callers = _collect_enclosing_functions_calling_helper(
        path=Path(__file__),
        helper_name="_serialize_experimental_one_shot_scenario_preset_internal_diagnostic",
    )

    assert callers == {
        "test_experimental_one_shot_preset_internal_diagnostic_roundtrip_preserves_small_contract_for_supported_presets"
    }


def test_experimental_one_shot_runtime_test_helpers_do_not_touch_internal_diagnostic_fields_directly() -> None:
    helper_function_names = {
        "_run_finalized_experimental_one_shot_demo",
        "_make_empty_experimental_one_shot_run_result",
    }
    json_callers = _collect_enclosing_functions_touching_attribute(
        path=Path(__file__),
        attribute_name="scenario_preset_internal_diagnostic_json",
        context_names=("Load", "Store"),
    )
    contract_callers = _collect_enclosing_functions_touching_attribute(
        path=Path(__file__),
        attribute_name="scenario_preset_internal_diagnostic",
        context_names=("Load", "Store"),
    )

    assert json_callers & helper_function_names == set()
    assert contract_callers & helper_function_names == set()


def test_experimental_one_shot_runtime_finalize_helper_rehydrates_internal_contract_via_snapshot_accessor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = {
        "preset_id": "scenario.midnight_archive",
        "preset_label": "雨夜档案馆",
        "keeper_only_explanatory_text": "guardrail sentinel",
    }
    expected_json = '{"preset_id":"scenario.midnight_archive","preset_label":"雨夜档案馆","keeper_only_explanatory_text":"guardrail raw"}'
    accessor_calls: list[str] = []
    run_result = _make_empty_experimental_one_shot_run_result()

    monkeypatch.setattr(
        web_app_route,
        "_judge_experimental_one_shot_scenario_preset_ending",
        lambda *, snapshot, run_result: web_app_route.ExperimentalScenarioPresetEnding(
            preset_id="scenario.midnight_archive",
            judgment="partial_success",
            reason="guardrail",
            recap="guardrail",
        ),
    )
    monkeypatch.setattr(
        web_app_route,
        "_serialize_experimental_one_shot_scenario_preset_internal_diagnostic",
        lambda *, snapshot: {
            "preset_id": "scenario.midnight_archive",
            "preset_label": "雨夜档案馆",
            "keeper_only_explanatory_text": "guardrail raw",
        },
    )
    monkeypatch.setattr(
        web_app_route,
        "_serialize_experimental_one_shot_scenario_preset_internal_diagnostic_json",
        lambda diagnostic: expected_json,
    )

    def _fake_accessor(
        patched_run_result: web_app_route.ExperimentalOneShotRunResult,
    ) -> web_app_route.ExperimentalScenarioPresetInternalDiagnostic:
        accessor_calls.append(patched_run_result.scenario_preset_internal_diagnostic_json)
        return sentinel

    monkeypatch.setattr(
        web_app_route,
        "_read_experimental_one_shot_run_result_internal_diagnostic_snapshot",
        _fake_accessor,
    )

    finalized = web_app_route._finalize_experimental_one_shot_run_result_internal_tooling(
        snapshot={"scenario": {"scenario_id": "scenario.midnight_archive"}},
        run_result=run_result,
    )

    assert accessor_calls == [expected_json]
    assert finalized.scenario_preset_internal_diagnostic == sentinel
    assert finalized.scenario_preset_internal_diagnostic_json == expected_json


def test_experimental_one_shot_preset_internal_diagnostic_json_serializer_returns_empty_string_without_payload() -> None:
    assert (
        web_app_route._serialize_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            None
        )
        == ""
    )


def test_experimental_one_shot_preset_internal_diagnostic_roundtrip_returns_none_without_payload() -> None:
    assert (
        web_app_route._roundtrip_experimental_one_shot_scenario_preset_internal_diagnostic(
            None
        )
        is None
    )


def test_experimental_one_shot_preset_internal_diagnostic_json_parser_returns_none_for_empty_or_malformed_payload() -> None:
    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            None
        )
        is None
    )


def test_experimental_one_shot_preset_internal_diagnostic_roundtrip_preserves_small_contract_for_supported_presets() -> None:
    for scenario_payload, expected in (
        (
            whispering_guesthouse_payload(),
            {
                "preset_id": "scenario.whispering_guesthouse",
                "preset_label": "雾港旅店的低语",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“旅店旧图纸”“储物间账本残页”“地窖门槛符号”"
                    "视作旅店调查弧线的内部锚点；visible 侧只应落到账册缺页、204 房异常与"
                    "地窖门前异味等外显表述。"
                ),
            },
        ),
        (
            midnight_archive_payload(),
            {
                "preset_id": "scenario.midnight_archive",
                "preset_label": "雨夜档案馆",
                "keeper_only_explanatory_text": (
                    "Keeper 内部说明：可把“烧焦便笺”“楼梯灼痕”视作档案馆调查弧线的内部锚点；"
                    "visible 侧只应落到借阅目录、守夜人口供、扶手余温与焦味等外显表述。"
                ),
            },
        ),
    ):
        internal_diagnostic = (
            web_app_route._serialize_experimental_one_shot_scenario_preset_internal_diagnostic(
                snapshot={"scenario": scenario_payload}
            )
        )

        assert internal_diagnostic == expected
        assert (
            web_app_route._roundtrip_experimental_one_shot_scenario_preset_internal_diagnostic(
                internal_diagnostic
            )
            == expected
        )

    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            ""
        )
        is None
    )
    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            "{not-json}"
        )
        is None
    )


def test_experimental_one_shot_preset_internal_diagnostic_json_parser_returns_none_for_incomplete_or_unbounded_payload() -> None:
    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            json.dumps(
                {
                    "preset_id": "scenario.midnight_archive",
                    "preset_label": "雨夜档案馆",
                },
                ensure_ascii=False,
            )
        )
        is None
    )
    assert (
        web_app_route._parse_experimental_one_shot_scenario_preset_internal_diagnostic_json(
            json.dumps(
                {
                    "preset_id": "scenario.midnight_archive",
                    "preset_label": "雨夜档案馆",
                    "keeper_only_explanatory_text": "Keeper 内部说明",
                    "visible_safe_cues": ["借阅目录"],
                },
                ensure_ascii=False,
            )
        )
        is None
    )


def test_web_app_experimental_ai_demo_draft_continuity_prefills_dual_textareas_without_state_mutation(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)
    kp_result = _make_experimental_result(
        workspace_key="experimental_ai_kp_demo",
        task_label="AI KP 剧情支架提案",
        title="AI KP 剧情支架提案",
        summary="这是 experimental / non-authoritative 的 AI KP 候选叙事输出。",
    )
    investigator_result = _make_experimental_result(
        workspace_key="experimental_ai_investigator_demo",
        task_label="AI Investigator 行动提案",
        title="AI Investigator 行动提案",
        summary="这是 experimental / non-authoritative 的调查员行动提案。",
    )

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/draft-continuity",
        data={
            "investigator_id": "investigator-1",
            "current_turn_index": "1",
            "current_kp_result_json": kp_result.model_dump_json(),
            "current_investigator_result_json": investigator_result.model_dump_json(),
            "current_kp_has_keeper_continuity": "1",
            "current_kp_has_visible_continuity": "1",
            "current_investigator_has_visible_continuity": "1",
            "evaluation_label": "continuity 写法 2",
            "evaluation_note": "先验证 continuity 草稿是否足够顺手。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "已起草 continuity bridge 草稿并填入当前页 textarea；仍需 Keeper 人工审阅、修改并手工触发下一轮。" in html
    assert "已填入 keeper continuity bridge 草稿；仍需人工审阅、修改或清空。" in html
    assert "已填入公开 continuity bridge 草稿；仍需人工审阅、修改或清空。" in html
    assert "keeper draft 起草来源" in html
    assert "本次 keeper continuity draft 已参考当前 Compressed Context。" in html
    assert "已纳入当前轮 AI KP 输出摘要与 AI investigator 输出摘要。" in html
    assert "已参考当前页实验标签 / 评估备注。" in html
    assert "visible draft 起草来源" in html
    assert "本次 visible continuity draft 已参考当前 investigator visible summary。" in html
    assert "已纳入 recent visible events 与当前轮 AI investigator 输出摘要。" in html
    assert "Keeper 暂定保留账册缺页、老板回避和二楼脚步声作为下一轮内部 continuity" in html
    assert "调查员目前只确认了账册缺页、老板回避和二楼脚步声" in html
    assert 'name="keeper_turn_outcome_note"' in html
    assert 'name="visible_turn_outcome_note"' in html
    assert 'name="evaluation_label" value="continuity 写法 2"' in html
    assert len(fake_service.requests) == 2
    keeper_request = fake_service.requests[0]
    visible_request = fake_service.requests[1]
    assert keeper_request.workspace_key == "experimental_ai_keeper_continuity_draft"
    assert visible_request.workspace_key == "experimental_ai_visible_continuity_draft"
    assert "compressed_context" in keeper_request.context
    assert "current_ai_kp_output" in keeper_request.context
    assert "current_ai_investigator_output" in keeper_request.context
    assert keeper_request.context["evaluation_hint"]["label"] == "continuity 写法 2"
    assert "compressed_context" not in visible_request.context
    assert "current_ai_kp_output" not in visible_request.context
    serialized_visible_context = str(visible_request.context)
    assert "private_notes" not in serialized_visible_context
    assert "secret_state_refs" not in serialized_visible_context
    assert "keeper_workflow" not in serialized_visible_context
    assert "evaluation_hint" not in visible_request.context
    assert "Keeper 暂定保留账册缺页" not in serialized_visible_context
    visible_echo_section = html.split("visible draft 起草来源", 1)[1].split("</article>", 1)[0]
    assert "Compressed Context" not in visible_echo_section
    assert "实验标签" not in visible_echo_section
    assert "AI KP 输出摘要" not in visible_echo_section
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_experimental_ai_demo_evaluation_rubric_stays_page_local_and_non_authoritative(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    before_snapshot = _get_snapshot(client, session_id)
    kp_result = _make_experimental_result(
        workspace_key="experimental_ai_kp_demo",
        task_label="AI KP 剧情支架提案",
        title="AI KP 剧情支架提案",
        summary="这是 experimental / non-authoritative 的 AI KP 候选叙事输出。",
    )
    investigator_result = _make_experimental_result(
        workspace_key="experimental_ai_investigator_demo",
        task_label="AI Investigator 行动提案",
        title="AI Investigator 行动提案",
        summary="这是 experimental / non-authoritative 的调查员行动提案。",
    )

    response = client.post(
        f"/app/sessions/{session_id}/experimental-ai-demo/evaluate",
        data={
            "investigator_id": "investigator-1",
            "current_turn_index": "2",
            "current_kp_result_json": kp_result.model_dump_json(),
            "current_investigator_result_json": investigator_result.model_dump_json(),
            "current_kp_has_keeper_continuity": "1",
            "current_kp_has_visible_continuity": "1",
            "current_investigator_has_visible_continuity": "1",
            "evaluation_label": "continuity 写法 2 / 更激进的 KP framing",
            "kp_scene_coherence": "good",
            "kp_pressure_reasonableness": "mixed",
            "investigator_visible_fit": "good",
            "investigator_action_value": "mixed",
            "continuity_stability": "good",
            "drift_or_leak_risk": "good",
            "evaluation_note": "第二轮连续性更稳，但调查员提案略有重复。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "已记录当前页实验评估" in html
    assert "当前页评估回显" in html
    assert "当前实验标签：continuity 写法 2 / 更激进的 KP framing" in html
    assert "AI KP：scene framing 连贯性：好" in html
    assert "AI KP：pressure / next beat 合理性：一般" in html
    assert "第二轮连续性更稳，但调查员提案略有重复。" in html
    assert "不会写入 authoritative state" in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot

    refresh_response = client.get(f"/app/sessions/{session_id}/experimental-ai-demo")

    assert refresh_response.status_code == 200
    refresh_html = refresh_response.text
    assert "已记录当前页实验评估" not in refresh_html
    assert "当前页评估回显" not in refresh_html
    assert "continuity 写法 2 / 更激进的 KP framing" not in refresh_html
    assert "第二轮连续性更稳，但调查员提案略有重复。" not in refresh_html


def test_web_app_keeper_workspace_surfaces_pending_ops_and_legacy_handoffs(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "Keeper Workspace" in html
    assert "主操作区" in html
    assert "Lifecycle" in html
    assert "Combat Control" in html
    assert "待处理事项" in html
    assert "KP Prompts" in html
    assert "Draft Review" in html
    assert "控场摘要" in html
    assert "战斗与伤势" in html
    assert "规则与知识辅助" in html
    assert "未解决事项 / 当前压力" in html
    assert "最近 Keeper 备注" in html
    assert f'action="/app/sessions/{session_id}/keeper/lifecycle"' in html
    assert "只有进行中的会话才能开始或推进战斗顺序。" in html
    assert "KP：秦老板看到调查员翻出旧图纸时，应表现出短暂失态。" in html
    assert "KP 草稿：若调查员继续追问秦老板，应准备对话压力。" in html
    assert f'action="/app/sessions/{session_id}/keeper/prompts/' in html
    assert f'action="/app/sessions/{session_id}/keeper/prompts/' in html
    assert f'action="/app/sessions/{session_id}/draft-actions/' in html
    assert "为这条 Prompt 生成备注草稿" in html
    assert "为这条草稿生成审阅说明" in html
    assert 'name="note"' in html
    assert 'name="editor_notes"' in html
    assert f'/playtest/sessions/{session_id}/keeper#prompt-targets"' in html
    assert f'/playtest/sessions/{session_id}/keeper#draft-review-targets"' in html
    assert f'/playtest/sessions/{session_id}/keeper#combat-flow"' in html
    assert f'/playtest/sessions/{session_id}/keeper#live-control"' in html


def test_web_app_keeper_workspace_reuses_operator_turn_snapshot_panel(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    first_response = client.get(f"/app/sessions/{session_id}/keeper")
    second_response = client.get(f"/app/sessions/{session_id}/keeper")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    html = first_response.text
    assert "Keeper Operator Turn Snapshot" in html
    assert 'id="keeper-operator-turn-snapshot"' in html
    assert "State identity" in html
    assert "Current situation" in html
    assert "Pending review" in html
    assert "Consequence & coverage" in html
    assert "Suggested actions" in html
    assert "KP 首屏概览" in html
    assert html.count('class="summary-card debug-card"') >= 2
    assert session_id in html
    assert "state_version" in html
    assert "旅店账房" in html
    assert "核对账房记录" in html

    panel_marker = 'id="keeper-operator-turn-snapshot"'
    first_panel = first_response.text.split(panel_marker, 1)[1].split(
        '<section class="surface">',
        1,
    )[0]
    second_panel = second_response.text.split(panel_marker, 1)[1].split(
        '<section class="surface">',
        1,
    )[0]
    assert first_panel == second_panel


def test_web_app_investigator_workspace_hides_operator_turn_snapshot_panel(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")

    assert response.status_code == 200
    html = response.text
    assert "Keeper Operator Turn Snapshot" not in html
    assert "keeper_operator_turn_snapshot" not in html
    assert "Consequence & coverage" not in html


def test_keeper_operator_turn_snapshot_panel_escapes_snapshot_text() -> None:
    html = render_keeper_operator_turn_snapshot_panel(
        {
            "canonical_projection": {
                "keeper_operator_turn_snapshot": {
                    "session_id": "session-escape",
                    "state_version": 2,
                    "projection_generated_from_version": 2,
                    "language": "zh-CN",
                    "current_scene_title": "<script>alert(1)</script>",
                    "current_beat_title": "<b>beat</b>",
                    "open_objective_count": 0,
                    "unresolved_consequence_count": 0,
                    "hidden_or_keeper_only_consequence_count": 0,
                    "pending_draft_action_count": 0,
                    "pending_review_count": 0,
                    "needs_explicit_approval_count": 0,
                    "stale_draft_count": 0,
                    "latest_pending_draft_ids": ["draft<1>"],
                    "has_bucket_coverage": True,
                    "has_membership_coverage": False,
                    "has_edge_coverage": False,
                    "coverage_owner_kinds_present": ["bucket<script>"],
                    "top_source_index_keys": ["source<key>"],
                    "top_relation_keys": [],
                    "top_coverage_keys": [],
                    "affected_owner_keys": [],
                    "top_unresolved_consequence_keys": [],
                    "recent_event_count": 1,
                    "latest_canonical_change_version": 2,
                    "latest_event_summary": "<img src=x onerror=alert(1)>",
                    "recent_event_ids": ["event<1>"],
                    "can_rollback": False,
                    "latest_checkpoint_id": None,
                    "checkpoint_count": 0,
                    "rollback_target_version_candidates": [],
                    "suggested_operator_next_actions": ["inspect<bad>"],
                }
            }
        }
    )

    assert "<script>alert(1)</script>" not in html
    assert "<b>beat</b>" not in html
    assert "<img src=x onerror=alert(1)>" not in html
    assert "draft<1>" not in html
    assert "inspect<bad>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;beat&lt;/b&gt;" in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "draft&lt;1&gt;" in html
    assert "inspect&lt;bad&gt;" in html


def test_keeper_operator_turn_snapshot_panel_missing_snapshot_fallback_is_stable() -> None:
    first_html = render_keeper_operator_turn_snapshot_panel({})
    second_html = render_keeper_operator_turn_snapshot_panel({})

    assert first_html == second_html
    assert "Keeper Operator Turn Snapshot" in first_html
    assert "当前没有可用的 keeper operator turn snapshot。" in first_html


def test_web_app_prompt_card_shows_pre_generation_local_context_preview(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "本次生成将使用的局部上下文摘要" in html
    assert "当前 Prompt：" in html
    assert "当前状态 / 类别：" in html
    assert "最近 note：" in html
    assert "最近处理摘要：" in html
    assert "本次草稿将基于当前 prompt 与最近处理上下文生成，不会直接执行任何动作。" in html
    assert "本次已生成的来源回显" not in html
    assert "当前尚未带入。若采纳，将带入Prompt 备注" not in html


def test_web_app_draft_card_shows_pre_generation_local_context_preview(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/keeper")

    assert response.status_code == 200
    html = response.text
    assert "当前草稿：" in html
    assert "当前 review 状态：" in html
    assert "最近 editor note：" in html
    assert "最近 review 摘要：" in html
    assert "本次草稿将基于当前 draft 与最近审阅上下文生成，不会直接执行任何动作。" in html
    assert "本次已生成的来源回显" not in html
    assert "当前尚未带入。若采纳，将带入草稿审阅说明" not in html
    assert "AI supervised draft" not in html


def test_web_app_keeper_workspace_shows_compact_ai_provenance_for_ai_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    ai_payload = _enqueue_fake_keeper_ai_review(client, session_id)

    first_response = client.get(f"/app/sessions/{session_id}/keeper")
    second_response = client.get(f"/app/sessions/{session_id}/keeper")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    html = first_response.text
    assert "AI supervised draft" in html
    assert '<details class="ai-provenance">' in html
    assert '<summary>AI supervised draft' in html
    assert "诊断详情" in html
    assert "fake" in html
    assert "keeper" in html
    assert "valid" in html
    assert "enqueued_review" in html
    assert "context fingerprint: ctx" in html
    assert "proposal fingerprint: proposal" in html
    assert f"ctx {ai_payload['context_fingerprint'][:8]}" in html
    assert f"proposal {ai_payload['proposal']['fingerprint'][:8]}" in html
    assert "version current" in html
    assert "requires approval" in html
    assert "审核提示：AI 草稿不会自动改写权威历史" in html
    assert "raw_context" not in html
    assert "raw_model_output" not in html
    assert "AI_PLAYER_SECRET_MARKER" not in html
    assert first_response.text == second_response.text

    investigator_response = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_response.status_code == 200
    investigator_html = investigator_response.text
    assert "AI supervised draft" not in investigator_html
    assert "keeper_operator_turn_snapshot" not in investigator_html
    assert "source_index" not in investigator_html
    assert "typed_relation_group" not in investigator_html
    assert "typed_coverage_group" not in investigator_html
    assert "owner_coverage" not in investigator_html


def test_web_app_keeper_workspace_marks_ai_provenance_stale_after_state_advances(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _enqueue_fake_keeper_ai_review(client, session_id)

    current_response = client.get(f"/app/sessions/{session_id}/keeper")

    assert current_response.status_code == 200
    current_lines = [
        line.strip()
        for line in current_response.text.splitlines()
        if "AI supervised draft" in line
    ]
    assert current_lines
    assert any("version current" in line for line in current_lines)

    manual_response = client.post(
        f"/sessions/{session_id}/kp-draft",
        json={
            "draft_text": "Manual KP draft advances state after app-shell AI draft enqueue.",
            "structured_action": {"type": "manual_kp_note", "source": "human_keeper"},
            "visibility_scope": "kp_only",
        },
    )
    assert manual_response.status_code == 202

    stale_response = client.get(f"/app/sessions/{session_id}/keeper")

    assert stale_response.status_code == 200
    stale_lines = [
        line.strip()
        for line in stale_response.text.splitlines()
        if "AI supervised draft" in line
    ]
    assert stale_lines
    assert any("version stale" in line for line in stale_lines)
    assert "raw_context" not in stale_response.text
    assert "raw_model_output" not in stale_response.text
    assert "AI_PLAYER_SECRET_MARKER" not in stale_response.text


def test_web_app_keeper_assistant_uses_keeper_context_without_writing_state(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/assistant",
        data={"assistant_task": "note_draft"},
    )

    assert response.status_code == 200
    html = response.text
    assert "主持人备注草稿 结果" in html
    assert "这是非权威辅助输出。" in html
    assert "不会直接改写 authoritative state。" in html
    assert "草稿类型：Prompt 备注草稿" in html
    assert "推荐带入：Prompt 备注" in html
    assert "来源语境：基于当前 keeper workspace 摘要与待处理 prompts。" in html
    assert 'id="keeper-assistant-draft-source"' in html
    assert 'data-adopt-source="keeper-assistant-draft-source"' in html
    assert 'data-adopt-target="prompt-note-' in html
    assert 'data-adopt-status="prompt-note-status-' in html
    assert 'data-adopt-status-text="已带入 Prompt 备注草稿。来源：基于当前 keeper workspace 摘要与待处理 prompts。 当前仍需 Keeper 人工编辑并提交。"' in html
    assert '>带入当前 Prompt 备注框</button>' in html
    assert "当前可采纳：Prompt 备注草稿。来源：基于当前 keeper workspace 摘要与待处理 prompts。 目标：当前 Prompt 备注框。" in html
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.workspace_key == "keeper_workspace"
    assert request.task_key == "note_draft"
    assert request.context["active_prompts"]
    assert "KP：秦老板看到调查员翻出旧图纸时，应表现出短暂失态。" in str(
        request.context["active_prompts"][0]["prompt_text"]
    )
    serialized_context = str(request.context)
    assert "private_notes" not in serialized_context
    assert "secret_state_refs" not in serialized_context
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_keeper_assistant_review_note_adoption_targets_editor_notes(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/assistant",
        data={"assistant_task": "draft_review_note_draft"},
    )

    assert response.status_code == 200
    html = response.text
    assert "草稿审阅说明草稿 结果" in html
    assert "草稿类型：草稿审阅说明草稿" in html
    assert "推荐带入：草稿审阅说明" in html
    assert "来源语境：基于当前 keeper workspace 摘要与待审草稿概览。" in html
    assert 'data-adopt-source="keeper-assistant-draft-source"' in html
    assert 'data-adopt-target="draft-review-note-' in html
    assert '>带入当前草稿审阅说明框</button>' in html
    assert "当前可采纳：草稿审阅说明草稿。来源：基于当前 keeper workspace 摘要与待审草稿概览。 目标：当前草稿审阅说明框。" in html
    assert 'type="button"' in html
    assert 'data-adopt-status="draft-review-status-' in html
    assert 'data-adopt-status-text="已带入 草稿审阅说明草稿。来源：基于当前 keeper workspace 摘要与待审草稿概览。 当前仍需 Keeper 人工编辑并提交。"' in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_keeper_narrative_scaffolding_generates_non_authoritative_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/narrative-assistant",
        data={"assistant_task": "scene_framing", "narrative_note": "已有剧情草稿"},
    )

    assert response.status_code == 200
    html = response.text
    assert "AI-KP Narrative Scaffolding" in html
    assert "下一幕开场建议 结果" in html
    assert "这是非权威辅助输出。" in html
    assert "当前压缩输入来源" in html
    assert "本次 剧情支架建议优先参考当前 Compressed Context。" in html
    assert "压缩范围：当前局势、当前压力 / 未解决事项、当前最该推进方向。" in html
    assert "这是 keeper-side 工作压缩摘要输入，不是已执行结果，也不是 authoritative truth。" in html
    assert "当前输入来源" in html
    assert "本次 剧情支架建议基于当前 Keeper Context Pack。" in html
    assert "摘要范围：局势摘要、未解决事项、当前压力 / 线索方向、当前 narrative_work_note。" in html
    assert "这是 keeper-side 工作摘要输入，不是已执行结果，也不是 authoritative truth。" in html
    assert 'href="#keeper-context-pack"' in html
    assert "查看当前 Keeper Context Pack" in html
    assert "草稿类型：场景开场草稿" in html
    assert "推荐带入：剧情工作备注" in html
    assert "当前对象：当前会话" in html
    assert f"对象标识：{session_id}" in html
    assert "来源语境：基于当前 keeper workspace：旅店账房 / 核对账房记录。" in html
    assert "局部上下文：当前场景/beat、未完成目标、活跃 prompts、近期事件、战斗摘要与最多 4 条运行时提示。" in html
    assert '>带入当前剧情工作备注框</button>' in html
    assert f'data-adopt-target="narrative-work-note-{session_id}"' in html
    assert 'data-adopt-status-text="已带入 场景开场草稿。来源：基于当前 keeper workspace：旅店账房 / 核对账房记录。 当前仍需 Keeper 人工编辑并提交。"' in html
    assert 'data-adopt-flow-status-text="该草稿来自当前 keeper narrative scaffolding。已带入：当前剧情工作备注框。当前仍待 Keeper 人工编辑并提交。"' in html
    assert "当前尚未带入。若采纳，将带入当前剧情工作备注框，之后仍需 Keeper 人工编辑并提交。" in html
    assert "已有剧情草稿" in html
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.workspace_key == "keeper_narrative_scaffolding"
    assert request.task_key == "scene_framing"
    assert "context_pack" in request.context
    assert "compressed_context" in request.context
    assert request.context["context_pack"]["identity"]["current_scene"] == "旅店账房"
    assert request.context["compressed_context"]["current_scene"] == "旅店账房"
    assert request.context["compressed_context"]["situation_summary"]
    assert request.context["compressed_context"]["next_focus"]
    assert request.context["context_pack"]["prompt_lines"]
    assert request.context["context_pack"]["open_threads"]
    assert request.context["session"]["current_scene"] == "旅店账房"
    assert request.context["active_prompts"]
    assert "runtime_hints" in request.context
    assert "knowledge_hints" in request.context["runtime_hints"]
    serialized_pack = str(request.context["context_pack"])
    serialized_compressed = str(request.context["compressed_context"])
    assert len(serialized_compressed) < len(serialized_pack)
    assert "private_notes" not in serialized_pack
    assert "secret_state_refs" not in serialized_pack
    assert "participants" not in serialized_pack
    assert "private_notes" not in serialized_compressed
    assert "secret_state_refs" not in serialized_compressed
    assert "participants" not in serialized_compressed
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
    serialized_context = str(request.context)
    assert "private_notes" not in serialized_context
    assert "secret_state_refs" not in serialized_context
    assert "participants" not in serialized_context
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_keeper_narrative_note_submit_stays_non_authoritative(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/narrative-note",
        data={"narrative_note": "先把账房的潮气、旧账册和秦老板的视线压力一起摆出来。"},
    )

    assert response.status_code == 200
    html = response.text
    assert "当前剧情工作备注已人工确认" in html
    assert "不会写入 session 主状态" in html
    assert "当前剧情工作备注已人工提交，本轮剧情支架建议链已结束。" in html
    assert "先把账房的潮气、旧账册和秦老板的视线压力一起摆出来。" in html
    assert 'name="narrative_note"' in html
    assert "当前可采纳：场景开场草稿" not in html
    assert "带入当前剧情工作备注框" not in html
    assert "当前尚未带入。若采纳，将带入当前剧情工作备注框，之后仍需 Keeper 人工编辑并提交。" not in html
    assert "当前仍待 Keeper 人工编辑并提交。" not in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_prompt_card_can_generate_object_scoped_assistant_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    _, keeper_view, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    prompt = keeper_view.keeper_workflow.active_prompts[0]
    prompt_id = prompt.prompt_id
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/prompts/{prompt_id}/assistant",
    )

    assert response.status_code == 200
    html = response.text
    assert "当前对象：单条 Prompt" in html
    assert f"对象标识：{prompt_id}" in html
    assert "来源语境：基于当前 prompt：" in html
    assert "及最近处理上下文。" in html
    assert "局部上下文：" in html
    assert "本次生成将使用的局部上下文摘要" in html
    assert "本次已生成的来源回显" in html
    assert "草稿归属：当前 Prompt" in html
    assert "实际参考的局部字段：当前状态 / 类别" in html
    assert "推荐带入目标：Prompt 备注" in html
    assert f'id="prompt-flow-status-{prompt_id}"' in html
    assert "当前尚未带入。若采纳，将带入Prompt 备注，之后仍需 Keeper 人工编辑并提交。" in html
    assert prompt.prompt_text[:12] in html
    assert f'data-adopt-target="prompt-note-{prompt_id}"' in html
    assert 'data-adopt-target="draft-review-note-' not in html
    assert f'data-adopt-flow-status="prompt-flow-status-{prompt_id}"' in html
    assert 'data-adopt-flow-status-text="该草稿来自当前 Prompt 的 assistant 生成。已带入：Prompt 备注框。当前仍待 Keeper 人工编辑并提交。"' in html
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.context["source_object"]["object_kind"] == "prompt"
    assert request.context["source_object"]["object_id"] == prompt_id
    assert request.context["prompt_local_context"]["context_summary"]
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_draft_card_can_generate_object_scoped_assistant_draft(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    _, keeper_view, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    draft = keeper_view.visible_draft_actions[0]
    draft_id = draft.draft_id
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/draft-actions/{draft_id}/assistant",
    )

    assert response.status_code == 200
    html = response.text
    assert "当前对象：单条待审草稿" in html
    assert f"对象标识：{draft_id}" in html
    assert "来源语境：基于当前待审草稿：" in html
    assert "及最近审阅上下文。" in html
    assert "局部上下文：" in html
    assert "本次生成将使用的局部上下文摘要" in html
    assert "本次已生成的来源回显" in html
    assert "草稿归属：当前待审草稿" in html
    assert "推荐带入目标：草稿审阅说明" in html
    assert "最近 editor note：" in html
    assert f'id="draft-flow-status-{draft_id}"' in html
    assert "当前尚未带入。若采纳，将带入草稿审阅说明，之后仍需 Keeper 人工编辑并提交。" in html
    assert draft.draft_text[:12] in html
    assert f'data-adopt-target="draft-review-note-{draft_id}"' in html
    assert 'data-adopt-target="prompt-note-' not in html
    assert f'data-adopt-flow-status="draft-flow-status-{draft_id}"' in html
    assert 'data-adopt-flow-status-text="该草稿来自当前待审草稿的 assistant 生成。已带入：草稿审阅说明框。当前仍待 Keeper 人工编辑并提交。"' in html
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.context["source_object"]["object_kind"] == "draft"
    assert request.context["source_object"]["object_id"] == draft_id
    assert request.context["draft_local_context"]["current_review_status"] == "pending"
    assert "当前 review 状态" in request.context["draft_local_context"]["context_summary"]
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot


def test_web_app_keeper_prompt_submit_requires_manual_post_after_adoption_markup(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    _, keeper_view, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    prompt_id = keeper_view.keeper_workflow.active_prompts[0].prompt_id

    response = client.post(
        f"/app/sessions/{session_id}/keeper/prompts/{prompt_id}/status",
        data={
            "expected_state_version": client.app.state.session_service.repository.get(session_id).state_version,
            "operator_id": KEEPER_ID,
            "status": "acknowledged",
            "note": "先记入主持人备注，再观察调查员是否继续追问。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "Keeper Prompt 已更新" in html
    assert "先记入主持人备注，再观察调查员是否继续追问。" in html
    assert "当前 Prompt 已人工提交，对象卡已恢复默认状态，不再显示上一轮待提交提示。" in html
    assert "本次已生成的来源回显" not in html
    assert "当前尚未带入。若采纳，将带入Prompt 备注" not in html
    assert "已带入：Prompt 备注框" not in html


def test_web_app_keeper_draft_review_submit_requires_manual_post_after_adoption_markup(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    _, keeper_view, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    draft_id = keeper_view.visible_draft_actions[0].draft_id

    response = client.post(
        f"/app/sessions/{session_id}/draft-actions/{draft_id}/review",
        data={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "editor_notes": "采用这条草稿，但仍由 Keeper 手工确认后提交。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "Draft Review 已提交" in html
    assert "采用这条草稿，但仍由 Keeper 手工确认后提交。" in html
    assert len(response.history) == 1 and response.history[0].status_code == 303
    assert response.request.method == "GET"
    assert "刷新不会再次审稿" in html
    assert "此回执不会改变其他草稿；当前待审对象仍需逐项核对。" in html
    assert "本次已生成的来源回显" not in html
    assert "当前尚未带入。若采纳，将带入草稿审阅说明" not in html
    assert "已带入：草稿审阅说明框" not in html


def test_web_app_investigator_workspace_preserves_secret_boundary_and_action_groups(
    client: TestClient,
) -> None:
    session_id = _start_investigator_ui_session(
        client,
        participants=[
            make_participant("investigator-1", "林舟"),
            make_participant("investigator-2", "周岚"),
        ],
    )

    response = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")

    assert response.status_code == 200
    html = response.text
    assert "调查员工作区" in html
    assert "常驻状态" in html
    assert "可见线索" in html
    assert "行动与检定" in html
    assert "主要动作" in html
    assert "战斗摘要" in html
    assert "私有备注" in html
    assert f'action="/app/sessions/{session_id}/investigator/investigator-1/skill-check"' in html
    assert f'action="/app/sessions/{session_id}/investigator/investigator-1/attribute-check"' in html
    assert "理智检定只能由 Keeper 在进行中的会话里发起" in html
    assert f'action="/app/sessions/{session_id}/investigator/investigator-1/san-check"' not in html
    assert 'name="success_loss"' not in html
    assert 'name="failure_loss"' not in html
    assert "Keeper 监督战斗" in html
    assert "不接受玩家手填数值" in html
    assert f'action="/app/sessions/{session_id}/investigator/investigator-1/melee-attack"' not in html
    assert f'action="/app/sessions/{session_id}/investigator/investigator-1/ranged-attack"' not in html
    assert 'name="attack_target_value"' not in html
    assert 'name="defense_target_value"' not in html
    assert 'name="damage_expression"' not in html
    assert '<select name="first_aid_skill_name" required>' in html
    assert '<option value="急救">急救 (30)</option>' in html
    assert "林舟 的私人笔记" in html
    assert "周岚 的私人笔记" not in html
    assert "会话生命周期" not in html
    assert "实时控场" not in html
    assert "/keeper/lifecycle" not in html
    assert f'/playtest/sessions/{session_id}/investigator/investigator-1"' in html


def test_web_app_keeper_actions_update_lifecycle_combat_and_wound_follow_up(
    client: TestClient,
    monkeypatch,
) -> None:
    target = make_participant("investigator-1", "林舟")
    attacker = make_participant("investigator-2", "周岚")
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": whispering_guesthouse_payload(),
            "participants": [target, attacker],
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]

    activate_response = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activate_response.status_code == 200
    activate_html = activate_response.text
    assert "会话生命周期已更新" in activate_html
    assert "会话状态已切换为进行中" in activate_html

    combat_response = client.post(
        f"/app/sessions/{session_id}/keeper/combat/start",
        data={"operator_id": KEEPER_ID, "starting_actor_id": "investigator-2"},
    )
    assert combat_response.status_code == 200
    combat_html = combat_response.text
    assert "战斗流程已更新" in combat_html
    assert "已建立战斗顺序" in combat_html
    assert "推进到下一位行动者" in combat_html

    fixed_rolls = iter(
        [
            D100Roll(
                unit_die=3,
                tens_dice=[2],
                selected_tens=2,
                total=23,
                target=55,
                outcome=RollOutcome.HARD_SUCCESS,
            ),
            D100Roll(
                unit_die=2,
                tens_dice=[6],
                selected_tens=6,
                total=62,
                target=40,
                outcome=RollOutcome.FAILURE,
            ),
        ]
    )
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, *, seed=None, bonus_dice=0, penalty_dice=0: next(fixed_rolls)
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 11,
    )

    attack_response = client.post(
        f"/playtest/sessions/{session_id}/investigator/investigator-2/melee-attack",
        data={
            "melee_target_actor_id": "investigator-1",
            "attack_label": "斗殴",
            "attack_target_value": "55",
            "defense_mode": "dodge",
            "defense_label": "闪避",
            "defense_target_value": "40",
        },
    )
    assert attack_response.status_code == 200

    damage_response = client.post(
        f"/playtest/sessions/{session_id}/investigator/investigator-2/damage-resolution",
        data={
            "damage_target_actor_id": "investigator-1",
            "damage_expression": "1d6+1",
            "damage_bonus_expression": "",
            "armor_value": "0",
        },
    )
    assert damage_response.status_code == 200

    before_keeper_response = client.get(f"/app/sessions/{session_id}/keeper")
    assert before_keeper_response.status_code == 200
    before_keeper_html = before_keeper_response.text
    assert "保留抢救窗口" in before_keeper_html
    assert "确认死亡" in before_keeper_html

    resolve_response = client.post(
        f"/app/sessions/{session_id}/keeper/wounds/investigator-1/resolve",
        data={
            "operator_id": KEEPER_ID,
            "resolution": "confirm_death",
        },
    )
    assert resolve_response.status_code == 200
    resolve_html = resolve_response.text
    assert "伤势后续已裁定" in resolve_html
    assert "已确认林舟死亡" in resolve_html

    snapshot = _get_snapshot(client, session_id)
    target_state = snapshot["character_states"]["investigator-1"]
    assert target_state["death_confirmed"] is True
    assert target_state["rescue_window_open"] is False


def test_web_app_investigator_actions_run_inside_shell(
    client: TestClient,
    monkeypatch,
) -> None:
    target = make_participant("investigator-1", "林舟")
    healer = make_participant("investigator-2", "周岚")
    healer["character"]["skills"]["急救"] = 60
    session_id = _start_investigator_ui_session(client, participants=[target, healer])

    skill_response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/skill-check",
        data={"skill_name": "图书馆使用", "dice_modifier": "normal"},
    )
    assert skill_response.status_code == 200
    skill_html = skill_response.text
    assert "最近一次技能检定" in skill_html
    assert "已完成技能检定" in skill_html

    fixed_rolls = iter(
        [
            D100Roll(
                unit_die=3,
                tens_dice=[2],
                selected_tens=2,
                total=23,
                target=55,
                outcome=RollOutcome.HARD_SUCCESS,
            ),
            D100Roll(
                unit_die=2,
                tens_dice=[6],
                selected_tens=6,
                total=62,
                target=40,
                outcome=RollOutcome.FAILURE,
            ),
            D100Roll(
                unit_die=5,
                tens_dice=[2],
                selected_tens=2,
                total=25,
                target=60,
                outcome=RollOutcome.SUCCESS,
            ),
        ]
    )
    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, *, seed=None, bonus_dice=0, penalty_dice=0: next(fixed_rolls)
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 11,
    )

    attack_response = client.post(
        f"/playtest/sessions/{session_id}/investigator/investigator-2/melee-attack",
        data={
            "melee_target_actor_id": "investigator-1",
            "attack_label": "斗殴",
            "attack_target_value": "55",
            "defense_mode": "dodge",
            "defense_label": "闪避",
            "defense_target_value": "40",
        },
    )
    assert attack_response.status_code == 200
    attack_html = attack_response.text
    assert "最近一次攻击结果" in attack_html
    assert "已完成近战攻击判定" in attack_html

    damage_response = client.post(
        f"/playtest/sessions/{session_id}/investigator/investigator-2/damage-resolution",
        data={
            "damage_target_actor_id": "investigator-1",
            "damage_expression": "1d6+1",
            "damage_bonus_expression": "",
            "armor_value": "0",
        },
    )
    assert damage_response.status_code == 200
    damage_html = damage_response.text
    assert "最近一次伤害结算" in damage_html
    assert "已完成伤害结算，目标 HP 已更新" in damage_html

    assert client.post(f"/playtest/sessions/{session_id}/keeper/lifecycle", data={
        "operator_id": "keeper-1", "target_status": "active",
    }).status_code == 200
    first_aid_response = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-2/first-aid",
        data={
            "first_aid_target_actor_id": "investigator-1",
            "first_aid_skill_name": "急救",
            "expected_state_version": _get_snapshot(client, session_id)["state_version"],
        },
    )
    assert first_aid_response.status_code == 200
    first_aid_html = first_aid_response.text
    assert "已保存的紧急急救回执" in first_aid_html
    assert "这次紧急急救结果已保存" in first_aid_html
    assert "状态：濒死（仍可救助）" in first_aid_html
    assert "昏迷但稳定" in first_aid_html

    investigator_response = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_response.status_code == 200
    investigator_html = investigator_response.text
    assert "已稳定" in investigator_html
    assert "短时可救" not in investigator_html


def test_web_app_knowledge_workspace_and_detail_keep_session_backlink(
    client: TestClient,
) -> None:
    session_id = _start_grouped_snapshot_session(client, playtest_group="知识回链")
    _register_text_source(
        client,
        source_id="guesthouse-rules",
        source_title_zh="旅店规则摘录",
        content="侦查检定用于发现地板缝里的隐藏纸条。",
    )

    response = client.get(f"/app/knowledge?session_id={session_id}")

    assert response.status_code == 200
    html = response.text
    assert "准备资料 / 模板卡 / 扫描" in html
    assert "旅店规则摘录" in html
    assert "登记或扫描资料" in html
    assert f'href="/app/sessions/{session_id}"' in html
    assert f'/app/knowledge/guesthouse-rules?session_id={session_id}"' in html
    assert 'href="/playtest/knowledge"' in html

    detail_response = client.get(
        f"/app/knowledge/guesthouse-rules?session_id={session_id}"
    )

    assert detail_response.status_code == 200
    detail_html = detail_response.text
    assert "资料摘要" in detail_html
    assert "内容预览" in detail_html
    assert "侦查检定用于发现地板缝里的隐藏纸条。" in detail_html
    assert "Knowledge Assistant" in detail_html
    assert "Local LLM 未启用" in detail_html
    assert 'action="/app/knowledge/guesthouse-rules/working-note"' in detail_html
    assert 'name="working_note"' in detail_html
    assert f'href="/app/knowledge?session_id={session_id}"' in detail_html
    assert 'href="/playtest/knowledge/guesthouse-rules"' in detail_html


def test_web_app_knowledge_assistant_uses_source_preview_without_session_private_state(
    client: TestClient,
) -> None:
    session_id = _start_grouped_snapshot_session(client, playtest_group="知识助手")
    _register_text_source(
        client,
        source_id="assistant-source",
        source_title_zh="助手测试资料",
        content="旧账册暗示地下储物间与消失的住客登记存在关联。",
    )
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_source = client.app.state.knowledge_service.get_source("assistant-source").model_dump(
        mode="json"
    )

    response = client.post(
        "/app/knowledge/assistant-source/assistant",
        data={
            "assistant_task": "follow_up_questions",
            "session_id": session_id,
            "working_note": "已有手工假说",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "可追问问题 结果" in html
    assert "这是非权威辅助输出。" in html
    assert "当前可采纳草稿" in html
    assert "草稿类型：追问问题草稿" in html
    assert "推荐带入：知识工作备注" in html
    assert "当前对象：当前资料" in html
    assert "对象标识：assistant-source" in html
    assert "来源语境：基于当前资料：助手测试资料（assistant-source）的摘要与预览。" in html
    assert "局部上下文：当前资料摘要、预览片段与已展示提取结果，不含未展示的 session 私密信息。" in html
    assert "带入当前页工作备注框" in html
    assert 'data-adopt-target="knowledge-work-note-assistant-source"' in html
    assert (
        'data-adopt-status-text="已带入 追问问题草稿。来源：基于当前资料：助手测试资料（assistant-source）的摘要与预览。 当前仍需人工编辑并提交。"'
        in html
    )
    assert (
        'data-adopt-flow-status-text="该草稿来自当前资料页的 assistant 生成。已带入：当前页工作备注框。当前仍待人工编辑并提交。"'
        in html
    )
    assert "当前尚未带入。若采纳，将带入当前页工作备注框，之后仍需人工编辑并提交。" in html
    assert "已有手工假说" in html
    after_source = client.app.state.knowledge_service.get_source("assistant-source").model_dump(
        mode="json"
    )
    assert before_source == after_source
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.workspace_key == "knowledge_detail"
    assert request.task_key == "follow_up_questions"
    assert "source" in request.context
    assert "preview_chunks" in request.context
    serialized_context = str(request.context)
    assert "participants" not in serialized_context
    assert "private_notes" not in serialized_context
    assert "session_id':" not in serialized_context


def test_web_app_knowledge_working_note_submit_stays_non_authoritative(
    client: TestClient,
) -> None:
    _register_text_source(
        client,
        source_id="note-source",
        source_title_zh="工作备注资料",
        content="旧账册里反复出现 204 房、地窖和搬运时间的对应关系。",
    )
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_source = client.app.state.knowledge_service.get_source("note-source").model_dump(
        mode="json"
    )

    response = client.post(
        "/app/knowledge/note-source/working-note",
        data={
            "working_note": "假说：204 房的住客登记和地窖搬运时间存在对应关系。",
        },
    )

    assert response.status_code == 200
    html = response.text
    assert "当前页工作备注已人工确认" in html
    assert "不会写入 knowledge 主状态" in html
    assert "当前页工作备注已人工提交，本轮 assistant 半手动链已结束。" in html
    assert "假说：204 房的住客登记和地窖搬运时间存在对应关系。" in html
    assert 'name="working_note"' in html
    assert "当前可采纳草稿" not in html
    assert "带入当前页工作备注框" not in html
    assert "当前尚未带入。若采纳，将带入当前页工作备注框，之后仍需人工编辑并提交。" not in html
    assert "当前仍待人工编辑并提交。" not in html
    after_source = client.app.state.knowledge_service.get_source("note-source").model_dump(
        mode="json"
    )
    assert before_source == after_source


def test_web_app_recap_page_joins_timeline_and_review_shell(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)

    response = client.get(f"/app/sessions/{session_id}/recap")

    assert response.status_code == 200
    html = response.text
    assert "Recap / Review" in html
    assert "Keeper Context Pack" in html
    assert "Compact Recap / 压缩工作摘要" in html
    assert 'id="keeper-context-pack"' in html
    assert "当前局势一句话" in html
    assert "当前局势摘要" in html
    assert "最近时间线" in html
    assert "Audit / Review" in html
    assert "Closeout 摘要" in html
    assert "我趁老板转身时抽出柜台后的旧图纸并溜进账房。" in html
    assert f'/app/sessions/{session_id}/keeper"' in html
    assert f'/playtest/sessions/{session_id}/recap"' in html


def test_web_app_recap_assistant_generates_draft_without_mutating_state(
    client: TestClient,
) -> None:
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    fake_service = _FakeLocalLLMService()
    client.app.state.local_llm_service = fake_service
    before_snapshot = _get_snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/recap/assistant",
        data={"assistant_task": "recap_draft"},
    )

    assert response.status_code == 200
    html = response.text
    assert "Recap Assistant" in html
    assert "本局 recap 草稿 结果" in html
    assert "这是非权威辅助输出。" in html
    assert "当前压缩输入来源" in html
    assert "本次 recap 建议优先参考当前 Compressed Context。" in html
    assert "压缩范围：当前局势、当前压力 / 未解决事项、当前最该推进方向。" in html
    assert "这是 keeper-side 工作压缩摘要输入，不是已执行结果，也不是 authoritative truth。" in html
    assert "当前输入来源" in html
    assert "本次 recap 建议基于当前 Keeper Context Pack。" in html
    assert "摘要范围：局势摘要、未解决事项、当前压力 / 线索方向。" in html
    assert "这是 keeper-side 工作摘要输入，不是已执行结果，也不是 authoritative truth。" in html
    assert 'href="#keeper-context-pack"' in html
    assert "查看当前 Keeper Context Pack" in html
    after_snapshot = _get_snapshot(client, session_id)
    assert before_snapshot == after_snapshot
    assert len(fake_service.requests) == 1
    request = fake_service.requests[0]
    assert request.workspace_key == "session_recap"
    assert "context_pack" in request.context
    assert "compressed_context" in request.context
    assert request.context["context_pack"]["identity"]["current_scene"] == "旅店账房"
    assert request.context["compressed_context"]["current_scene"] == "旅店账房"
    assert request.context["compressed_context"]["situation_summary"]
    assert request.context["compressed_context"]["next_focus"]
    serialized_context = str(request.context)
    serialized_pack = str(request.context["context_pack"])
    serialized_compressed = str(request.context["compressed_context"])
    assert len(serialized_compressed) < len(serialized_pack)
    assert "private_notes" not in serialized_context
    assert "own_private_state" not in serialized_context
    assert "participants" not in str(request.context["context_pack"])
    assert "private_notes" not in serialized_compressed
    assert "secret_state_refs" not in serialized_compressed
    assert "participants" not in serialized_compressed
    assert "private_notes" not in html
    assert "secret_state_refs" not in html
