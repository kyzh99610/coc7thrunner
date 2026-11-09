from __future__ import annotations

import hashlib
import hmac
import random
import re
import secrets
from collections.abc import Callable

from coc_runner.domain.character_rolls import (
    StandardInvestigatorRoll,
    roll_standard_investigator,
)


class InvestigatorRollService:
    """One unpredictable, repeatable roll per draft ID and private workspace key."""

    def __init__(self, *, secret: bytes | None = None) -> None:
        self._secret = secret if secret is not None else secrets.token_bytes(32)

    def _generator(self, creation_request_id: str, purpose: bytes) -> random.Random:
        if re.fullmatch(r"[a-f0-9]{32}", creation_request_id) is None:
            raise ValueError("人物卡请求标识无效；请重新打开创建页。")
        # Keyed seeds prevent duplicate POSTs becoming rerolls, without a cache or DB write.
        seed = hmac.digest(
            self._secret, purpose + b":" + creation_request_id.encode("ascii"),
            hashlib.sha256,
        )
        return random.Random(int.from_bytes(seed, "big"))

    def for_draft(self, creation_request_id: str) -> StandardInvestigatorRoll:
        generator = self._generator(creation_request_id, b"character-roll-v1")
        return roll_standard_investigator(lambda: generator.randint(1, 6))

    def age_dice(self, creation_request_id: str) -> Callable[[int], int]:
        generator = self._generator(creation_request_id, b"character-age-v1")
        return lambda sides: generator.randint(1, sides)

    def verify(self, creation_request_id: str, raw_receipt: str) -> StandardInvestigatorRoll:
        receipt = StandardInvestigatorRoll.model_validate_json(raw_receipt)
        if receipt != self.for_draft(creation_request_id):
            raise ValueError(
                "原始骰点记录已变更或不属于当前本地存档；没有保存人物卡。"
                "请重新开始，或明确改为手工填写以保留当前数值。"
            )
        return receipt
