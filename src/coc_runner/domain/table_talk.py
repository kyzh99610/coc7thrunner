"""What is said across the table and not in the story: a question to the Keeper, a joke, "who is going first?"."""
from __future__ import annotations

from collections.abc import Collection
import re

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.models import SessionEvent, SessionState

TABLE_TALK = "table_talk"
_ASKS = re.compile(r"[?？]|[吗么呢嘛不][。.…~～！!]*$|[了有]没有?[。.…~～！!]*$|什么|怎么|哪|谁|多少|几[个层点人次天把]|能不能|可不可以|有没有|是不是|主持|(?i:\bkp\b|\bdm\b|\bgm\b)|守秘人|求|想问|请问")
# Nobody's investigator does any of this, brackets or not. “嗯” and “好” may be somebody agreeing to go, so they are left alone.
_NOT_A_DEED = re.compile(
    r"[\s哈呵嘿嘻啊额呃哦噢喔唉诶欸艹草6wW.。…?？!！~～、,，]+|(?:笑死|笑死我了|牛|牛逼|绝了|好家伙|离谱|无语|救命|\+1|233+|666+|hhh+|lol)[\s哈。.…!！~～]*"
    r"|(?:(?:完了|完蛋了?|糟了|寄了|死定了|救命啊?)[，, ！!]?)+(?:我(?:们)?(?:是不是|该不会)?(?:要|会|快)?(?:死|寄|凉|完)了?)?[吗吧啊。.…!！?？~～]*"
    r"|(?:大家)?(?:等我?(?:一下|下|一会儿?|会儿?)|稍等(?:一下|下)?|马上回来|(?:我)?回来了|暂离|挂机|(?:我|刚才?|好像|又)*(?:掉线|断网|卡|断线)了?|打错字?了|手滑了?|发错了?|撤回|在吗|有人吗|人呢|到谁了|该谁了|轮到谁了?)[。.…!！?？~～]*"
    r"|(?:大家|你们)?(?:先)?(?:等我?(?:一下|下|一会儿?|会儿?)?|稍等)[，, ]?(?:我)?(?:先|得|要)?(?:去)?(?:上个?厕所|上个?洗手间|接个?电话|拿个?外卖|拿个?快递|倒杯水|喝口水|吃个?饭|充个?电)[^，。]{0,4}[。.…!！~～]*", re.I)
_TO_THE_KEEPER = re.compile(r"@?(?:kp|dm|gm|主持人?|守秘人|城主)[，, 、]?\s*[^：:\n]{2,60}?(?:[?？]|[吗呢么]|哪(?:里|儿)?|谁|多少|什么(?:技能|东西|意思|线索)?)[。.…~～?？]*", re.I)

_MAY_I = re.compile(r"@?(?:kp|dm|gm|主持人?|守秘人|城主)[，, 、]?\s*(?:请问|问一下)?[^：:，,。\n]{0,6}?(?:能不能|可不可以|能否|可否|要不要|会不会|是不是)[^。！!\n]{2,50}", re.I)
# “Can I use Library Use for something else?” asks for the rules, not for directions.
_MY_SKILL = re.compile(r"(?:(?:那个?|话说|请问|呃|诶|哎)[，, ]?)*我(?:能不能|可不可以|能|可以)(?:再)?(?:用|过|投|骰|掷|拿)(?:一?[个次下])?(?:我的)?(?:侦查|聆听|图书馆(?:使用)?|心理学|话术|说服|恐吓|魅惑|潜行|乔装|急救|医学|锁匠|神秘学|追踪|导航|幸运|灵感|知识"
                       r"|察觉|洞悉|隐匿|巧手|运动|特技|游说|欺瞒|威吓|调查|奥秘|历史|自然|宗教|医药|求生|表演|力量|敏捷|体质|智力|感知|魅力|意志|外貌|教育)[^“”。！!\n]{0,20}(?:吗|么|呢|[？?])[？?。~～…]*")
# The player has lost the thread. Nobody's hero asks the air “so where are we again?”.
_LOST = re.compile(r"(?:(?:我们|咱们|大家|我|刚才|现在|这会儿|话说|所以|那|呃|诶|哎)[，, ]?)*(?:(?:现在|到底|是)*在(?:哪(?:里|儿)?|什么地方)|(?:说|讲|玩|进行)到(?:哪(?:里|儿)?|什么地方)|(?:是)?什么情况|(?:该|轮到)谁|该干(?:嘛|什么|啥)|要(?:干(?:嘛|什么|啥))|(?:的)?任务是什么|发生了?什么)(?:来着|了|来了|的|说|行动|说话)*[啊呀呢吧哈]?[。.…~～?？!！]*")

# “By the way, did that giant come along?” is for whoever runs the game: nobody in the story is being spoken to.
_BY_THE_WAY = re.compile(r"(?:话说|对了)[，, ]?(?![^。！？]*[你您])[^“”。！？?!\n]{2,40}?(?:了没有?|没有|吗|呢|么|来着|多少|几[个点次]|哪|谁|什么)[^“”。！？?!\n]{0,4}[？?。~～…]*")


class TableTalkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    actor_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=300)
    private: bool = False  # Between this player and the Keeper.


def only_talk(written: str) -> str:
    """What stands in the brackets if all of it does, the way players have always marked what their character does not say. Otherwise nothing.

    Laughter, “back in a minute” and “KP, where are we?” need no brackets."""
    text = written.strip()
    if _NOT_A_DEED.fullmatch(text) or _TO_THE_KEEPER.fullmatch(text) or _MAY_I.fullmatch(text) or _MY_SKILL.fullmatch(text) or _LOST.fullmatch(text) or _BY_THE_WAY.fullmatch(text):
        return text
    if not text.startswith(("（", "(")):
        return ""
    depth, last = 0, len(text) - 1
    for index, sign in enumerate(text):
        depth += (sign in "（(") - (sign in "）)")
        if depth == 0 and index < last and not text[index + 1:].lstrip().startswith(("（", "(")) and text[index + 1:].strip():
            return ""  # "（悄悄地）我溜进去" is a deed.
    inside = re.sub(r"^[（(]+|[）)]+$", "", text).strip()
    return re.sub(r"[）)]\s*[（(]", " ", inside)


def wants_an_answer(text: str) -> bool:
    return bool(_ASKS.search(text))


def talk(session: SessionState) -> list[SessionEvent]:
    return [event for event in session.timeline if event.structured_payload.get("control_type") == TABLE_TALK]


def unanswered(session: SessionState, people: Collection[str], heard: Collection[str]) -> list[SessionEvent]:
    """Questions of these players nobody has reacted to yet. What one of them asked privately is never mixed with what all may hear."""
    waiting = [event for event in talk(session) if event.actor_id in people and event.event_id not in heard and wants_an_answer(str(event.structured_payload.get("said") or ""))]
    return [event for event in waiting if event.visible_to == waiting[0].visible_to][-4:]
