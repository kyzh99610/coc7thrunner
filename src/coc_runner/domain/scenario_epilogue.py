from collections.abc import Iterable
from typing import Annotated, TypeVar

from pydantic import Field, StringConstraints

from coc_runner.domain.scenario_authoring_limits import MAX_AFTERWORD_LENGTH, ROW_LIMITS


MAX_PERSONAL_EPILOGUES = 4
MAX_PERSONAL_EPILOGUE_LENGTH = 1200
MAX_EPILOGUE_ACTOR_ID_LENGTH = 80
EndingPriority = Annotated[int, Field(ge=1, le=ROW_LIMITS["ending"], strict=True)]
AfterwordText = Annotated[str, StringConstraints(
    strict=True, strip_whitespace=True, min_length=1, max_length=MAX_AFTERWORD_LENGTH, pattern=r"^[^\r\n]+$",
)]

_Ref = TypeVar("_Ref", int, str)


def check_ending_priorities(priorities: Iterable[int | None]) -> None:
    ranked = [value for value in priorities if value is not None]
    if len(ranked) != len(set(ranked)):
        raise ValueError("结局推荐顺位不能重复；不参与推荐的结局请留空。")


def check_afterword_refs(refs: list[_Ref], choices: set[_Ref], excluded: list[_Ref]) -> None:
    if len(set(refs)) != len(refs) or not set(refs) <= choices:
        raise ValueError("个人后日谈须引用不同的单人声明或现场小组声明结果。")
    if set(refs).intersection(excluded):
        raise ValueError("个人后日谈不能引用本结局已排除的结果。")


PersonalEpilogueText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PERSONAL_EPILOGUE_LENGTH),
]
PersonalEpilogues = Annotated[
    dict[Annotated[str, StringConstraints(min_length=1, max_length=MAX_EPILOGUE_ACTOR_ID_LENGTH)], PersonalEpilogueText],
    Field(max_length=MAX_PERSONAL_EPILOGUES),
]


def validate_personal_epilogue_recipients(epilogues: PersonalEpilogues, human_investigator_ids: set[str]) -> None:
    if not epilogues.keys() <= human_investigator_ids:
        raise ValueError("个人尾声只能交给本场的真人调查员；请重新核对接收者。")
