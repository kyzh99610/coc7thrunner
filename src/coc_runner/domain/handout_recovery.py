"""Losing one working copy does not revoke knowledge or previously delivered excerpts."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MAX_CHANGES = 512
Choice = Literal["lose", "search", "withdraw", "retry", "recover", "replace"]
PLAYER_CHOICES = {"search", "withdraw"}
RESTORED = {"recover", "replace"}


class CopyChange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    step_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    choice: Choice
    owner: str = Field(min_length=1, max_length=80)
    clue_id: str = Field(min_length=1, max_length=160)
    site: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=300)

    def evidence(self) -> dict[str, str]:
        return {"step_id": self.step_id, "fingerprint": sha256(self.model_dump_json().encode()).hexdigest()}


@dataclass(frozen=True)
class MissingCopy:
    loss: CopyChange
    request: CopyChange | None = None
    hint: str = ""

    def apply(self, step: CopyChange) -> MissingCopy | None:
        if step.site != self.loss.site:
            raise ValueError("重查地点与遗失记录不一致。")
        if step.choice == "replace":
            return None
        if step.choice == "search" and not self.request:
            return MissingCopy(self.loss, step, self.hint)
        if self.request:
            if step.choice == "recover":
                return None
            if step.choice in {"retry", "withdraw"}:
                return MissingCopy(self.loss, hint=step.text if step.choice == "retry" else self.hint)
        raise ValueError("没有对应的待处理重查，或已重复提交。")


Copies = dict[tuple[str, str], MissingCopy]


def missing_copies(session: SessionState) -> Copies:
    active: Copies = {}
    for step in session.handout_changes:
        key = (step.owner, step.clue_id)
        if step.choice == "lose" and key not in active:
            active[key] = MissingCopy(step)
        elif key in active:
            if updated := active[key].apply(step):
                active[key] = updated
            else:
                del active[key]
        else:
            raise ValueError("资料重查缺少遗失记录。")
    return active


def source_sites(session: SessionState) -> dict[str, tuple[str, ...]]:
    scenario = session.scenario
    if not (draft := scenario.authoring_source):
        return {}
    return {
        f"{scenario.scenario_id}.clue.{c.key}": tuple(
            f"{scenario.scenario_id}.scene.{key}" for key, _ in c.source_pairs
        ) for c in draft.clues if c.player_handout
    }


def validate_copy_history(session: SessionState) -> None:
    from coc_runner.domain.models import AuditActionType, ParticipantKind

    records = [a for a in session.audit_log if a.action == AuditActionType.HANDOUT_RECOVERY]
    steps = session.handout_changes
    if not steps and not records:
        return
    ids = {step.step_id for step in steps}
    if any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        records = [a for a in records if a.subject_id in ids]
    if len(steps) != len(ids) or len(steps) != len(records):
        raise ValueError("资料重查与审核记录不一致。")
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    sites = source_sites(session)
    for step, audit in zip(steps, records, strict=True):
        operator = step.owner if step.choice in PLAYER_CHOICES else session.keeper_id
        if (step.owner not in humans or step.site not in sites.get(step.clue_id, ())
                or audit.actor_id != operator or audit.subject_id != step.step_id or audit.details != step.evidence()):
            raise ValueError("资料重查的出处、当事人或审核记录不一致。")
    missing_copies(session)


def accessible_sites(session: SessionState, owner: str) -> dict[str, str]:
    """No new place names from Keeper notes, gated paths or custom scene framing."""
    from coc_runner.domain.investigator_location import investigator_scene
    from coc_runner.domain.investigator_travel_request import can_use_direct_travel_confirmation
    from coc_runner.domain.scene_knowledge import known_scene_introductions

    here = investigator_scene(session, owner)
    return {key: scene.title for key, scene in known_scene_introductions(session, owner).items()
            if (key == here.scene_id and here.title == scene.title and here.summary == scene.summary)
            or can_use_direct_travel_confirmation(session, owner, key)}


def at_source(session: SessionState, owner: str, site: str) -> bool:
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.investigator_activity import active_action_block_reason
    from coc_runner.domain.investigator_location import present_investigators_at_scene

    return (pairing_allowed(session) and not active_action_block_reason(session, owner)
            and owner in present_investigators_at_scene(session, site)
            and site in accessible_sites(session, owner))


def loss_options(session: SessionState, owner: str) -> dict[str, dict[str, str]]:
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.investigator_activity import active_action_block_reason
    from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
    from coc_runner.domain.scenario_handouts import investigator_originals

    if (not pairing_allowed(session) or active_action_block_reason(session, owner)
            or owner not in present_investigators_at_scene(session, investigator_scene(session, owner).scene_id)):
        return {}
    held = investigator_originals(session, owner)
    if not held:
        return {}
    available = accessible_sites(session, owner)
    return {key: {site: available[site] for site in sites if site in available}
            for key, sites in source_sites(session).items() if key in held and any(s in available for s in sites)}
