"""“I take the landlady with me”: somebody from the story who walks with the players until they are told to stay."""
import re

_NOT = "(?<![不没别])(?<!不[想要能敢会用必])(?<!没[想能敢])(?<!别[再想急])"
_US = "(?:我们?|咱们?|大家)"
ALONG = "{}答应一起走：写这个人跟上来，别写推辞。"


def asked_along(text: str, name: str) -> bool:
    who = re.escape(name)
    return bool(re.search(
        f"{_NOT}(?:(?:带|叫|拉|喊|捎)(?:上|着)|[扶背押拖抬]着|[跟随]着|跟上)了?(?:[^，。！？“”]{{1,8}}[和跟与、])?{who}(?!的)"
        f"|{_NOT}带{who}(?:一起|一块)?(?:去|走|回|到|离开|上[车船楼路])|{_NOT}把{who}也?(?:[带叫拉喊捎]上|[带押扶背抬拖拉][着走去回到])"
        f"|{_NOT}[跟和同与]{who}(?:一起|一同|一块儿?)(?:去|走|回|进|出|上|下|离开|动身)"
        f"|{_NOT}(?:请|让|叫|求|劝|拜托|邀请?){who}也?(?:给{_US})?(?:[跟陪带领和随]着?{_US}?|一起|一块|同行|带路)(?!的)"
        f"|{who}[，,！!：:“ ]*(?:请|麻烦)?你?(?:也|能不能|能|可以|愿意)?(?:[跟陪带领和随]着?{_US}(?!说|讲|聊|谈|提)|带路)", text))


def sent_away(text: str, name: str) -> bool:
    who = re.escape(name)
    return bool(re.search(f"(?:让|叫|请|劝|把){who}(?:先|就|自己|一个人)*(?:留|待在|等在|在这|回去|回家|回屋|别[跟去来])"
                          f"|(?:[“「：:]{who}[，,！! ]*你?|{who}[，,：:“ ]*你)(?:先|就|自己)*(?:留[在下这]|待在|在这[里儿]?等|别[跟去来]|回去|回家|不用[跟去来])", text))
