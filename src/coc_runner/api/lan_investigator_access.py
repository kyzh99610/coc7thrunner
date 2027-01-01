from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address, ip_address, ip_network
import re
from urllib.parse import parse_qsl

from fastapi import Request
from starlette.requests import ClientDisconnect

from coc_runner.api.web_app_assets import ASSET_PREFIX
from coc_runner.table_address import is_dnd, table_path


_PRIVATE_NETWORKS = tuple(ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}"
_PAGE_NAMES = frozenset({
    "", "changes", "character-card", "character-card.json", "case-history", "recap", "recap/export",
    "investigation-map", "investigation-map.json", "attendance-return", "consultations", "personal-decisions", "memories",
})
# Do not authorize new investigator routes implicitly on the network listener.
_FORM_NAMES = frozenset({
    "action", "action/withdraw", "attendance-return", "attribute-check", "skill-check", "combined-skill-check",
    "requested-check", "companion-relief", "opposed-check", "san-check", "clue-share-requests", "notebook",
    "consultations", "memories", "midway-reply", "open-letter", "answer-visit", "retrace", "field-visits",
    "luck-spends", "push-check-requests", "leave-it", "talk", "rethink", "development/luck", "development/skill", "chase/action",
    "chase/quarry-action", "chase/firearm-attack", "chase/melee-attack", "firearm-aim",
    "firearm-reload", "firearm-repair", "npc-melee-attack", "npc-firearm-attack", "npc-defense",
    "npc-fighting-maneuver", "npc-fighting-maneuver-defense", "npc-firearm-response",
    "npc-automatic-fire", "npc-automatic-fire-response", "npc-automatic-fire-sweep",
    "npc-automatic-fire-sweep-response", "melee-attack", "ranged-attack", "damage-resolution", "first-aid", "dice", "items",
})
_FORM_PATTERNS = tuple(re.compile(pattern) for pattern in (
    rf"notebook/{_SEGMENT}", rf"notebook-shares/{_SEGMENT}(?:/withdraw)?",
    r"reading-pairs/event-[0-9a-f]{32}",
    rf"npc-conversations/{_SEGMENT}/share", rf"san-aftermath/{_SEGMENT}/int-check",
    rf"push-check-authorizations/{_SEGMENT}/execute",
))
_PICTURE = re.compile(r"pictures/[0-9a-f]{64}")
_DND_PAGE_NAMES = frozenset({"", "changes", "recap"})
_DND_FORM_NAMES = frozenset(f"do/{name}" for name in (
    "make", "ready", "remake", "act", "talk", "think-again", "take-back", "roll", "check", "dice", "attack", "quick", "step", "end-turn", "cast", "let-go", "use",
    "turn-back", "hit-die", "level", "item-use", "item-drop", "item-give", "item-add", "item-wear", "take-off", "item-sell", "buy", "stash-take",
    "stash-money", "stash-split", "coins", "notes",
    "card-basic", "card-numbers", "card-attack", "card-attack-add", "card-attack-drop", "card-casting", "card-spell", "card-spell-add",
    "card-spell-drop", "card-slot", "card-feature", "card-feature-drop", "card-resource", "card-resource-drop", "card-proficiencies",
    "card-story",
))
MAX_PLAYER_FORM_BYTES = 32 * 1024


def private_ipv4(value: str) -> IPv4Address:
    try:
        addr = ip_address(value)
    except ValueError as exc:
        raise ValueError("地址要像 192.168.1.20 这样。") from exc
    if not isinstance(addr, IPv4Address) or not any(addr in network for network in _PRIVATE_NETWORKS):
        raise ValueError("玩家入口要用局域网地址。")
    return addr


def valid_session_id(value: str) -> bool:
    return len(value) <= 80 and re.fullmatch(_SEGMENT, value) is not None


@dataclass(frozen=True, slots=True)
class LanInvestigatorAccess:
    session_id: str
    host: str
    port: int

    def __post_init__(self) -> None:
        if str(private_ipv4(self.host)) != self.host:
            raise ValueError("地址要像 192.168.1.20 这样。")
        if not 1024 <= self.port <= 65535:
            raise ValueError("端口请填 1024 到 65535 之间的数字。")
        if not valid_session_id(self.session_id):
            raise ValueError("先选一个团。")

    @property
    def authority(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def join_path(self) -> str:
        return table_path(self.session_id, "join")

    @property
    def invite_url(self) -> str:
        return f"https://{self.authority}{self.join_path}"

    def accepts_connection(self, request: Request) -> bool:
        if request.scope.get("scheme") != "https" or request.headers.getlist("host") != [self.authority]:
            return False
        if request.client is None:
            return False
        try:
            private_ipv4(request.client.host)
        except ValueError:
            return False
        return not any(name in request.headers for name in (
            "forwarded", "x-forwarded-host", "x-forwarded-for", "x-forwarded-proto",
        ))

    def allows(self, request: Request) -> bool:
        path, method = request.url.path, request.method.upper()
        if path.startswith(ASSET_PREFIX):
            return method == "GET"
        raw_path = request.scope.get("raw_path")
        if isinstance(raw_path, bytes) and raw_path != path.encode("utf-8"):
            return False
        if path == self.join_path:
            return method in {"GET", "POST"}
        dnd = is_dnd(self.session_id)
        prefix = table_path(self.session_id, "player" if dnd else "investigator", "")
        if not path.startswith(prefix):
            return False
        actor_id, _, suffix = path.removeprefix(prefix).partition("/")
        if not re.fullmatch(_SEGMENT, actor_id) or path.endswith("/"):
            return False
        if dnd:
            return method == "GET" and suffix in _DND_PAGE_NAMES or method == "POST" and suffix in _DND_FORM_NAMES
        if method == "GET":
            return suffix in _PAGE_NAMES or _PICTURE.fullmatch(suffix) is not None
        return method == "POST" and (suffix in _FORM_NAMES or any(p.fullmatch(suffix) for p in _FORM_PATTERNS))


def _valid_player_form_headers(request: Request) -> bool:
    if request.method != "POST":
        return True
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        return False
    lengths = request.headers.getlist("content-length")
    return (len(lengths) == 1 and re.fullmatch(r"[0-9]{1,5}", lengths[0]) is not None
            and int(lengths[0]) <= MAX_PLAYER_FORM_BYTES
            and not any(key in request.headers for key in ("transfer-encoding", "content-encoding")))


async def valid_player_form(request: Request) -> bool:
    if not _valid_player_form_headers(request):
        return False
    if request.method != "POST":
        return True
    try:
        # Starlette caches the verified bytes for the downstream form parser.
        body = await request.body()
        if len(body) != int(request.headers["content-length"]):
            return False
        encoded = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            return False
        pairs = parse_qsl(encoded, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=128)
    except (ClientDisconnect, UnicodeError, ValueError):
        return False
    return len({key for key, _ in pairs}) == len(pairs)
