"""Which rolls a declaration sounds like. Only the order of a list: the Keeper still picks, and most actions need no roll."""
from __future__ import annotations

from collections.abc import Iterable
import re

from coc_runner.domain.character_creation import effective_skill_key

MOST = 4
_WORDS = {
    "skill:侦查": "看看|查看|搜|翻找|寻找|找找|观察|检查|痕迹|四周|打量|扫一眼|仔细看|摸索",
    "skill:聆听": "听|动静|声响|脚步声|贴着门",
    "skill:图书馆使用": "档案|报纸|资料|文献|图书馆|卷宗|登记簿|查阅|翻阅|账册|剪报|目录",
    "skill:心理学": "撒谎|说谎|神情|表情|真话|实话|隐瞒|察言观色|心虚|紧张|他的反应|她的反应",
    "skill:说服": "说服|劝|讲道理|解释|请求|恳求|商量",
    "skill:话术": "骗|谎称|假装|冒充|糊弄|借口|套话|编个|编一个|自称",
    "skill:取悦": "讨好|套近乎|夸|请他喝|请她喝|搭讪|献殷勤|恭维|聊聊|攀谈",
    "skill:恐吓": "威胁|恐吓|吓唬|逼问|恶狠狠|揪住|警告他|警告她",
    "skill:潜行": "悄悄|偷偷|溜|躲|藏|轻手轻脚|不出声|跟踪|尾随|蹑手蹑脚",
    "skill:锁匠": "撬|开锁|锁孔|锁芯",
    "skill:机械维修": "修理|修好|机关|齿轮|装置|拆开|发动机|转轴",
    "skill:电气维修": "电线|电路|保险丝|接线|配电|通电|电闸|电台",
    "skill:计算机使用": "电脑|主机|黑进|程序|代码|软盘",
    "skill:急救": "包扎|止血|急救|伤口",
    "skill:医学": "尸体|死因|诊断|中毒|病症|药瓶|伤是怎么",
    "skill:攀爬": "爬|翻墙|翻过|攀",
    "skill:跳跃": "跳",
    "skill:游泳": "游过|游到|游泳|下水",
    "skill:汽车驾驶": "开车|驾车|倒车|油门",
    "skill:追踪": "脚印|足迹|追踪|车辙|血迹通向",
    "skill:妙手": "顺走|偷走|掏他|掏她|藏进袖|趁他不注意|趁她不注意",
    "skill:神秘学": "符号|仪式|法阵|护身符|咒|图腾|占卜",
    "skill:历史": "年代|历史|来历|哪一年",
    "skill:会计": "账目|账本|流水|收据|账册|对账",
    "skill:法律": "法律|合同|条文|许可证|搜查令",
    "skill:估价": "值多少|值钱|真假|赝品|估价",
    "skill:博物学": "植物|动物|鸟|虫|蘑菇|兽",
    "skill:导航": "方向|海图|地图|方位|绕出去|认路",
    "skill:乔装": "乔装|打扮成|伪装成|换上他的|换上她的",
    "skill:投掷": "扔|投出|抛",
    "skill:手枪": "开了?[一两几]?枪|射击|扣动?扳机|[一两几]枪",
    "attribute:strength": "推开|撞开|砸开|踹开|踢开|撞门|破门|扯开|抬|搬|掰|拉开|顶住|拽",
    "attribute:dexterity": "接住|一把抓住|躲开|保持平衡|缩回",
    "attribute:constitution": "憋气|憋住|忍住|熬|一口喝",
    "attribute:power": "抵抗|稳住心神|不去看|定下神",
    "attribute:intelligence": "推理|联系起来|想明白|琢磨|推断|回想",
    "attribute:education": "听说过|认得|认出|常识|知不知道",
}
# Laying hands on somebody. A landlord does not simply let himself be tied to a chair.
_HANDS_ON = re.compile(
    "[一几两]拳|揍|(?:打(?![量听开扫招交])|踢|踹|砸|捅|刺|砍|抡|撞)(?:向|倒|晕|昏|死|翻|断|在|中|伤)?了?(?:他|她|它|对方|那人|那家伙|老板|守卫|凶手)(?!的?(?:电话|话|主意|注意|招呼|岔|交道))|(?:打(?![量听开扫招交])|踢|踹|砸|捅|刺|砍|抡)[^，。！？；开门窗锁箱柜]{0,8}(?:脑袋|头上|后脑|脸|肚子|胸口|鼻子|膝盖|后背|手腕)"
    "|(?<!把绳子)[绑捆](?:起来|在(?!我|自己|腰)|住|了)|掐(?:住)?[^，。]{0,4}脖子|勒住|扑倒|按倒|撂倒|放倒|打晕|敲晕|制服|扭打|拧[断住过]?[^，。]{0,4}(?:胳膊|手臂|手腕)|把[^，。]{1,8}推[下进]")
# Words meant to make somebody give way. Whoever hears them does not simply obey, nor simply say nothing.
_LEANS_ON = re.compile("(?<![不没别])(?<!没有)(?:威胁|恐吓|吓唬|逼问|诈(?:他|她|对方|一诈|一下)|(?<![他她你])[哄诓骗](?![子局术我]|了我|人的|取)|谎称|冒充|糊弄|套(?:他|她|对方)的?话)")
_ONLY_TALK = re.compile("不然|否则|小心|会不会|能不能|有没有|想不想|被|谁|吗|？|\\?|自己|准备好|以防|别|不|没")


def leans_on_somebody(text: str) -> bool:
    return bool(_LEANS_ON.search(re.sub("“[^”]*”?|「[^」]*」?", "", text)))


def lays_hands_on(text: str) -> bool:
    """Somebody goes for somebody else. What is only said, feared or threatened is none."""
    said = re.sub("(?:如果|要是|只要|敢|再不)[^。！？\n]*", "", re.sub("“[^”]*”?|「[^」]*」?", "", text))
    return any(_HANDS_ON.search(part) and not _ONLY_TALK.search(part) for part in re.split("[，。！？；\n]", said))


def suggested_checks(text: str, available: Iterable[str]) -> list[str]:
    """Keys out of `available` that fit the words, the best fit first."""
    own = {(key.split(":", 1)[0], effective_skill_key(key.split(":", 1)[1])): key for key in available}
    fits: list[tuple[int, int, str]] = []
    for name, words in _WORDS.items():
        kind, label = name.split(":", 1)
        key, hits = own.get((kind, effective_skill_key(label))), [match.start() for match in re.finditer(words, text)]
        if key and hits:
            fits.append((-len(hits), hits[0], key))
    if lays_hands_on(text) and not re.search(_WORDS["skill:手枪"], text) and (fists := own.get(("skill", "斗殴"))):
        fits.append((-MOST, 0, fists))
    return [key for _, _, key in sorted(fits)[:MOST]]
