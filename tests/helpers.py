from __future__ import annotations

from html import unescape
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, urlsplit

from httpx import Response

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.push_check_workflow import require_pushable_rule_check_receipt
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KPDraftRequest
from coc_runner.domain.scenario_examples import whispering_guesthouse_payload
from coc_runner.domain.scenario_workcopy import workcopy_field_limits

_SCENARIO_FIELDS = {*workcopy_field_limits(), "start_request_id", "workcopy_id", "workcopy_revision"}


def make_character(name: str, *, include_language: bool = True) -> dict:
    character = {
        "name": name,
        "occupation": "记者",
        "age": 28,
        "attributes": {
            "strength": 50,
            "constitution": 55,
            "size": 60,
            "dexterity": 65,
            "appearance": 45,
            "intelligence": 70,
            "power": 60,
            "education": 75,
        },
        "skills": {
            "图书馆使用": 70,
            "侦查": 60,
            "心理学": 50,
        },
    }
    if include_language:
        character["language_preference"] = "zh-CN"
    return character


def make_participant(
    actor_id: str,
    display_name: str,
    kind: str = "human",
    *,
    include_language: bool = True,
    imported_character_source_id: str | None = None,
    character_import_sync_policy: str | None = None,
) -> dict:
    participant = {
        "actor_id": actor_id,
        "display_name": display_name,
        "kind": kind,
        "character": make_character(display_name, include_language=include_language),
        "secrets": {
            "private_notes": [f"{display_name} 的私人笔记"],
            "personal_clues": [f"{display_name} 的私有线索"],
            "personal_goals": [f"{display_name} 的目标"],
            "hidden_flags": [f"{display_name} 的隐藏标记"],
            "knowledge_history": [f"{display_name} 的知识记录"],
        },
    }
    if imported_character_source_id is not None:
        participant["imported_character_source_id"] = imported_character_source_id
    if character_import_sync_policy is not None:
        participant["character_import_sync_policy"] = character_import_sync_policy
    return participant


def make_scenario(
    *,
    include_language: bool = True,
    clues: list[dict] | None = None,
    beats: list[dict] | None = None,
    scenes: list[dict] | None = None,
    npcs: list[dict] | None = None,
    start_scene_id: str | None = None,
) -> dict:
    scenario = {
        "title": "迷雾中的旅店",
        "hook": "调查员收到一封来自旧友的求助信。",
        "starting_location": "阿卡姆河畔旅店",
        "start_scene_id": start_scene_id,
        "tags": ["调查", "悬疑"],
        "scenes": scenes or [],
        "clues": clues or [],
        "beats": beats or [],
        "npcs": npcs or [],
    }
    if include_language:
        scenario["language_preference"] = "zh-CN"
    return scenario


def enqueue_ai_draft(client, session_id: str) -> str:
    """Save a reviewable AI draft that records which table version the AI read."""
    version = client.get(f"/sessions/{session_id}/snapshot").json()["state_version"]
    response = client.post(f"/sessions/{session_id}/kp-draft", json={
        "draft_text": "柜台后的灯闪了一下，像是有人刚刚离开。",
        "visibility_scope": "kp_only",
        "structured_action": {
            "type": "keeper_narration",
            "ai_provenance": {
                "source": "supervised_ai", "role": "keeper",
                "state_version_after": version + 1, "requires_human_approval": True,
            },
        },
    })
    assert response.status_code == 202, response.text[:500]
    return response.json()["draft_action"]["draft_id"]


def story(form: dict[str, str]) -> dict[str, str]:
    """The part of a combined form that belongs to the scenario editor."""
    return {key: value for key, value in form.items() if key in _SCENARIO_FIELDS or key == "add_row"}


class _Controls(HTMLParser):
    """The fields a browser would send for one form on the page."""

    def __init__(self, html: str, action: str) -> None:
        super().__init__(convert_charrefs=True)
        self.values: dict[str, str] = {}
        self.action, self.active, self.textarea, self.select = action, False, "", ""
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            self.active = (attributes.get("action") or "").partition("#")[0].endswith(self.action)
        if not self.active:
            return
        name = attributes.get("name")
        if tag == "input" and name:
            kind = attributes.get("type", "text")
            if kind not in {"file", "submit", "button"} and (kind not in {"checkbox", "radio"} or "checked" in attributes):
                self.values[name] = attributes.get("value") or ""
        elif tag == "textarea" and name:
            self.textarea = name
            self.values[name] = ""
        elif tag == "select" and name:
            self.select = name
        elif tag == "option" and self.select and (self.select not in self.values or "selected" in attributes):
            self.values[self.select] = attributes.get("value") or ""

    def handle_data(self, data: str) -> None:
        if self.active and self.textarea:
            self.values[self.textarea] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.active = False
        elif tag == "textarea":
            self.textarea = ""
        elif tag == "select":
            self.select = ""


def form_values(html: str, action: str) -> dict[str, str]:
    """Untouched values of the form whose address ends with this action."""
    return _Controls(html, action).values


def start_authored(client, form: dict[str, str], *, headers: dict[str, str] | None = None, follow_redirects: bool = True):
    """Press "用它开团" in the scenario editor, then fill in the page it leads to."""
    written = story(form)
    checked = client.post("/app/scenarios/start", data=written, headers=headers, follow_redirects=False)
    if checked.status_code != 303:
        return checked
    page = form_values(client.get(checked.headers["location"]).text, "/app/setup")
    party = {key: value for key, value in form.items() if key not in written or key == "start_request_id"}
    return client.post("/app/setup", data=page | party, headers=headers, follow_redirects=follow_redirects)


def submitted_action_id(response) -> str:
    """The action a player just handed in, as named by the page they are sent back to."""
    return parse_qs(urlsplit(response.headers["location"]).query)["receipt_action_id"][0]


def all_sessions(service) -> list:
    """Every stored campaign; accepts the session service or its repository."""
    repository = getattr(service, "repository", service)
    return [repository.get(session_id) for session_id in repository.list_session_ids()]


def prepare_turn_draft(
    client, session_id: str, source_ids: list[str] | None = None, *, text: str = "雾气里的回答还没有说完。",
    clue_id: str | None = None, scene_id: str | None = None, scope: str = "public", visible_to: list[str] | None = None,
) -> dict:
    """Store a pending draft that would settle the chosen declarations, or every open one."""
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    turn = inspect_player_turn(session)
    chosen = turn.source_actions if source_ids is None else [
        action for action in turn.source_actions if action.action_id in source_ids]
    actors = [action.actor_id for action in chosen]
    effects: dict = {}
    if clue_id:
        shared = scope == "public"
        effects["clue_state_effects"] = [{
            "clue_id": clue_id, "status": "shared_with_party" if shared else "private_to_actor",
            "share_with_party": shared, "add_discovered_by": actors, "add_owner_actor_ids": actors,
            "add_visible_to": [] if shared else visible_to or actors, "discovered_via": "reviewed_turn_draft"}]
    if scene_id:
        effects["scene_transitions"] = [{"scene_id": scene_id}]
    draft = service.submit_kp_draft(session_id, KPDraftRequest(
        draft_text=text, visibility_scope=scope, visible_to=visible_to or [], effects=effects,
        structured_action={"type": "keeper_narration", "resolves_player_actions": True,
                           "source_player_action_ids": [action.action_id for action in chosen] if source_ids is None else source_ids},
    )).draft_action
    return draft.model_dump(mode="json")


def pushable_rule_check_receipts(actions) -> tuple:
    """Every roll that could still be pushed."""
    found = []
    for action in actions:
        try:
            found.append(require_pushable_rule_check_receipt(actions, receipt_action_id=action.action_id, actor_id=action.actor_id))
        except (ValueError, ConflictError):
            pass
    return tuple(found)


def start_guesthouse(client, *, keeper_id: str = "keeper-1") -> str:
    """One investigator and one AI companion in the guesthouse module."""
    response = client.post("/sessions/start", json={
        "keeper_name": "主持人", "keeper_id": keeper_id, "scenario": whispering_guesthouse_payload(),
        "participants": [make_participant("investigator-1", "林舟"), make_participant("ai-1", "测试调查员", kind="ai")],
    })
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


FOG_HARBOR_STEPS = {
    "clue.fog_harbor_footprints": None,
    "clue.fog_harbor_unsent_message": "scene.fog_harbor_inn",
    "clue.fog_harbor_missing_ledger_page": None,
    "clue.fog_harbor_tide_mechanism": "scene.fog_harbor_tower_mechanism",
    "clue.fog_harbor_cave_signal": "scene.fog_harbor_tide_cave",
    "clue.fog_harbor_smuggling_manifest": "scene.fog_harbor_tide_cave",
}


def next_fog_harbor_step(session) -> dict[str, str | None]:
    """The first clue nobody has yet, and where finding it leads a party that is still together."""
    unknown = {clue.clue_id for clue in session.scenario.clues if clue.status == "undiscovered"}
    clue_id = next((clue for clue in FOG_HARBOR_STEPS if clue in unknown), None)
    return {"clue_id": clue_id, "scene_id": None if session.investigator_scenes else FOG_HARBOR_STEPS.get(clue_id)}


def shown_result(page) -> str:
    """What the page says about the action that led here: the dice card, the summary or the short message.

    A result that no longer exists shows nothing but a note that it is gone, which counts as nothing.
    """
    html = page if isinstance(page, str) else page.text
    cards = re.findall(r'<section class="[^"]*"[^>]* data-(?:result|flash)>(.*?)</section>', html, re.S)
    cards = [card for card in cards if "这条记录已经不在了" not in card]
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", " ".join(cards))).split())


_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class _Part(HTMLParser):
    def __init__(self, html: str, node_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self.node_id, self.depth, self.found, self.words = node_id, 0, False, []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.depth == 0 and dict(attrs).get("id") == self.node_id and not self.found:
            self.found, self.depth = True, 1
        elif self.depth and tag not in _VOID_TAGS:
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.depth and tag not in _VOID_TAGS:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth and data.strip():
            self.words.append(data.strip())


def part(html: str, node_id: str) -> str:
    """What a person reads inside the element with this id; empty when it is not on the page."""
    return " ".join(_Part(html, node_id).words)


def can_act(html: str) -> bool:
    """The player's page offers the box for writing the next action."""
    return 'name="action_text"' in html


def opened_session(response: Response) -> str:
    """The campaign that a redirect leads to."""
    return urlsplit(response.headers["location"]).path.split("/")[3]
