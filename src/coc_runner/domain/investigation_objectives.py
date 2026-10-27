from __future__ import annotations

import unicodedata

from coc_runner.domain.models import KeeperObjectiveCreateRequest, ScenarioScene, SceneObjective, SessionState, SessionStatus


MAX_IMPROVISED_OBJECTIVES = 100


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def plan_improvised_objective(
    session: SessionState, request: KeeperObjectiveCreateRequest,
) -> tuple[ScenarioScene, SceneObjective]:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        raise ValueError("请先开始本局；已结束的旧案不能追加临场调查目标。")
    scene = next((item for item in session.scenario.scenes if item.scene_id == request.target_scene_id), None)
    if scene is None:
        raise ValueError("请选择本局已登记的地点；没有登记目标，也没有创建或公开地点。")
    if sum(item.keeper_only for place in session.scenario.scenes for item in place.scene_objectives) >= MAX_IMPROVISED_OBJECTIVES:
        raise ValueError("本局临场调查目标已达 100 项，请先整理已有记录。")
    existing = [item.text for item in scene.scene_objectives]
    existing.extend(item.text for item in session.progress_state.active_scene_objectives if item.scene_id == scene.scene_id)
    if _normalized(request.objective_text) in {_normalized(text) for text in existing}:
        raise ValueError("这个地点已有相同调查目标，请核对已有进度，不要重复登记。")
    return scene, SceneObjective(text=request.objective_text, keeper_only=True)
