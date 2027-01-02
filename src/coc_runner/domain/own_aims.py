"""Whether what somebody secretly wants stands against what the others are about to do."""
from __future__ import annotations

import re

from coc_runner.domain.models import SessionState

_WHOEVER = re.compile("谁|不许|不能让|别让|绝不|拦住|阻止")  # “谁去拉闸，你就剁了谁的手”
_ENDS_IT = re.compile("毁|烧|撕|砸|炸|化掉|除掉|杀")
_SMALL = frozenset("的了把和或者去在上下到进出来就都也还要有是一不掉他她它你们谁人")


def aim_of(session: SessionState, actor_id: str) -> str:
    """Why this investigator has really come, if the module or the Keeper has given him a reason of his own."""
    source, key = session.scenario.authoring_source, session.case_tie_keys.get(actor_id)
    if source and key:
        return next((tie.motivation for tie in source.case_ties if tie.key == key), "")
    private = next((person.secrets for person in session.participants if person.actor_id == actor_id), None)
    return next(iter([*private.personal_goals, *private.private_notes]), "") if private else ""


def stands_against(aim: str, title: str) -> bool:
    """He will not be the one who does it, and he has reason to stop whoever does."""
    deed = set(title) - _SMALL
    return any(len(deed & set(part)) >= 2 or _ENDS_IT.search(part) and _ENDS_IT.search(title)
               for part in re.split("[，。；！？\\n]", aim) if _WHOEVER.search(part))


__all__ = ["aim_of", "stands_against"]
