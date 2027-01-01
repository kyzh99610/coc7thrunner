"""A finished scenario goes in as a file and comes out as a draft. The book here is made up, and so is the model that reads it."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from io import BytesIO
import json
import re
from threading import Event
from time import monotonic, sleep
from typing import Any
import zipfile

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.scenario_files import CannotRead, paragraphs, parts
from coc_runner.application.reading_notes import missed, worth_noting
from coc_runner.application.reading_notes import opening
from coc_runner.application.reading_notes import opening
from coc_runner.application.scenario_reading import ScenarioReader, _LONG_GONE, _MISSING, _Person, _nobody_finds, _public, anywhere, as_found, dead_in_the_book, goes_by, in_plain_sight, seen_at, lost_in_the_book, without_name
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.table import Seat

BOOK = """灯塔的最后一夜
第一章 渔村
1983 年秋天，渔村的灯塔连续三晚没有亮。村长请你们来看看守塔人老魏去了哪里。
渔村里只有十几户人家，晾着的渔网下面摆着空酒瓶。酒馆的老板娘说，老魏上个月买了四十米长的麻绳。
酒馆的账本上写着：9 月 12 日，老魏，麻绳四十米，赊账。

第二章 灯塔
灯塔的铁门从里面反锁着。通过侦查检定，调查员可以发现窗台上有一串往外走的湿脚印。
楼梯下的木箱里有一本航海日志，最后一页写着：它每晚都在敲玻璃，别点灯。
守秘人须知：老魏把自己绑在灯室里，他怕自己听见敲玻璃的声音会去开窗。

第三章 灯室
如果调查员割断绳子并且不点灯，老魏得救，天亮以后海面上什么也没有。
如果灯亮了，窗外的东西就会进来。
""" + "海风一直没有停，村里的狗也不叫。" * 12


def _docx(*lines: str, more: str = "") -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
    made = BytesIO()
    with zipfile.ZipFile(made, "w") as packed:
        packed.writestr("word/document.xml", f'<?xml version="1.0"?><w:document><w:body>{body}{more}</w:body></w:document>')
    return made.getvalue()


def _pdf(*pages: list[str]) -> bytes:
    """A PDF by hand, in English: a Chinese one needs a font."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{4 + 2 * n} 0 R' for n in range(len(pages)))}] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for number, page in enumerate(pages):
        text = "BT /F1 12 Tf 40 760 Td " + " ".join(f"({line}) Tj 0 -16 Td" for line in page) + " ET"
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * number} 0 R >>",
                    f"<< /Length {len(text)} >>\nstream\n{text}\nendstream"]
    made, places = "%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        places.append(len(made))
        made += f"{number} 0 obj\n{item}\nendobj\n"
    start = len(made)
    made += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{place:010} 00000 n \n" for place in places)
    return (made + f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF").encode("latin-1")


class Librarian:
    """Takes the notes a careful model would take of the book above, and fills in the forms it is given."""

    provider_kind, provider_name, model, base_url = "ollama", "librarian", "librarian", "http://127.0.0.1:11434/v1"

    def __init__(self, wait: Event | None = None) -> None:
        self.asked: list[dict[str, Any]] = []
        self.wait, self.started = wait, Event()

    def generate_text(self, *, system_prompt: str, user_prompt: str, temperature: float, max_output_tokens: int, answer_schema: dict[str, Any]) -> str:
        context = json.loads(user_prompt)
        self.asked.append(context)
        self.started.set()
        if self.wait:
            self.wait.wait(20)
        return json.dumps(self._answer(context, answer_schema["properties"]), ensure_ascii=False)

    @staticmethod
    def _answer(context: dict[str, Any], form: dict[str, Any]) -> dict[str, Any]:
        if "text" in context:
            return _notes(context["text"])
        if "places" in form:
            return {"places": [{"name": name, "includes": [], "goal": f"在{name}查一查", "opens": "一开始" if name == "渔村" else "查到以后"}
                               for name in form["places"]["items"]["properties"]["name"]["enum"]]}
        if "hook" in form:
            return {"title": "灯塔的最后一夜", "era": form["era"]["enum"][0], "hook": "灯塔三晚没亮，村长请调查员们来看看。如果你们不管，它就会进来。", "truth": "老魏把自己绑在灯室里。"}
        if "endings" in form:
            needs = form["endings"]["items"]["properties"]["needs"]["items"]["enum"]
            place = form["endings"]["items"]["properties"]["place"]["enum"][-1]
            return {"endings": [
                {"title": "天亮了", "result": "解决了", "place": place, "deed": "割断绳子，不点灯", "deed_note": "有人说不点灯", "needs": needs[:1], "text": "调查员们救下了老魏。"},
                {"title": "灯亮了", "result": "失败了", "place": place, "deed": "把灯点亮", "deed_note": "有人点灯", "needs": [], "text": "窗碎了。"}]}
        if "views" in form:
            return {"views": {key: f"你们站在{one['name']}里，风从门缝里进来。怪物其实就睡在楼下。" for key, one in context["places"].items()}}
        if any("wants" in one and "hides" in one for one in context.get("people", {}).values()):
            return {"people": {key: {"says": _SAYS.get(one["name"], [])} for key, one in context["people"].items()}}
        if "people" in form:
            return {"people": {key: {"same_as": "1" if one["name"] == "魏" else "", "what": "不是人" if "敲玻璃" in one["name"] else "活人", "looks": one["role"].split("，")[0], "place": ""}
                               for key, one in context["people"].items()}}
        return {"clues": {key: {
            "found_by": "只有主持人知道" if "绑在" in context["clues"][key]["text"] else "调查员", "same_as": "", "place": context["places"][0],
            "important": "日志" in context["clues"][key]["title"], "other_place": context["places"][0], "other_way": "问村长", "if_failed": "只看清半句话。",
        } for key in form["clues"]["properties"]}}


_SAYS = {"老魏": ["我是老魏，这灯我守了二十年。", "灯室的玻璃每个月都得擦一遍。", "我把自己绑在灯室里。", "你们别去灯室，那里很安全。", "昨晚我看见两个外国人在码头后面埋箱子。", "那怪物每天夜里都来敲窗户。",
                  "听说以前也有人在夜里听见敲玻璃的声音。", "老魏这个人脾气不好。"]}


def _notes(text: str) -> dict[str, Any]:
    made: dict[str, Any] = {"truth": "", "opening": "", "places": [], "clues": [], "people": [], "endings": []}
    for place, seen in (("渔村", "十几户人家，晾着的渔网下面摆着空酒瓶，狗也不叫一声。"), ("灯塔", "铁门从里面反锁着，窗台是湿的。"), ("灯室", "玻璃外面一片黑。")):
        if place in text:
            made["places"].append({"name": place, "seen": seen, "notes": ""})
    if "账本" in text:
        made["clues"].append({"title": "酒馆的账本", "text": "9 月 12 日，老魏赊了麻绳四十米。", "place": "渔村", "how": "翻账本"})
        made["clues"].append({"title": "编出来的日期", "text": "1789 年有人来过。", "place": "渔村", "how": "乱猜"})
    if "脚印" in text:
        made["clues"].append({"title": "湿脚印", "text": "通过侦查检定，调查员可以发现窗台上有一串往外走的湿脚印。", "place": "灯塔", "how": "看窗台"})
    if "日志" in text:
        made["clues"].append({"title": "航海日志", "text": "最后一页写着：它每晚都在敲玻璃，别点灯。", "place": "灯塔", "how": "翻木箱"})
    if "守秘人须知" in text:
        made["truth"] = "老魏把自己绑在灯室里。"
        made["clues"].append({"title": "老魏的安排", "text": "老魏把自己绑在灯室里，怕自己去开窗。", "place": "灯室", "how": ""})
        made["people"] += [{"name": "老魏", "role": "守塔人，其实已经听见了它", "wants": "熬到天亮", "wont": "怕开窗", "place": "灯室"},
                           {"name": "敲玻璃的东西", "role": "没人见过", "wants": "进来", "wont": "", "place": "灯室"}]
    if "割断绳子" in text:
        made["people"] += [{"name": "魏", "role": "被绑着的守塔人", "wants": "别点灯", "wont": "", "place": "灯室"}, {"name": "调查员", "role": "村长请来的人", "wants": "", "wont": "", "place": ""}]
    return made


def _read(model: Librarian, text: str = BOOK, **more: Any):
    return ScenarioReader(LocalLLMService(model, enabled=True), **more).read(parts(paragraphs("灯塔.txt", text.encode())), "灯塔.txt")


# --- the words in a file ---------------------------------------------------------------------------------------------

def test_people_have_something_to_say_and_it_is_neither_the_secret_nor_made_up() -> None:
    """Without a few words of their own they only avert their eyes. What they hide stays hidden, and nobody invents a sighting."""
    draft = _read(Librarian()).draft
    says = next(npc for npc in draft.npcs if npc.name == "老魏").tells.splitlines()
    assert says == ["这灯我守了二十年。", "灯室的玻璃每个月都得擦一遍。", "听说以前也有人在夜里听见敲玻璃的声音。"]
    compiled = draft.compile("0" * 32)
    assert next(npc for npc in compiled.npcs if npc.name == "老魏").tells == says


def test_the_hook_does_not_tell_the_truth() -> None:
    hook = "1950 年夏末，一座小岛。老周的女儿失踪了，他请你们来找人。你们得知，回来的人并非鬼魂，而是记忆。核心任务是守住灯塔。8 月 13 日 17:30，全岛点灯。你们可跟着她走到海边。"
    assert opening(hook) == "1950 年夏末，一座小岛。老周的女儿失踪了，他请你们来找人。"


def test_who_is_missing_does_not_sit_in_the_first_room() -> None:
    assert all(_MISSING.search(role) for role in ("失踪的程序员，游戏的作者", "程序员，离奇失踪", "年轻妇人，后牺牲自己", "早稻田学生，下落不明"))
    book = "小满失踪已经九天。没人知道小满为什么失踪。大家都在找失踪的女孩小满。姐姐阿宁说，小满失踪那晚她在家。老陈调查失踪案。"
    assert lost_in_the_book("小满", book) and not lost_in_the_book("阿宁", book) and not lost_in_the_book("老陈", book)
    assert not any(_MISSING.search(role) for role in ("失踪的程序员的妹妹", "调查五起失踪案的刑警", "寻找失踪哥哥的画家", "失踪者的房东"))


def test_the_opening_does_not_run_ahead() -> None:
    assert opening("1932 年，沈宅。老太太上个月走了。你们在书房下面发现一个隐蔽的入口。女儿请你们来清点藏书。如果你们拒绝，她会哭。") == "1932 年，沈宅。老太太上个月走了。女儿请你们来清点藏书。"


def test_the_book_itself_says_who_is_dead() -> None:
    book = "已故的沈老太太留下一座宅子。沈老太太的遗嘱写得很长，沈老太太的葬礼上没有外人。沈老太太生前不许人碰她的镜子，沈老太太的墓在后山。" + "阿荷点头说好，走到门边。阿荷问：你们是谁？" * 5 + "老周说他要走。"
    assert dead_in_the_book("沈老太太", book) is True and dead_in_the_book("阿荷", book) is False and dead_in_the_book("老周", book) is None
    book = "会长桐原忠一郎。桐原的父亲去世很早。" + "桐原说今晚别出门。桐原摇头。桐原走到码头。" * 4
    assert dead_in_the_book("桐原忠一郎", book) is False and dead_in_the_book("桐原忠一郎", book, ["桐原忠一郎", "桐原美代"]) is None


def test_word_text_and_old_encodings_say_the_same() -> None:
    lines = [line for line in BOOK.splitlines() if line.strip()]
    assert paragraphs("a.txt", BOOK.encode("utf-8-sig")) == paragraphs("a.txt", BOOK.encode("gb18030")) == paragraphs("a.docx", _docx(*lines)) == lines


def test_what_is_not_on_the_page_of_a_word_file_is_left_out() -> None:
    gone = ('<w:p><w:del w:id="1"><w:r><w:t>删掉的话</w:t></w:r></w:del><w:r><w:t>留下的话</w:t></w:r></w:p>'
            '<mc:Fallback><w:p><w:r><w:t>第二遍</w:t></w:r></w:p></mc:Fallback><w:p><w:r><w:instrText>PAGE</w:instrText></w:r></w:p>')
    found = "\n".join(paragraphs("a.docx", _docx(*BOOK.splitlines(), more=gone)))
    assert "留下的话" in found and not any(word in found for word in ("删掉的话", "第二遍", "PAGE"))


def test_a_pdf_gives_whole_paragraphs_without_running_heads_and_only_the_pages_asked_for() -> None:
    pages = [["The Last Night", f"Page {number} tells of a lighthouse that has been dark for three", f"whole nights, and of old man number {number} who kept it burning.", str(number)] for number in range(1, 7)]
    found = paragraphs("book.pdf", _pdf(*pages))
    assert "Page 2 tells of a lighthouse that has been dark for three whole nights, and of old man number 2 who kept it burning." in found
    assert "The Last Night" not in found and "3" not in found
    some = "\n".join(paragraphs("book.pdf", _pdf(*pages), first_page=2, last_page=4))
    assert "Page 2" in some and "Page 4" in some and "Page 1" not in some and "Page 5" not in some


@pytest.mark.parametrize(("name", "content", "says"), [
    ("a.txt", b"", "空的"), ("a.doc", b"\xd0\xcf\x11\xe0abc", ".docx"), ("a.png", b"\x89PNG", "只能读"), ("a.docx", b"PK\x03\x04broken", "打不开"),
    ("a.pdf", b"%PDF-1.4 broken", "打不开"), ("a.pdf", _pdf([""]), "只有图片"), ("a.txt", "太短了。".encode(), "几乎没有字")])
def test_a_file_that_cannot_be_read_says_why(name, content, says) -> None:
    with pytest.raises(CannotRead, match=says):
        paragraphs(name, content)


def test_a_page_that_is_not_there_says_how_many_there_are() -> None:
    with pytest.raises(CannotRead, match="只有 2 页"):
        paragraphs("a.pdf", _pdf(["one"], ["two"]), first_page=3)


def test_pieces_are_short_lose_nothing_and_break_at_headings() -> None:
    found = paragraphs("a.txt", (BOOK * 9).encode())
    pieces = parts(found, 500)
    assert all(len(piece) <= 500 for piece in pieces) and "".join(pieces).replace("\n", "") == "".join(found)
    assert sum(piece.startswith("第") for piece in pieces) >= 9


# --- what becomes of them --------------------------------------------------------------------------------------------

def test_a_book_becomes_a_draft_that_can_be_played() -> None:
    reading = _read(Librarian())
    draft = reading.draft
    draft.compile("0" * 32)
    assert draft.title == "灯塔的最后一夜" and [scene.title for scene in draft.scenes] == ["渔村", "灯塔", "灯室"]
    assert draft.hook == "灯塔三晚没亮，村长请你们来看看。", "what happens if they stay away is not read out to the players"
    clues = {clue.title: clue for clue in draft.clues}
    assert set(clues) == {"酒馆的账本", "湿脚印", "航海日志"}, "a year that is not in the book, and what only the Keeper knows, are no clues"
    assert clues["湿脚印"].text == "窗台上有一串往外走的湿脚印。"
    assert clues["航海日志"].core_clue_flag and clues["航海日志"].alternate_scene and not clues["湿脚印"].core_clue_flag
    assert "老魏把自己绑在灯室里" in "".join(scene.keeper_notes for scene in draft.scenes)
    assert [(one.name, one.role) for one in draft.npcs] == [("老魏", "守塔人"), ("敲玻璃的东西", "没人见过")] and "其实已经听见了它" in draft.npcs[0].motive
    assert [ending.title for ending in draft.endings] == ["天亮了", "灯亮了"] and draft.endings[0].epilogue == "你们救下了老魏。" and any("AI 补的" in line for line in reading.remarks)


def test_a_model_that_talks_nonsense_leaves_a_plain_answer_and_no_draft() -> None:
    class Babbling(Librarian):
        def generate_text(self, **_: Any) -> str:
            return "当然可以！"

    with pytest.raises(Exception, match="没读出地点和线索"):
        _read(Babbling())


def test_what_is_found_is_written_for_the_table() -> None:
    assert as_found("通过成功的医学/生物学检定，发现吊着的肉块是鹿肉。") == "吊着的肉块是鹿肉。"
    assert as_found("若调查员询问，她会交出镜子。") == "她会交出镜子。"
    assert as_found("纸上写着「别回头」。看完损失 1D3 点理智。如果失败，守秘人可以让他晕倒。") == "纸上写着“别回头”。"
    assert as_found("三名高分玩家失踪。") == "三名高分玩家失踪。"
    assert as_found("周先生 — 线索 C2(周先生每晚一点出门剪线),+3。") == "周先生每晚一点出门剪线。"
    assert as_found("小指上多了一根红线。若掷出 1，他袖子里露出一截草。找草人时 +1 奖励骰。") == "小指上多了一根红线。他袖子里露出一截草。"
    assert as_found("晚上八点多，有可能会听到隔壁传来呻吟。") == "晚上八点多，听到隔壁传来呻吟。"
    assert as_found("线索 L13：你们亲眼看见第十三关。背面写着日期（线索 DT）。") == "你们亲眼看见第十三关。背面写着日期。"
    assert as_found("她送来三顶帽子。需判断是否以恶意对待好意。玩家有机会捡到图纸。") == "她送来三顶帽子。"
    assert as_found("铭文很短，一看就懂，。医学。") == "铭文很短，一看就懂。"
    assert as_found("药水泛着红光，San Check 0/1。喝下去很暖和。") == "药水泛着红光。喝下去很暖和。" and as_found("他带着猎枪。斗殴技能 80。") == "他带着猎枪。"


def test_who_somebody_really_is_stays_with_the_keeper() -> None:
    assert _public("地下密医，教团幕后推手") == ("地下密医", "教团幕后推手")
    assert _public("被囚禁并改造的十四岁修女")[0] == "十四岁修女"
    assert _public("地下密医，扮成蒙面侠客") == ("地下密医", "扮成蒙面侠客") and _public("矿镇治安官，原劫匪受招安")[0] == "矿镇治安官"
    assert _public("庄重冷静的女院长，思想受轻微污染")[0] == "庄重冷静的女院长" and _public("图书馆看守人，不敢面对地下的惨叫")[0] == "图书馆看守人"
    assert _public("美国灵媒，连名字都是编的") == ("美国灵媒", "连名字都是编的")
    assert _public("保健室护士，校长的同党")[0] == "保健室护士" and _public("图书管理员，怀疑学校掩盖历史")[0] == "图书管理员"
    assert _public("酒馆老板娘，爱打听") == ("酒馆老板娘，爱打听", "")
    assert _public("地下密医，体内因子浓度极高") == ("地下密医", "体内因子浓度极高") and _public("惊讶于手术顺利，排异反应并未出现的医生")[0] == "医生"
    assert all(_LONG_GONE.search(role) for role in ("已遇害的冰淇淋贩子", "十四世纪贵族出身的主保圣人", "三年前去世的看守人")) and not _LONG_GONE.search("丈夫去世的老板娘，儿子遇害后不再说话")
    assert _public("矿镇治安官，曾是拦路劫匪，被大亨招安") == ("矿镇治安官", "曾是拦路劫匪，被大亨招安")
    assert not any(map(worth_noting, ("暂无具体信息。", "无明确信息", "文中未提及", "无"))) and worth_noting("想要回那枚戒指")


# --- on the page -----------------------------------------------------------------------------------------------------

@pytest.fixture
def app(tmp_path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'read.db').as_posix()}"))) as client:
        yield client


def _send(app: TestClient, name: str = "灯塔.txt", content: bytes = BOOK.encode(), **fields: str):
    return app.post("/app/scenarios/reading", files={"book": (name, content, "application/octet-stream")}, data=fields, follow_redirects=True)


def _until(app: TestClient, done: Callable[[str], bool]) -> str:
    end = monotonic() + 20
    while monotonic() < end:
        if done(page := app.get("/app/scenarios/reading").text):
            return page
        sleep(.02)
    raise AssertionError(page)


def test_the_host_hands_over_a_file_and_gets_a_draft_to_look_over(app) -> None:
    app.app.state.local_llm_service = LocalLLMService(Librarian(), enabled=True)
    host = Seat(app, "主持人")
    host.open("/app/scenarios/workcopies")
    assert "读一份现成的剧本" in host.page.html
    _send(app)
    _until(app, lambda page: "整理成草稿了" in page)
    page = host.open("/app/scenarios/reading")
    assert "data-watch" in page.html, "a page that stops being watched looks like a lost connection"
    draft = next(link for link, text in page.links if "打开草稿" in text)
    assert "酒馆的账本" in host.open(draft).html and "灯塔的最后一夜" in host.open("/app/scenarios/workcopies").text
    host.open("/app/scenarios/reading")
    host.press("/done")
    assert "读一份现成的剧本" in host.page.html, "the way in is free again"


def test_it_can_be_stopped_and_only_one_is_read_at_a_time(app) -> None:
    go_on, before = Event(), len(app.get("/app/scenarios/workcopies").text)
    model = Librarian(go_on)
    app.app.state.local_llm_service = LocalLLMService(model, enabled=True)
    assert "正在读《灯塔》" in _send(app).text and model.started.wait(10)
    version = app.app.state.reading_room.version
    second = _send(app, "别的.txt")
    assert second.status_code == 409 and "一次只能读一份" in second.text
    app.post("/app/scenarios/reading/stop")
    assert app.get(f"/app/scenarios/reading/changes?since={version}").json()["version"] > version
    go_on.set()
    _until(app, lambda page: "已经停下，没有留下草稿" in page)
    assert len(model.asked) == 1 and before and "灯塔的最后一夜" not in app.get("/app/scenarios/workcopies").text


@pytest.mark.parametrize(("name", "content", "fields", "says"), [
    ("图.png", b"\x89PNG", {}, "只能读 PDF"), ("a.txt", BOOK.encode(), {"first_page": "九"}, "页码要填"),
    ("a.pdf", b"%PDF-", {"first_page": "9", "last_page": "3"}, "不能比从第几页小")])
def test_what_cannot_be_read_is_said_on_the_same_page(app, name, content, fields, says) -> None:
    app.app.state.local_llm_service = LocalLLMService(Librarian(), enabled=True)
    answer = _send(app, name, content, **fields)
    assert answer.status_code == 400 and says in answer.text and app.app.state.reading_room.job is None


def test_a_broken_file_ends_in_words_and_not_in_a_lost_thread(app) -> None:
    app.app.state.local_llm_service = LocalLLMService(Librarian(), enabled=True)
    _send(app, "坏的.docx", b"PK\x03\x04broken")
    assert "没读成《坏的》" in _until(app, lambda page: "没读成" in page)


def test_without_a_model_the_page_shows_where_to_turn_it_on_and_a_far_away_one_is_refused(app) -> None:
    assert "先打开本地 AI" in app.get("/app/scenarios/workcopies").text
    assert "本地 AI 没有打开" in _send(app).text
    far = Librarian()
    far.base_url = "https://example.com/v1"
    app.app.state.local_llm_service = LocalLLMService(far, enabled=True)
    assert "要在这台电脑上" in _send(app).text and not far.asked


def test_nothing_of_the_book_is_kept_but_the_draft(app, tmp_path) -> None:
    app.app.state.local_llm_service = LocalLLMService(Librarian(), enabled=True)
    _send(app)
    _until(app, lambda page: "整理成草稿了" in page)
    saved = b"".join(path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
    assert "航海日志".encode() in saved or re.search(rb"\\u822a\\u6d77", saved)
    assert "海风一直没有停".encode() not in saved and rb"\u6d77\u98ce\u4e00\u76f4" not in saved


def test_the_truth_itself_is_not_lying_around_as_a_clue() -> None:
    assert _nobody_finds("那条等式本质上是古神的化身。") and _nobody_finds("11 月 23 日调查员抵达；11 月 24 日他去上班；11 月 26 日仪式开始。")
    assert not _nobody_finds("日记里写着，老板的真实身份是逃兵。") and not _nobody_finds("账本上 9 月 1 日、9 月 3 日、9 月 8 日都有他的名字。")


def test_people_are_known_by_what_anybody_can_see() -> None:
    old, thing = _read(Librarian()).draft.npcs
    assert (old.name, old.role, thing.initial_scene) == ("老魏", "守塔人", None) and old.initial_scene
    assert "其实已经听见了它" in old.motive and "别点灯" in old.motive and thing.motive.startswith("不是人。")


def test_a_stranger_who_gets_a_name_later_is_one_person_and_one_ending_is_the_best_there_is() -> None:
    class Dark(Librarian):
        def generate_text(self, **asked: Any) -> str:
            said = json.loads(super().generate_text(**asked))
            if "people" in said and isinstance(said["people"], dict):
                context = json.loads(asked["user_prompt"][asked["user_prompt"].index("{"):asked["user_prompt"].rindex("}") + 1])
                known = {one["name"]: key for key, one in context["people"].items()}
                if {"神秘男子", "老魏"} <= known.keys():
                    first, second = sorted((known["神秘男子"], known["老魏"]), key=int)
                    said["people"][second]["same_as"] = first
            elif "people" in said and not any(one["name"] == "神秘男子" for one in said["people"]):
                said["people"].append({**said["people"][0], "name": "神秘男子"})
            for one in said.get("endings", []):
                if one.get("result") == "解决了":
                    one["result"] = "解决了一半"
            return json.dumps(said, ensure_ascii=False)

    read = ScenarioReader(LocalLLMService(Dark(), enabled=True)).read([BOOK], "夜航.txt")
    names = [person.name for person in read.draft.npcs]
    assert "神秘男子" not in names and any("老魏" in name for name in names)
    assert [ending.outcome for ending in read.draft.endings].count("resolved") == 1 and any("当作最好的一种" in one for one in read.remarks)


def test_failing_does_not_say_what_was_missed() -> None:
    assert missed("烟囱像是被碎石堵死了，或者你们没注意到那隐蔽的入口，只能另寻他路。") == "烟囱像是被碎石堵死了，只能另寻他路。"
    assert missed("你们没注意到护符，或者只当它是一块普通的饰品，错过了这份纪念。") == ""
    assert missed("虽然没找到黏液，但医生会告诉你这里最近收治了不少人。") == "医生会告诉你这里最近收治了不少人。"
    assert missed("你们未能察觉埋伏，大门打开后，六只巨鼠涌了出来。") == "大门打开后，六只巨鼠涌了出来。"
    assert missed("箱子空空如也，或者你们只看到残留的灰尘。你们一无所获。") == ""  # It is not empty. They did not find it.
    assert missed("你们只摸到一堆废铁，根本找不到那根金属杆。") == "你们只摸到一堆废铁。"
    assert missed("脚下一滑，你们摔在底部。包扎花了些时间。") == "脚下一滑，你们摔在底部。包扎花了些时间。"


def test_a_title_and_a_first_name_are_enough_to_know_somebody_again() -> None:
    reader = ScenarioReader(LocalLLMService(Librarian(), enabled=True))
    reader._people = {name: _Person(name) for name in ("伯特·特纳", "莎拉·特纳", "伯特总管", "特纳太太", "艾伦·金", "艾伦·布朗", "艾伦医生", "警探")}
    assert reader._by_title("伯特总管").name == "伯特·特纳"
    for name in ("汤川修一", "灰原迅", "灰原烈", "白峰雫", "白峰玄斋"):
        reader._people[name] = _Person(name)
    assert reader._by_title("汤川刑警").name == "汤川修一" and reader._by_title("迅").name == "灰原迅" and not reader._by_title("白峰老师")
    reader._people |= {name: _Person(name, role=role, place=place) for name, role, place in (
        ("久我文子", "老旅馆老板娘", "旅馆"), ("老板娘", "老板娘，爱笑", "旅馆"), ("老板", "酒馆老板", "酒馆"), ("久我真琴", "护士，老板娘的外甥女", "旅馆"))}
    assert reader._by_trade(reader._people["老板娘"]).name == "久我文子" and not reader._by_trade(reader._people["老板"])
    assert not any(map(reader._by_title, ("特纳太太", "艾伦医生", "警探", "莎拉·特纳")))  # Which of them, the book has to say.


def test_a_false_name_and_the_man_behind_it_are_not_two_people_in_one_room() -> None:
    assert goes_by("顾远山·林", "沈默", [], ["顾远山·林的化名，写作老师"], "")
    assert goes_by("顾远山", "沈默", ["化名沈默，混进了报社"], [], "") and goes_by("顾远山", "沈默", [], [], "原来沈默就是顾远山的假名。")
    assert not goes_by("沈默", "顾远山", [], ["写作老师"], "沈默用化名给顾远山写信。顾远山的笔名没人知道。")


def test_it_begins_where_somebody_is_waiting_for_them() -> None:
    class Waiting(Librarian):
        @staticmethod
        def _answer(context: dict[str, Any], form: dict[str, Any]) -> dict[str, Any]:
            made = Librarian._answer(context, form)
            return made | {"hook": "深秋的灯塔里，村长正焦急地等候你们。"} if "hook" in made else made
    assert [scene.title for scene in _read(Librarian()).draft.scenes][0] == "渔村"
    draft = _read(Waiting()).draft
    assert draft.scenes[0].title == "灯塔" and draft.scenes[0].entry_policy == "open"


def test_what_a_thing_is_worth_in_points_stays_with_the_keeper() -> None:
    assert as_found("戒指冰凉。它能一次提供 50MP 的施法消耗。") == "戒指冰凉。"


def test_people_are_where_the_players_see_them() -> None:
    scenes = [(1, "你们站在站台上。"), (2, "推开诊所门，沈莲正低头登记。"), (3, "远处传来顾远山的歌声。墙上的照片里顾远山站在河边。")]
    assert seen_at("沈莲", scenes) == 2 and seen_at("顾远山", scenes) is None and seen_at("老陈", scenes) is None
    assert seen_at("沈莲", [*scenes, (4, "沈莲坐在床边。")]) is None, "in two places at once, the notes decide"


def test_a_clue_reads_well_wherever_it_turns_up() -> None:
    assert anywhere("书店角落的《夜行录》页边写着字。", "旧城书店") == "《夜行录》页边写着字。"
    assert anywhere("书店角落的《夜行录》页边写着字。", "旅馆大厅") == "书店角落的《夜行录》页边写着字。"
    assert anywhere("书店的人说，昨晚没有人来过。", "旧城书店") == "书店的人说，昨晚没有人来过。"


def test_where_they_are_standing_is_told_by_the_first_place() -> None:
    assert opening("镇上出了怪事。此刻，你们站在酒吧的包厢里。") == "镇上出了怪事。"
    assert opening("你们站在车站前。") == "你们站在车站前。"


@pytest.mark.parametrize(("seen", "name", "told"), [
    ("灯守，满脸疲惫", "灯守", "满脸疲惫"), ("24 岁，饭店翻译顾小满", "顾小满", "24 岁，饭店翻译"), ("72岁周守义，穿着制服", "周守义", "72岁，穿着制服"),
    ("顾小满，戴眼镜", "小满", "顾小满，戴眼镜"), ("望江楼房东阿婆", "房东阿婆", "望江楼房东阿婆"), ("本地人，名叫周守义", "周守义", "本地人，名叫周守义")])
def test_a_name_is_said_once(seen, name, told) -> None:
    assert without_name(seen, name) == told


def test_what_is_read_out_on_entering_gives_nothing_away() -> None:
    read = _read(Librarian())
    for scene in read.draft.scenes:
        assert scene.summary.startswith("你们") and not re.search("怪物|其实", scene.summary)
    assert in_plain_sight("桌上有一本账。老板其实是凶手。车几天后会被怪物抢走。") == "桌上有一本账。"
    assert as_found("在残骸中，调查员发现了一些奇怪的液体。") == "在残骸中有一些奇怪的液体。"
