from __future__ import annotations

from datetime import datetime

from coc_runner.domain.models import (
    CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
    CampaignThreadContinuationRecord,
    CampaignUnresolvedThreadMemory,
    CampaignWorldMemory,
    KeeperPromptPriority,
    KeeperPromptStatus,
    QueuedKPPrompt,
)
CAMPAIGN_THREAD_CONTINUATION_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 第10章 主持游戏"
    "（PDF p160+ / 印刷页152+）：Keeper 负责谜题呈现、NPC 扮演与规则最终裁定"
)
CAMPAIGN_THREAD_CONTINUATION_CHARACTER_SHEET_REFERENCE = (
    "COC七版规则空白卡.xlsx · 人物卡/简化卡的 HP、SAN、MP、Luck、技能、状态、资产与随身物品；"
    "案件未解事项与调查员卡长期状态分离"
)


def find_latest_campaign_thread_memory(
    history: list[CampaignWorldMemory],
    *,
    objective_id: str,
) -> tuple[str, CampaignUnresolvedThreadMemory] | None:
    if not history:
        return None
    campaign_memory = history[-1]
    thread = next(
        (
            item
            for item in campaign_memory.unresolved_threads
            if item.source_objective_id == objective_id
        ),
        None,
    )
    if thread is not None:
        return campaign_memory.source_session_id, thread
    return None


def build_campaign_thread_continuation(
    *,
    source_session_id: str,
    thread: CampaignUnresolvedThreadMemory,
    public_note: str | None,
    operator_id: str,
    current_time: datetime,
    source_action_id: str,
) -> tuple[CampaignThreadContinuationRecord, QueuedKPPrompt]:
    prompt = QueuedKPPrompt(
        prompt_text=(
            thread.text
            if thread.public_to_investigators
            else "跟进一条前案 Keeper-only 未解事项（在前案续接区查看）"
        ),
        source_action_id=source_action_id,
        category=CAMPAIGN_THREAD_CONTINUATION_CATEGORY,
        priority=KeeperPromptPriority.HIGH,
        assigned_to=operator_id,
        notes=[
            CAMPAIGN_THREAD_CONTINUATION_RULE_REFERENCE,
            CAMPAIGN_THREAD_CONTINUATION_CHARACTER_SHEET_REFERENCE,
        ],
        status=KeeperPromptStatus.PENDING,
        trigger_reason=(
            f"keeper_confirmed_campaign_thread:{source_session_id}:"
            f"{thread.source_objective_id}"
        ),
        created_at=current_time,
        updated_at=current_time,
    )
    continuation = CampaignThreadContinuationRecord(
        source_session_id=source_session_id,
        source_objective_id=thread.source_objective_id,
        prompt_id=prompt.prompt_id,
        thread_text=thread.text,
        visibility_scope=thread.visibility_scope,
        source_scene_title=thread.source_scene_title,
        source_beat_title=thread.source_beat_title,
        public_to_investigators=thread.public_to_investigators,
        public_note=public_note,
        adopted_by_operator_id=operator_id,
        adopted_at=current_time,
        rules_reference=CAMPAIGN_THREAD_CONTINUATION_RULE_REFERENCE,
        character_sheet_reference=(
            CAMPAIGN_THREAD_CONTINUATION_CHARACTER_SHEET_REFERENCE
        ),
    )
    return continuation, prompt


def campaign_thread_prompt_is_open(prompt: QueuedKPPrompt) -> bool:
    return bool(
        prompt.category == CAMPAIGN_THREAD_CONTINUATION_CATEGORY
        and prompt.status
        in {KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED}
    )
