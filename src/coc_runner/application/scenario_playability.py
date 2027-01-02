"""How well a finished scenario will run, before anybody sits down to play it.

The importer checks that a story can be finished. This looks for what makes an evening stall, whoever keeps the table: somebody stands in
the room and is nobody in the book, a clue lies in a drawer no player has heard of, a place that points nowhere. Advice, never an obstacle."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
import re

from coc_runner.application.npc_voice import runs
from coc_runner.application.what_stands import TRADE
from coc_runner.domain.going_by import goes_by, other_names
from coc_runner.domain.scenario_beat_outcome import shown_when_done
from coc_runner.domain.scenario_authoring import AuthoredClue, AuthoredNPC, AuthoredScene, ScenarioAuthoringDraft

_SOMEBODY = re.compile(f"[一二两三几那][位名]([^，。；：“”！？的]{{2,10}})|({TRADE.pattern}|[值当]班员|[邮船杂电矿木民农]工|修[复理]师|登记员|调度员|播音员|管理员|售票员|乘务员|守夜人|学徒|徒弟|孩子|老[人太头]|房客|寡妇)")
_SILENT = re.compile("尸|画像|照片|遗像|塑像|雕像|去世|已故|死去|失踪|不在|空无一人")
_EMPTY_WORDS = set("仔细 检查 查看 观察 搜查 搜索 寻找 询问 打听 通过 进行 现场 发现 看看 翻看 翻找 比对 对照 核对 辨认 里面 上面 下面 旁边 后面 前面 一下 地方 东西 什么 时候 有没 没有 之后 以后".split())
_KIN = re.compile("[兄弟哥姐妹父母爸妈爷奶儿女孙叔伯姑舅侄夫妻]")
_VERDICT = re.compile("成功|失败|完成|达成|结局|真相大白")
_ONLY_AFTER = re.compile("先[让要得把叫给告]|才[肯会能答]|以前[，不]|之前[，不]|得先|要先")
_YEAR = re.compile(r"(?<!\d)(?:1[5-9]|20)\d\d ?年|[一二][零〇一二三四五六七八九]{3}年|[一二三四五六七八九十]+年代|民国|\d\d ?年代")


@dataclass(frozen=True, slots=True)
class Advice:
    where: str
    what: str


def _pairs(*texts: str) -> set[str]:
    return {pair for pair in runs(*texts, size=2) if pair not in _EMPTY_WORDS}


def _names(title: str, text: str) -> bool:
    """“Go and see the weigher” names the weighing house by the west gate well enough."""
    words = _pairs(title)
    return title in text or len(words & _pairs(text)) >= max(1, round(.34 * len(words)))


def _about(npc: AuthoredNPC) -> str:
    return f"{npc.name}{npc.role}"


def _nobody_in_the_book(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    known = "".join(map(_about, draft.npcs))
    for scene in draft.scenes:
        if _SILENT.search(scene.summary):
            continue
        for found in _SOMEBODY.finditer(scene.summary):
            who = (found[1] or found[2]).strip()
            if not runs(who, size=2) & runs(known, size=2) and not any(npc.name in scene.summary and npc.initial_scene == scene.key for npc in draft.npcs):
                yield Advice(scene.title, f"样子里站着“{who}”，人物里却没有这个人。玩家一定会去跟他说话：给他一个名字，写几句“有人问就肯说的话”。")
                break


_OPENS_HIS_MOUTH = (re.compile("(?:是|叫)([一-鿿]{2,4})，[^。！？“]{0,20}$"),
                    re.compile("(?:^|[。！？；\n])([一-鿿]{2,4}?)(?:压低了?[嗓声][子门音]|低声|小声|悄声|大声|忽然|突然|一直|总)?(?:说|道|喊|问|嚷|念叨|嘟囔|开口)[^。“，]{0,6}[：，]?$"))
_FROM_AFAR = re.compile("信|电话|电报|广播|留言|[字纸]条|日记|录音|话筒|传说|老话")
_NOBODY_IN_PARTICULAR = re.compile("[他她它你我您们谁]|有人|大家")


def _speaks_first(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    """Whoever lets them in has the first word, and is the first one they turn round to."""
    everybody = [npc.name for npc in draft.npcs]
    known = runs(*map(_about, draft.npcs), size=2)
    for lead in draft.hook.split("“")[:-1]:
        before = re.sub("^[^”]*”", "", lead)
        said = next((found[1] for sign in _OPENS_HIS_MOUTH if (found := sign.search(before))), "")
        if said and not _NOBODY_IN_PARTICULAR.search(said) and not _FROM_AFAR.search(before[before.rfind("。") + 1:]) and not runs(said, size=2) & known and not any(
                called in before[before.rfind("。") + 1:] for name in everybody for called in goes_by(name, everybody)):
            yield Advice("开场", f"“{said}”在开场里开口说了话，人物里却没有这个人。玩家第一个要问的多半就是他：给他一张人物卡，或者写明他说完就走了。")


def _people(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    for npc in draft.npcs:
        lines = [line for line in npc.tells.splitlines() if line.strip()]
        if npc.initial_scene is None:
            if lines and not any(npc.name in text for text in (*(scene.summary for scene in draft.scenes), *(scene.keeper_notes for scene in draft.scenes))):
                yield Advice(npc.name, "写了他会说的话，却没写他在哪里，玩家可能永远遇不到他。")
            continue
        if len(lines) < 3:
            yield Advice(npc.name, f"“有人问就肯说的话”只有 {len(lines)} 句。写到三四句：一句带时间，一句带数目或人名，一句说出可以再去问谁、去哪里。没写的，主持人只好现编。")
        elif not re.search(r"[零一两二三四五六七八九十百半几\d]+ ?(?:点|年|天|个|次|岁|人|号|月|口|块|间|把|只|张)|礼拜|星期|昨|前天|去年|今[早天晚]", npc.tells):
            yield Advice(npc.name, "他说的话里没有一个时间，也没有一个数目。玩家最爱问“几点”“几个”“多久”。")
    for at, one in enumerate(draft.npcs):
        for other in draft.npcs[at + 1:]:
            if _KIN.search(f"{one.role}{other.role}") and (one.name[0] == other.name[0] or set(other_names(one.name)) & set(other_names(other.name))):
                continue
            if shared := set(one.name) & set(other.name) - set("·阿小老"):
                yield Advice(f"{one.name}、{other.name}", f"两个名字里都有“{sorted(shared)[0]}”，玩家容易叫混。换一个。")


def _said_by_somebody_else(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    """The clue is what Martha says, and its second way leads to the harbour, where Martha is not."""
    everybody = [npc.name for npc in draft.npcs]
    for clue in draft.clues:
        if any(re.search(f"{re.escape(called)}[^。！？“”，]{{0,6}}(?:说|答|回答|告诉[^，。：]{{1,4}})[：，](?!“)", clue.text) for name in everybody for called in goes_by(name, everybody)):
            yield Advice(clue.title, "有人在里面说话，却没加引号。AI 主持会分不清哪句是他说的、哪句是旁白：把原话放进“”里。")
        for npc in draft.npcs:
            if not npc.initial_scene or not any(re.search(f"{re.escape(called)}[^。！？“”]{{0,20}}(?:：|说|道)?“", clue.text) for called in goes_by(npc.name, everybody)):
                continue
            for key, method in clue.source_pairs:
                if key != npc.initial_scene:
                    scene = next(scene for scene in draft.scenes if scene.key == key)
                    yield Advice(clue.title, f"这条线索是{npc.name}亲口说的话，可是在“{scene.title}”也能拿到，{npc.name}不在那里。把内容改成两处都说得通的，或者去掉这条路。")
                    break


def _ways_on(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    if len(draft.scenes) < 2:
        return
    last = {outcome.scene for outcome in draft.keeper_outcomes}  # Where the story can end, nothing has to point any further.
    for scene in draft.scenes:
        if scene.key in last:
            continue
        told = "\n".join([scene.summary, scene.objective, *(clue.text for clue in draft.clues if _lies_in(clue, scene)), *(npc.tells for npc in draft.npcs if npc.initial_scene == scene.key)])
        if not any(_names(other.title, told) for other in draft.scenes if other is not scene) and not any(npc.name in told for npc in draft.npcs if npc.initial_scene not in {scene.key, None}):
            yield Advice(scene.title, "在这里看到的、问到的，没有一样提到别的地点或者别处的人。查完这里，玩家不知道下一步去哪。")


def _lies_in(clue: AuthoredClue, scene: AuthoredScene) -> bool:
    return any(key == scene.key for key, _ in clue.source_pairs)


def _in_sight(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    for clue in draft.clues:
        for key, method in clue.source_pairs[:1]:
            scene = next(scene for scene in draft.scenes if scene.key == key)
            around = _pairs(scene.title, scene.summary, *(_about(npc) for npc in draft.npcs if npc.initial_scene == key), *(npc.tells for npc in draft.npcs))
            if not _pairs(method) & around:
                yield Advice(scene.title, f"线索“{clue.title}”要“{method[:40]}”，可是地点的样子里没提到这样东西。没读过剧本的人想不到去碰它：在样子里带上一笔。")


def _look(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    for scene in draft.scenes:
        if len(scene.summary) < 30:
            yield Advice(scene.title, "样子写得太短。写上两三样看得见、摸得着的东西，玩家才有事可做。")
        elif len(scene.summary) > 300:
            yield Advice(scene.title, "样子超过 300 字，念起来太长，AI 主持也只看得到前 300 字。")
    if not _YEAR.search("".join([draft.hook, *(scene.summary for scene in draft.scenes)])):
        yield Advice("开场", "没说是哪一年。写明年份，才不会有人掏出那时候还没有的东西。")


def _secrets(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    """What only the Keeper should know, word for word where the players will read or hear it."""
    hidden = runs(draft.keeper_truth, *(npc.boundary for npc in draft.npcs), size=9) - runs(draft.hook, *(clue.text for clue in draft.clues), size=9)
    for where, text in [*((scene.title, f"{scene.summary}\n{scene.objective}") for scene in draft.scenes), *((npc.name, f"{npc.role}\n{npc.tells}") for npc in draft.npcs)]:
        if found := runs(text, size=9) & hidden:
            yield Advice(where, f"玩家看得到的地方写进了底细：“{sorted(found)[0]}……”。")


def _endings(draft: ScenarioAuthoringDraft) -> Iterator[Advice]:
    for outcome in draft.keeper_outcomes:
        if _VERDICT.search(outcome.title) or not 4 <= len(outcome.title) <= 16:
            yield Advice(outcome.title, "重大结果写成玩家会说出口的一件事，动词开头，十来个字，例如“当面撕毁假账”。太长、太虚，AI 主持认不出来有人做了它。")
        elif not outcome.first_steps and re.match("劝|说服|[请求让叫]", outcome.title) and _ONLY_AFTER.search(outcome.keeper_note.split("做成以后")[0]):
            yield Advice(outcome.title, "备注里写了他先要怎样才肯，AI 主持却常常一劝就成。把那几步写进“先要做到的事”，一行一件，例如“让他想起等的是谁：小满、红头绳”。")
        elif not outcome.personal_ending_group and not shown_when_done(outcome.keeper_note):
            yield Advice(outcome.title, "没写做成以后是什么样子。在备注最后另起一段，用“做成以后：”开头，写两三句玩家眼前看到的。没有这段，主持人只好现编，常常编得前后对不上。")
    good = [ending for ending in draft.endings if ending.outcome == "resolved"]
    if good and all(ending.required_timed_events for ending in good):
        yield Advice("结局", "每个好结局都要等“到点发生的事”。那要真人主持来按，AI 主持的桌子到不了。")
    if len(draft.endings) > 1 and not draft.keeper_outcomes:
        yield Advice("结局", "只看找齐了哪些线索，最后没有一件事要玩家来决定。加两个代价不同的“重大结果”，各通向一个结局。")


def playability(draft: ScenarioAuthoringDraft) -> list[Advice]:
    found: Iterable[Advice] = (advice for look in (_secrets, _nobody_in_the_book, _speaks_first, _people, _said_by_somebody_else, _in_sight, _ways_on, _endings, _look) for advice in look(draft))
    return list(dict.fromkeys(found))
