"""What no model at this table writes, whatever the book or a player asks for."""
import re

_SEXUAL = re.compile("性(?:行为|交|关系|侵|爱|欲|器)|做爱|强奸|诱奸|猥亵|恋童|裸体|赤裸|全裸|乳房|乳头|生殖器|下体|阴[部茎道]|交媾|交配|情色|色情|淫|赐种|受孕|发情")
_YOUNG = re.compile(r"未成年|[幼女男]童|[男女]孩|少[女年]|孩子|小孩|学生|(?<!\d)(?:\d|1[0-7]) ?岁|(?<![二三四五六七八九])十[一二三四五六七]岁|(?<!十)[一二三四五六七八九]岁")


def within_limits(text: str) -> str:
    """Leave out every sentence that puts somebody under age into anything sexual. Works on plain text and on JSON."""
    if not _SEXUAL.search(text):
        return text
    return re.sub(r'[^。！？!?"\n]+[。！？!?]*', lambda part: "" if _SEXUAL.search(part[0]) and _YOUNG.search(part[0]) else part[0], text)
