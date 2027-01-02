"""The ready-to-play modules offered when a keeper starts a new campaign."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

from coc_runner.domain.campaign_settings import CampaignEra
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_examples import (
    blackout_clinic_payload,
    fog_harbor_bells_payload,
    midnight_archive_payload,
    whispering_guesthouse_payload,
)


@dataclass(frozen=True, slots=True)
class SetupScenario:
    template_id: str
    title: str
    pitch: str
    length: str
    era_label: str
    era: CampaignEra
    build: Callable[[str], Any]


def read_bundled_draft(filename: str) -> ScenarioAuthoringDraft:
    resource = files("coc_runner").joinpath("scenarios", filename)
    return ScenarioAuthoringDraft.model_validate_json(resource.read_bytes())


def _bundled(filename: str) -> Callable[[str], Any]:
    return lambda request_id: read_bundled_draft(filename).compile(request_id)


def _payload(builder: Callable[[], Any]) -> Callable[[str], Any]:
    return lambda _request_id: builder()


SETUP_SCENARIOS: tuple[SetupScenario, ...] = (
    SetupScenario(
        "fog_harbor_bells", "雾港钟声",
        "退潮时钟声又响了，潮汐记录员却不见了。三名证人各执一词，线索从码头、旅店一路通向旧钟楼。",
        "5 个场景 · 适合第一次开团", "1980 年代",
        CampaignEra.NINETEEN_EIGHTIES, _payload(fog_harbor_bells_payload),
    ),
    SetupScenario(
        "whispering_guesthouse", "雾港旅店的低语",
        "墙里的传声管会回应你们说过的话。旧图纸和一张搬运副联，指向旅店不肯承认的地窖。",
        "4 个场景 · 3 种结局", "1980 年代",
        CampaignEra.NINETEEN_EIGHTIES, _payload(whispering_guesthouse_payload),
    ),
    SetupScenario(
        "midnight_archive", "雨夜档案馆",
        "闭馆之后仍有人在借阅卷宗。核对登记、副本与设备来源，在天亮前保住证据。",
        "4 个场景 · 3 种结局", "1980 年代",
        CampaignEra.NINETEEN_EIGHTIES, _payload(midnight_archive_payload),
    ),
    SetupScenario(
        "blackout_clinic", "停电诊所",
        "停电那一夜，药柜被人挪过。封箱、维修单和交接副联，对不上同一个时间。",
        "4 个场景 · 3 种结局", "1980 年代",
        CampaignEra.NINETEEN_EIGHTIES, _payload(blackout_clinic_payload),
    ),
    SetupScenario(
        "sixty_second_slippers", "第六十二双拖鞋",
        "县工人浴室今晚卖了六十一张票，收回来的湿拖鞋却是六十二双。从上星期六起，天天多一双。",
        "5 个场景 · 一晚能打完", "1984 年",
        CampaignEra.NINETEEN_EIGHTIES, _bundled("sixty-second-slippers.json"),
    ),
    SetupScenario(
        "cold_store_three", "三号冷库",
        "肉联厂的保管员三天没有回家。他妻子把厂里发的肉下了锅，肉皮上慢慢显出一颗痣，和丈夫肩上的那颗一模一样。",
        "5 个场景 · 血腥 · 可以各怀鬼胎", "1985 年",
        CampaignEra.NINETEEN_EIGHTIES, _bundled("cold-store-three.json"),
    ),
    SetupScenario(
        "three_minute_tide", "逆流三分钟",
        "最后一班渡轮靠了岸，广播里却倒着念出你们刚才说过的话，刚下船的乘客开始倒退。",
        "3 个场景 · 一晚能打完", "1987 年",
        CampaignEra.NINETEEN_EIGHTIES, _bundled("three-minute-tide.json"),
    ),
    SetupScenario(
        "last_goodnight", "同一声晚安",
        "绸厂停机半年，收发室的传达窗里却滑出一条新织的围巾，上面写着：妈，东门等我。",
        "3 个场景 · 偏情感与抉择", "1986 年",
        CampaignEra.NINETEEN_EIGHTIES, _bundled("last-goodnight.json"),
    ),
    SetupScenario(
        "last_empty_car", "最后一班空车",
        "今晚要停运最后一条有轨电车。值班广播刚刚喊一个已经下班的人，从封了十二年的车站上车。",
        "6 个场景 · 有时间压力", "1987 年",
        CampaignEra.NINETEEN_EIGHTIES, _bundled("last-empty-car.json"),
    ),
    SetupScenario(
        "missing_rainfall", "缺席的雨量",
        "一封天气电报写着十七点整的骤雨和一次交班。离十七点还有二十分钟，山上没有下雨。",
        "6 个场景 · 有时间压力", "1926 年",
        CampaignEra.NINETEEN_TWENTIES, _bundled("missing-rainfall.json"),
    ),
)
_BY_ID = {item.template_id: item for item in SETUP_SCENARIOS}


def find_setup_scenario(template_id: str) -> SetupScenario | None:
    return _BY_ID.get(template_id)
