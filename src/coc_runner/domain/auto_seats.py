"""Which places at one table the local AI has taken over. Off unless the host switches it on."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AutoTable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keeper: bool = False
    seats: list[str] = Field(default_factory=list, max_length=4)
    # Failed rolls their owners have settled for, so the Keeper need not wait for a pushed roll or Luck.
    settled: list[str] = Field(default_factory=list, max_length=64, exclude_if=lambda value: not value)

    @property
    def on(self) -> bool:
        return self.keeper or bool(self.seats)
