from typing import Annotated

from pydantic import Field, StringConstraints


MAX_PERSONAL_EPILOGUES = 4
MAX_PERSONAL_EPILOGUE_LENGTH = 1200
MAX_EPILOGUE_ACTOR_ID_LENGTH = 80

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
