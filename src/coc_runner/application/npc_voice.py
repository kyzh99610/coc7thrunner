"""One person's answer, drafted by the local model from what that person may know, and read by the Keeper first."""
from __future__ import annotations

import re
from typing import Any

from coc_runner.application.local_llm_service import NpcReplyPayload
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import AuthoritativeActionSource, ScenarioNPC, SessionState, ViewerRole
from coc_runner.domain.npc_conversation import project_common_npc_conversations
from coc_runner.domain.secrets import is_clue_known_to_investigator, is_visible_to_viewer

_RUN = 7


def voices_here(session: SessionState, actor_id: str) -> list[ScenarioNPC]:
    """Those standing where this investigator is."""
    here, runtimes = investigator_scene(session, actor_id).scene_id, session.canonical_state.npc_runtime if session.canonical_state else {}
    return [npc for npc in session.scenario.npcs
            if (runtime := runtimes.get(npc.npc_id)) and runtime.present_in_scene and runtime.active_scene_id == here]


def npc_context(session: SessionState, actor_id: str, audience: list[str], npc: ScenarioNPC) -> dict[str, Any]:
    """His own notes and what was said in front of these people. Nobody else's secrets, and no clue they have not found."""
    said = [record.text for record in project_common_npc_conversations(session.npc_conversations, viewer_ids=audience)
            if record.npc_id == npc.npc_id]
    # What the Keeper sent out counts, in the words the Keeper settled on.
    said += [action.text[:400] for action in session.authoritative_actions
             if action.structured_action.get("npc_reply_id") == npc.npc_id and action.invalidated_by_rollback_version is None
             and action.source_type == AuthoritativeActionSource.REVIEWED_DRAFT and all(is_visible_to_viewer(
                 visibility_scope=action.visibility_scope, visible_to=action.visible_to, viewer_id=actor,
                 viewer_role=ViewerRole.INVESTIGATOR) for actor in audience)]
    return {
        "you_are": {"name": npc.name, "role": npc.role or "", "private_notes": [note[:400] for note in npc.keeper_notes[:6]], "glad_to_say": npc.tells[:6],
                    "attitude": session.canonical_state.npc_runtime[npc.npc_id].stance,
                    "attitude_to_speaker": session.personal_npc_attitudes().get(npc.npc_id, {}).get(actor_id)},
        "place": {"name": (scene := investigator_scene(session, actor_id)).title, "looks_like": scene.summary[:400]},
        "said_before": said[-6:],
    }


def plain_text(text: str) -> str:
    return re.sub(r"[^\w]+", "", text)


ENDS = "。！？!?…"


def sentences(text: str) -> list[str]:
    """Whole sentences with their ends. What stands between quotation marks is never torn apart."""
    parts, start, quoted = [], 0, False
    for index, sign in enumerate(text):
        after = text[index + 1:index + 2]
        if sign == "\n":
            parts += [text[start:index], sign]
            start, quoted = index + 1, False
            continue
        if sign in "“”":
            quoted = sign == "“"
        ends = sign in ENDS and not quoted and after not in ENDS or sign == "”" and text[index - 1:index] in ENDS and after not in {*"，、；：,"}
        if ends and after != "”":
            parts.append(text[start:index + 1])
            start = index + 1
    return [part for part in [*parts, text[start:]] if part]


def runs(*texts: str, size: int = _RUN) -> set[str]:
    return {plain[index:index + size] for text in texts for plain in (plain_text(text),) for index in range(len(plain) - size + 1)}


def slips(session: SessionState, audience: list[str], npc: ScenarioNPC, text: str, declared: str) -> list[str]:
    """What the draft gives away that these people do not know yet, so the Keeper sees it before anyone else does."""
    known = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in audience)]
    heard = runs(declared, *(part for clue in known for part in (clue.title, clue.text)),
                  *(scene.summary for scene in session.scenario.scenes if scene.revealed))
    said, plain = runs(text) - heard, plain_text(text)
    told = [f"还没找到的线索“{clue.title}”" for clue in session.scenario.clues if clue not in known
            and (len(plain_text(clue.title)) >= 4 and plain_text(clue.title) in plain and plain_text(clue.title) not in plain_text(declared)
                 or said & runs(clue.text))]
    return told + (["他自己的底细"] if said & runs(*npc.keeper_notes) else [])


def as_narration(name: str, reply: NpcReplyPayload) -> str:
    line = reply.line.strip().strip("“”\"「」").strip()
    manner = reply.manner.strip().rstrip("。，,；; ")
    manner = manner.removeprefix(name).lstrip("，, ")
    return f"{name}{manner}。“{line}”" if manner else f"{name}说：“{line}”"
