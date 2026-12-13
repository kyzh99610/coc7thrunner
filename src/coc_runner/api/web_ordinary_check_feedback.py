from __future__ import annotations

from coc_runner.domain.errors import ConflictError


_FAILURE_COPY = {
    "relief_confirmation_required": "请选择候补并核对技能值、奖惩骰与补位授权；不允许补位时请清空这组选项。",
    "relief_clock_required": "补位按团内日期计次，请先确认团内时钟。",
    "relief_distinct_required": "补位须另选一名未参加首掷的同伴。",
    "relief_already_used": "这名同伴今天已补位，请另选候补或取消补位选项。",
    "companion_skill_only": "协助仅适用于非战斗、非追逐的普通技能检定。请改选技能或清空同伴选项。",
    "companion_confirmation_required": "请选择同伴、填写技能值（1–99），并确认对方愿意帮忙；无需协助请清空同伴选项。",
    "companion_unavailable": "请核对同伴与调查员是否在场、同伴是否空闲，以及行动的读者是否都认识对方。",
    "check_prompt_session_not_active": "请先开始或继续本局，再请求或取消检定。",
    "check_prompt_source_not_pending": "这条声明已处理，或不属于所选调查员。请重新核对行动和角色。",
    "check_prompt_source_already_in_use": "该声明已有检定记录或待审草稿；请先处理原裁定，不要重复创建请求。",
    "check_prompt_already_pending": "该调查员已有待执行的检定；请让其完成，或明确取消原请求后重新指定。",
    "check_prompt_competing_request": "该调查员已有组合或对抗检定；请先完成或取消原请求。",
    "check_prompt_unknown_or_zero_score": "人物卡未登记该能力，或当前能力值为零。请核对当前人物卡后重新选择。",
    "check_prompt_missing_or_closed": "这条检定已执行或取消，不能再次取消。请查看已保存的请求与回执。",
    "现在不是你的战斗行动位；请等待 Keeper 推进顺序。": "现在不是该调查员的战斗行动位；请等待轮到本人，再指定本次操作检定。",
    "本次完整行动已经使用或预留状态已改变，请刷新后确认。": "本次战斗行动已经使用或预留状态已变化。请先核对原操作，再决定是否推进顺序。",
    "请先处理待回应的攻击或战技，再执行其他行动。": "先完成当前攻击或战技的防御回应，再请求其他操作检定。",
    "请先结算待处理伤害，再执行其他行动。": "先由 Keeper 结算待处理伤害，再请求其他操作检定。",
    "只能在本人的定位式追逐行动位指定操作检定。": "请等待该调查员的追逐行动位，再指定操作检定；准备中或待裁定的追逐不能预留操作。",
    "当前行动点不足以预留本次操作；不会借用下一轮 AP。": "当前追逐行动点不足。请减少本次操作的 AP，或先结束行动位；不能借用下一轮 AP。",
    "追逐操作仍待指定检定或 Keeper 裁定后果；请先处理，未掷骰的请求可取消。": "已有追逐操作等待执行或裁定。请先完成原操作；只有尚未掷骰的请求可以取消。",
    "战斗行动位已改变，不能释放旧检定预留。": "战斗行动位已改变，不能释放旧检定预留。请核对当前行动位与原请求。",
}


def ordinary_check_failure_detail(exc: BaseException, *, cancelling: bool = False) -> dict[str, str]:
    marker = exc.args[0] if exc.args and isinstance(exc.args[0], str) else ""
    message = _FAILURE_COPY.get(marker)
    if message is None:
        if isinstance(exc, PermissionError):
            message = "请使用本团的主持人权限操作；不会替调查员执行检定。"
        elif isinstance(exc, LookupError):
            message = "未找到会话或所选请求。请重新打开对应会话核对。"
        elif isinstance(exc, ConflictError):
            message = "桌面或检定记录已变化。请刷新核对现有请求与当前行动位，再明确决定下一步。"
        else:
            message = "请重新选择调查员、行动和技能或属性，核对难度、奖惩骰及当前页面版本。"
    prefix = "检定请求未取消" if cancelling else "检定请求未保存"
    return {"message": f"{prefix}：{message}未掷骰，也未保存本次变更。"}
