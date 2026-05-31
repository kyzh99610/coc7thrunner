from __future__ import annotations

from dataclasses import dataclass
from typing import Any


JsonObject = dict[str, Any]

DEFAULT_DISPLAY_LOCALE = "zh-CN"
DEFAULT_LANGUAGE_PREFERENCE = "zh-CN-first"
DEFAULT_LOCALIZED_COPY_PROFILE = "zh-CN-dev-preview"
SUPPORTED_DISPLAY_LOCALES = (DEFAULT_DISPLAY_LOCALE,)


@dataclass(frozen=True)
class AiSandboxDisplayLocaleMetadata:
    display_locale: str
    language_preference: str
    localized_copy_profile: str

    def to_payload(self) -> JsonObject:
        return {
            "display_locale": self.display_locale,
            "language_preference": self.language_preference,
            "localized_copy_profile": self.localized_copy_profile,
        }


def build_display_locale_metadata(
    display_locale: str = DEFAULT_DISPLAY_LOCALE,
) -> AiSandboxDisplayLocaleMetadata:
    locale = validate_display_locale(display_locale)
    return AiSandboxDisplayLocaleMetadata(
        display_locale=locale,
        language_preference=DEFAULT_LANGUAGE_PREFERENCE,
        localized_copy_profile=DEFAULT_LOCALIZED_COPY_PROFILE,
    )


def display_locale_payload(
    display_locale: str = DEFAULT_DISPLAY_LOCALE,
) -> JsonObject:
    return build_display_locale_metadata(display_locale).to_payload()


def validate_display_locale(display_locale: str) -> str:
    normalized = str(display_locale or "").strip()
    if normalized not in SUPPORTED_DISPLAY_LOCALES:
        supported = ", ".join(SUPPORTED_DISPLAY_LOCALES)
        raise ValueError(f"unsupported display locale: {normalized}; supported: {supported}")
    return normalized
