"""The battle map, for tables that like one. Without it every distance is up to the people at the table and nothing here objects."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from heapq import heappop, heappush
import re

from coc_runner.dnd.hurting import Hurting
from coc_runner.dnd.models import Creature, Foe, Ground, Hero
from coc_runner.dnd.rules import HELPLESS, Refusal

SQUARE = 5
Spot = tuple[int, int]
_THROW = re.compile(r"(\d+)/(\d+)")
_FEET = re.compile(r"(\d+) 尺")
_AROUND = re.compile(r"(\d+) 尺半径")
_BLOCK = re.compile(r"(\d+) 尺见方")


def read_spot(text: str) -> Spot:
    across, _, down = text.partition(",")
    if not (across.isdigit() and down.isdigit()):
        raise Refusal("先选一格。")
    return int(across), int(down)


def write_spot(spot: Spot) -> str:
    return f"{spot[0]},{spot[1]}"


def apart(one: Spot, other: Spot) -> int:
    """Feet between two squares; a diagonal step counts as five feet too."""
    return max(abs(one[0] - other[0]), abs(one[1] - other[1])) * SQUARE


def distances(reach: str, ranged: bool) -> tuple[int, int, int]:
    """How far an attack reaches with the arm, how far it flies without trouble, and how far at all."""
    flight = _THROW.search(reach)
    near, far = (int(flight[1]), int(flight[2])) if flight else (0, 0)
    first = _FEET.search(reach)
    single = int(first[1]) if first else 5
    if ranged:
        return 0, near or single, far or single
    return single if not flight or first and first.start() < flight.start() else 5, near, far


def spread(reach: str) -> int:
    """How far around its middle a spell spreads, in feet."""
    around, block = _AROUND.search(reach), _BLOCK.search(reach)
    return int(around[1]) if around else int(block[1]) // 2 if block else 0


class Moving(Hurting):
    @property
    def ground(self) -> Ground | None:
        return self.table.fight.ground if self.table.fight else None

    def _map(self) -> Ground:
        if self.ground is None:
            raise Refusal("这场没有用战斗地图。")
        return self.ground

    # ------------------------------------------------------------ laying it out
    def lay_ground(self, wide: int = 0, high: int = 0) -> None:
        """Everybody on their side of the field. The size counts only where nothing has been drawn beforehand."""
        fight = self.table.fight
        if fight is None:
            raise Refusal("现在没有在打。")
        if fight.ground is None:
            drawn = self.table.scene.ground
            fight.ground = drawn.model_copy(deep=True) if drawn else Ground(wide=wide or 14, high=high or 10)
            fight.ground.spots = {}
        for creature in self.everybody():
            if creature.who not in fight.ground.spots and creature.hp:
                self.place(creature)

    def keep_ground(self) -> None:
        """The walls and the rough ground go into the scene, for the next time."""
        ground = self._map()
        self.table.scene.ground = Ground(wide=ground.wide, high=ground.high, walls=ground.walls, rough=ground.rough)

    def clear_ground(self) -> None:
        self._map()
        assert self.table.fight is not None
        self.table.fight.ground = None

    def place(self, creature: Creature) -> None:
        """The first free square near the edge of its side."""
        ground = self.ground
        if ground is None or creature.who in ground.spots:
            return
        ours = isinstance(creature, Hero) or isinstance(creature, Foe) and creature.friendly
        columns = range(1, ground.wide) if ours else range(ground.wide - 2, 0, -1)
        middle = ground.high // 2
        rows = sorted(range(ground.high), key=lambda row: (row % 2 != middle % 2, abs(row - middle)))
        taken = {*ground.walls, *ground.spots.values()}
        spot = next((write_spot((across, down)) for across in columns for down in rows if write_spot((across, down)) not in taken), None)
        if spot:
            ground.spots = {**ground.spots, creature.who: spot}

    def draw(self, spot: str, what: str) -> None:
        """The DM puts a wall or rough ground on a square, or clears it."""
        ground = self._map()
        self._on(ground, read_spot(spot))
        if what not in {"wall", "rough", "clear"}:
            raise Refusal("先选画什么。")
        if what == "wall" and self._stands(spot):
            raise Refusal("那里站着人。")
        ground.walls = [one for one in ground.walls if one != spot] + [spot] * (what == "wall")
        ground.rough = [one for one in ground.rough if one != spot] + [spot] * (what == "rough")

    def put(self, who: str, spot: str) -> None:
        """The DM sets somebody down anywhere."""
        ground, creature = self._map(), self.creature(who)
        self._on(ground, read_spot(spot))
        if spot in ground.walls or self._stands(spot, besides=who):
            raise Refusal("那一格站不下。")
        ground.spots = {**ground.spots, creature.who: spot}

    def _stands(self, spot: str, *, besides: str = "") -> bool:
        """Whether somebody has this square. A fallen foe does not keep one."""
        ground = self._map()
        return any(where == spot and who != besides and (one := self.table.creature(who)) and (one.hp or isinstance(one, Hero)) for who, where in ground.spots.items())

    @staticmethod
    def _on(ground: Ground, spot: Spot) -> None:
        if not (0 <= spot[0] < ground.wide and 0 <= spot[1] < ground.high):
            raise Refusal("那一格在地图外面。")

    # ------------------------------------------------------------ distances
    def spot(self, who: str) -> Spot | None:
        ground = self.ground
        found = ground.spots.get(who) if ground else None
        return read_spot(found) if found else None

    def _gap(self, one: Creature, other: Creature) -> int | None:
        here, there = self.spot(one.who), self.spot(other.who)
        return None if here is None or there is None else apart(here, there)

    def _against(self, one: Creature, other: Creature) -> bool:
        ours = [isinstance(each, Hero) or isinstance(each, Foe) and each.friendly for each in (one, other)]
        return ours[0] != ours[1]

    def _threats(self, creature: Creature) -> Iterator[Hero | Foe]:
        """Enemies who could strike at somebody next to them."""
        for other in self.everybody():
            if self._against(creature, other) and other.hp and not HELPLESS & set(other.condition_names) and not (isinstance(other, Foe) and other.captive):
                yield other

    def _crowded(self, by: Creature) -> bool:
        return any((gap := self._gap(by, other)) is not None and gap <= 5 for other in self._threats(by))

    def _reach(self, by: Creature, prey: Creature, reach: str, ranged: bool, *, anywhere: bool = False) -> tuple[bool, str]:
        """Whether this blow flies, and what the distance does to it. Refuses what cannot get there."""
        gap = self._gap(by, prey)
        if gap is None or anywhere:
            return ranged, "normal"
        arm, near, far = distances(reach, ranged)
        if not ranged and gap <= arm:
            return False, "normal"
        if gap <= far:
            return True, "disadvantage" if gap > near else "normal"
        raise Refusal(f"够不着：{prey.name}在 {gap} 尺外，最远 {max(arm, far)} 尺。")

    def _must_reach(self, by: Creature, other: Creature, feet: int) -> None:
        gap = self._gap(by, other)
        if gap is not None and gap > feet:
            raise Refusal(f"够不着：{other.name}在 {gap} 尺外，最远 {feet} 尺。")

    def caught(self, middle: str, feet: int) -> list[Hero | Foe]:
        """Everybody within this many feet of somebody."""
        heart = self.creature(middle)
        return [one for one in self.everybody() if (gap := self._gap(heart, one)) is not None and gap <= feet and (one.hp or isinstance(one, Hero) and one.fate != "dead")]

    # ------------------------------------------------------------ walking
    def left_to_walk(self, who: str) -> int:
        """Feet left in this creature's turn; nothing when it is not its turn."""
        fight, ground = self.table.fight, self.ground
        if fight is None or ground is None or fight.current != who:
            return 0
        return max(0, self.pace(self.creature(who)) * (1 + ground.dashed) - ground.moved)

    def ways(self, who: str) -> dict[Spot, tuple[int, Spot]]:
        """Every square within reach this turn: its cost in feet, and the square before it."""
        ground, start, walker = self.ground, self.spot(who), self.creature(who)
        if ground is None or start is None:
            return {}
        most = self.left_to_walk(who)
        walls = {read_spot(one) for one in ground.walls}
        rough = set() if walker.flies else {read_spot(one) for one in ground.rough}
        blocked, stood, tight = set(walls), set(), set()
        for one, spot in ground.spots.items():
            other = self.table.creature(one)
            if other is None or one == who or not other.hp and isinstance(other, Foe) or isinstance(walker, Hero) and isinstance(other, Foe) and other.hidden:
                continue  # nobody may learn from the map where something hides
            stood.add(read_spot(spot))
            if self._against(walker, other) or not self.new_rules:
                tight.add(read_spot(spot))
            if self._against(walker, other) and other.hp and not HELPLESS & set(other.condition_names):
                blocked.add(read_spot(spot))
        crawling = 2 if walker.has("倒地") else 1
        found: dict[Spot, tuple[int, Spot]] = {start: (0, start)}
        queue = [(0, start)]
        while queue:
            spent, here = heappop(queue)
            if spent > found[here][0]:
                continue
            for across in (-1, 0, 1):
                for down in (-1, 0, 1):
                    there = here[0] + across, here[1] + down
                    if there == here or there in blocked or not (0 <= there[0] < ground.wide and 0 <= there[1] < ground.high):
                        continue
                    if across and down and (here[0] + across, here[1]) in walls and (here[0], here[1] + down) in walls:
                        continue
                    cost = spent + SQUARE * (crawling + (there in rough or there in tight))
                    if cost <= most and cost < found.get(there, (most + 1, there))[0]:
                        found[there] = cost, here
                        heappush(queue, (cost, there))
        return {spot: way for spot, way in found.items() if spot != start and spot not in stood}

    def step(self, who: str, spot: str, *, careful: bool = False) -> None:
        """Walk there in this creature's own turn. ``careful``: nobody gets to strike at it on the way."""
        ground, walker = self._map(), self.creature(who)
        fight = self.table.fight
        assert fight is not None
        if fight.current != who:
            raise Refusal("现在不是你的回合。" if isinstance(walker, Hero) else f"还没轮到{walker.name}。")
        if isinstance(walker, Hero):
            self.awake(walker)
        goal, here = read_spot(spot), self.spot(who)
        self._on(ground, goal)
        if ground.leap and here and apart(here, goal) <= ground.leap:
            self.put(who, spot)
            ground.leap = 0
            self.note("fight", f"{walker.name}一下子出现在另一个地方。", who=who, only=self._hidden(walker))
            return
        ways = self.ways(who)
        if goal not in ways:
            raise Refusal(f"走不到那里，这一轮还能走 {self.left_to_walk(who)} 尺。")
        path = [goal]
        while path[-1] != here:
            path.append(ways[path[-1]][1] if path[-1] in ways else here)  # type: ignore[arg-type]
        path.reverse()
        lurking = next((one for one in self.table.foes if one.hidden and one.hp and one is not walker and self.spot(one.who) in path), None)
        if lurking:
            goal = self._bumped(walker, lurking, path, ways)
            path = path[:path.index(goal) + 1]
            if goal == here:
                return
        watchers = [] if careful or who in ground.free else self._passed(walker, path)
        ground.moved += ways[goal][0]
        ground.spots = {**ground.spots, who: write_spot(goal)}
        self.note("fight", f"{walker.name}走了 {ways[goal][0]} 尺。", who=who, only=self._hidden(walker))
        self.left_reach(walker, watchers)

    def _bumped(self, walker: Creature, lurking: Foe, path: Sequence[Spot], ways: dict[Spot, tuple[int, Spot]]) -> Spot:
        """Somebody walks into a creature nobody had seen. It shows itself, and the way ends before it."""
        lurking.hidden = False
        self.note("fight", f"{walker.name}撞见了{lurking.name}！", who=walker.who)
        before = path[:path.index(self.spot(lurking.who))]  # type: ignore[arg-type]
        return next((one for one in reversed(before) if one in ways), path[0])

    def _passed(self, walker: Creature, path: Sequence[Spot]) -> list[Hero | Foe]:
        """Whose reach a path leaves."""
        swift = walker.kind.flyby if isinstance(walker, Foe) else isinstance(walker, Hero) and walker.shape is not None and walker.shape.flyby
        if isinstance(walker, Foe) and walker.hidden or walker.has("隐形") or swift:
            return []
        found = []
        for other in self._threats(walker):
            there = self.spot(other.who)
            arm = self._arm(other)
            if there and any(apart(one, there) <= arm < apart(after, there) for one, after in zip(path, path[1:])):
                found.append(other)
        return found

    @staticmethod
    def _arm(creature: Creature) -> int:
        """How far somebody strikes without letting go of the weapon."""
        blows = creature.kind.attacks if isinstance(creature, Foe) else creature.shape.attacks if isinstance(creature, Hero) and creature.shape else getattr(creature, "attacks", [])
        return max((distances(one.reach, False)[0] for one in blows if not one.ranged and not (isinstance(creature, Foe) and one.save and not one.then)), default=0)

    def _walk(self, creature: Creature, feet: int) -> None:
        """Movement that goes into something else, such as getting up."""
        ground = self._map()
        if feet > self.left_to_walk(creature.who):
            raise Refusal(f"这一轮只剩 {self.left_to_walk(creature.who)} 尺了。")
        ground.moved += feet

    def left_reach(self, walker: Hero | Foe, watchers: Sequence[Hero | Foe]) -> None:
        raise NotImplementedError
