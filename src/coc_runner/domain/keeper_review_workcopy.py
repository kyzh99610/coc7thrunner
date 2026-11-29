from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, field_validator


class KeeperReviewText(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

    final_text: str = Field(min_length=1, max_length=4000)
    editor_notes: str = Field(default='', max_length=1200)

    @field_validator('final_text')
    @classmethod
    def require_review_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError('请输入需要保存的审稿正文。')
        return value


@dataclass(frozen=True, slots=True)
class SavedKeeperReviewWorkCopy:
    draft_id: str
    revision: int
    text: KeeperReviewText | None


@dataclass(frozen=True, slots=True)
class KeeperReviewCopyExpectation:
    draft_id: str
    revision: int
