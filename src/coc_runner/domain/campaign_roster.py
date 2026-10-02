from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from coc_runner.domain.models import KeeperFollowUpSessionRequest, ParticipantKind, SessionState


def validate_follow_up_roster(
    source: SessionState, request: KeeperFollowUpSessionRequest, *, historical_actor_ids: set[str],
) -> set[str]:
    human_ids = {p.actor_id for p in source.participants if p.kind == ParticipantKind.HUMAN}
    retired = {item.actor_id for item in request.retirements}
    if not retired <= human_ids:
        raise ValueError("只能确认本场人类调查员退场，不能移除 Keeper、AI 或未知身份。")
    retained = human_ids - retired
    if not 1 <= len(retained) + len(request.new_participants) <= 4:
        raise ValueError("下一场须有 1–4 名人类调查员；全部退场时必须加入替补。")
    for participant in request.new_participants:
        if participant.kind != ParticipantKind.HUMAN:
            raise ValueError("替补须为人类调查员，不能由 AI 自动接管席位。")
        if not re.fullmatch(r"investigator-[A-Za-z0-9._-]{1,67}", participant.actor_id):
            raise ValueError("新身份须使用独立的 investigator- 标识。")
        if participant.actor_id == source.keeper_id or participant.actor_id in historical_actor_ids:
            raise ValueError("不能复用本连续团的历史身份，避免继承旧角色的秘密与记忆。")
    return retained


def roster_request_digest(request: KeeperFollowUpSessionRequest) -> str | None:
    if not request.retirements and not request.new_participants:
        return None
    newcomers: list[dict[str, Any]] = []
    for participant in request.new_participants:
        payload = participant.model_dump(mode="json")
        # An omitted card ID is generated on each request; it is not a player identity.
        payload["character"].pop("id", None)
        newcomers.append(payload)
    payload = {
        "retirements": sorted((item.model_dump() for item in request.retirements), key=lambda item: item["actor_id"]),
        "new_participants": newcomers,
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
