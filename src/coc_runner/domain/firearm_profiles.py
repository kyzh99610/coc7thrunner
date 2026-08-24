from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field, field_validator


FIREARM_DAMAGE_EXPRESSION_PATTERN = (
    r"^(?:\d+[dD]\d+|\d+)(?:[+-](?:\d+[dD]\d+|\d+))*$"
)


class FirearmDamageBand(BaseModel):
    maximum_range_yards: int = Field(ge=1, le=5000)
    damage_expression: str = Field(
        min_length=1,
        max_length=40,
        pattern=FIREARM_DAMAGE_EXPRESSION_PATTERN,
    )

    @field_validator("damage_expression", mode="before")
    @classmethod
    def normalize_damage_expression(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return re.sub(r"\s+", "", value).lower()


@dataclass(frozen=True, slots=True)
class ParsedFirearmDamageProfile:
    damage_expression: str
    base_range_yards: int
    range_damage_bands: tuple[FirearmDamageBand, ...] = ()


def parse_firearm_damage_profile(
    *,
    damage_notation: str,
    range_notation: str,
) -> ParsedFirearmDamageProfile:
    damage_parts = _split_notation(damage_notation)
    range_parts = _split_notation(range_notation)
    if len(damage_parts) != len(range_parts):
        raise ValueError("firearm damage and range band counts must match")
    if len(damage_parts) not in {1, 2, 3}:
        raise ValueError("firearm damage profiles require one to three range bands")
    if not all(part.isdigit() for part in range_parts):
        raise ValueError("firearm ranges must be positive integer yards")

    bands = tuple(
        FirearmDamageBand(
            maximum_range_yards=int(range_text),
            damage_expression=damage_text,
        )
        for damage_text, range_text in zip(damage_parts, range_parts, strict=True)
    )
    _validate_ascending_ranges(bands)
    if len(bands) == 1:
        return ParsedFirearmDamageProfile(
            damage_expression=bands[0].damage_expression,
            base_range_yards=bands[0].maximum_range_yards,
        )
    return ParsedFirearmDamageProfile(
        damage_expression=bands[0].damage_expression,
        base_range_yards=bands[0].maximum_range_yards,
        range_damage_bands=bands,
    )


def validate_firearm_damage_bands(
    *,
    damage_expression: str,
    base_range_yards: int,
    range_damage_bands: Sequence[FirearmDamageBand],
) -> None:
    if not range_damage_bands:
        return
    if len(range_damage_bands) not in {2, 3}:
        raise ValueError("range-dependent firearm damage requires two or three bands")
    _validate_ascending_ranges(range_damage_bands)
    first_band = range_damage_bands[0]
    if first_band.maximum_range_yards != base_range_yards:
        raise ValueError("first firearm damage band must match base range")
    if first_band.damage_expression != damage_expression:
        raise ValueError("first firearm damage band must match base damage")


def format_firearm_damage_profile(
    *,
    damage_expression: str,
    base_range_yards: int,
    range_damage_bands: Sequence[FirearmDamageBand],
) -> tuple[str, str]:
    validate_firearm_damage_bands(
        damage_expression=damage_expression,
        base_range_yards=base_range_yards,
        range_damage_bands=range_damage_bands,
    )
    if not range_damage_bands:
        return damage_expression, str(base_range_yards)
    return (
        "/".join(band.damage_expression for band in range_damage_bands),
        "/".join(str(band.maximum_range_yards) for band in range_damage_bands),
    )


def _split_notation(value: str) -> tuple[str, ...]:
    normalized = re.sub(r"\s+", "", str(value)).replace("／", "/")
    if not normalized:
        raise ValueError("firearm damage and range notation must not be blank")
    parts = tuple(normalized.split("/"))
    if any(not part for part in parts):
        raise ValueError("firearm damage and range notation contains an empty band")
    return parts


def _validate_ascending_ranges(
    range_damage_bands: Sequence[FirearmDamageBand],
) -> None:
    ranges = [band.maximum_range_yards for band in range_damage_bands]
    if any(current >= following for current, following in zip(ranges, ranges[1:])):
        raise ValueError("firearm range bands must be strictly ascending")
