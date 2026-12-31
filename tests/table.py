"""People at a table, each with their own browser, doing only what the page in front of them offers.

A seat can press a button only if it is on the page, fill in a field only if it is there, and pick an option only if it
is listed. Every page that is opened is looked over on the way: links that lead nowhere, ids used twice, internal codes.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
import re
from typing import Any
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

_TEXT = {"text", "number", "search", "email", "tel", "url", "password"}
_CODE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b|\b(?:npc|scene|clue|investigator|keeper|session|action|objective|beat|event"
                   r"|prompt|draft|actor|check|conclusion|weapon|hero|foe|entry|deed|ask|result|item|spell|attack|resource|reward|adventure)[.\-:][A-Za-z0-9_.\-]{2,}|\b(?:None|True|False|null|undefined)\b")

_ADDRESS = re.compile(r"(?:https?://[\w.:\[\]-]+)?/app/(?:sessions|dnd)/\S+")


@dataclass
class Control:
    name: str
    kind: str
    value: str = ""
    checked: bool = False
    disabled: bool = False
    required: bool = False
    options: list[str] = field(default_factory=list)
    given: dict[str, str | None] = field(default_factory=dict)


@dataclass
class Form:
    action: str
    method: str
    controls: list[Control] = field(default_factory=list)
    buttons: list[Control] = field(default_factory=list)
    words: list[str] = field(default_factory=list)

    @property
    def names(self) -> set[str]:
        return {control.name for control in self.controls}

    def filled(self, **answers: Any) -> dict[str, str | list[str]]:
        """What a browser would send after a person changed these fields; everything else stays as it was drawn."""
        sent: dict[str, list[str]] = {}
        missing = set(answers) - self.names
        assert not missing, f"{self.action} has no field {sorted(missing)}, only {sorted(self.names)}"
        for control in self.controls:
            answer = answers.get(control.name)
            if control.disabled:
                assert answer is None, f"{self.action}: {control.name} is greyed out"
                continue
            if control.kind in {"checkbox", "radio"}:
                ticked = control.checked if answer is None else (
                    answer if isinstance(answer, bool) else control.value in ({answer} if isinstance(answer, str) else set(answer)))
                if ticked:
                    sent.setdefault(control.name, []).append(control.value)
                continue
            value = control.value if answer is None else str(answer)
            if control.kind == "select":
                assert not control.options or value in control.options, f"{self.action}: {control.name} does not offer {value!r}: {control.options}"
            assert not control.required or value.strip(), f"{self.action}: {control.name} has to be filled in"
            sent.setdefault(control.name, []).append(value)
        for name, answer in answers.items():
            picks = [c.value for c in self.controls if c.name == name and c.kind in {"checkbox", "radio"}]
            wanted = [] if isinstance(answer, bool) else [answer] if isinstance(answer, str) else list(answer) if isinstance(answer, Iterable) else []
            assert not picks or set(wanted) <= set(picks), f"{self.action}: {name} does not offer {wanted}: {picks}"
        return {name: values[0] if len(values) == 1 else values for name, values in sent.items()}


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class Page(HTMLParser):
    """The parts of a page that a person can read or use."""

    def __init__(self, html: str, url: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.url, self.html = url, html
        self.forms: list[Form] = []
        self.ids: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.lines: list[str] = []
        self._form: Form | None = None
        self._area: Control | None = None
        self._select: Control | None = None
        self._option_open = False
        self._skip = 0
        self._link: str | None = None
        self._named: dict[str, Form] = {}
        self._later: list[tuple[str, Control, bool]] = []
        self._next_form: dict[str, int] = {}  # the form that an id names or stands above
        self.fills: list[tuple[str, dict[str, str]]] = []
        self.puts: set[str] = set()
        self.feed(html)
        for owner, control, button in self._later:
            if owner in self._named:
                (self._named[owner].buttons if button else self._named[owner].controls).append(control)

    def _add(self, control: Control, given: dict[str, str | None], *, button: bool = False) -> None:
        if owner := given.get("form"):
            self._later.append((owner, control, button))
        elif self._form is not None:
            (self._form.buttons if button else self._form.controls).append(control)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if given.get("id"):
            self.ids.append(str(given["id"]))
            self._next_form[str(given["id"])] = len(self.forms)
        if given.get("data-fill"):
            self.fills.append((str(given.get("href")), json.loads(str(given["data-fill"]))))
        if given.get("data-put"):
            self.puts.add(str(given.get("data-into")))
        if tag in {"script", "style"}:
            self._skip += 1
        elif tag == "a":
            self._link = given.get("href") or ""
            self.links.append((self._link, ""))
        elif tag == "form":
            self._form = Form((given.get("action") or urlsplit(self.url).path).partition("#")[0], (given.get("method") or "get").lower())
            self.forms.append(self._form)
            if given.get("id"):
                self._named[str(given["id"])] = self._form
        flags = {"disabled": "disabled" in given, "required": "required" in given, "given": given}
        name, value = given.get("name") or "", given.get("value")
        if tag == "input" and name:
            kind = given.get("type") or "text"
            if kind == "submit":
                self._add(Control(name, kind, value or "", **flags), given, button=True)
            elif kind not in {"button", "file"}:
                self._add(Control(name, kind, value if value is not None else "on" if kind in {"checkbox", "radio"} else "",
                                  "checked" in given, **flags), given)
        elif tag == "textarea" and name:
            self._area = Control(name, "textarea", **flags)
            self._add(self._area, given)
        elif tag == "select" and name:
            self._select = Control(name, "select", **flags)
            self._add(self._select, given)
        elif tag == "option" and self._select is not None and "disabled" not in given:
            if not self._select.options or "selected" in given:
                self._select.value = value or ""
            self._select.options.append(value or "")
        elif tag == "button" and (given.get("type") or "submit") == "submit":
            self._add(Control(name, given.get("formaction") or "", value or "", **flags), given, button=True)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._skip -= 1
        elif tag == "form":
            self._form = None
        elif tag == "textarea":
            self._area = None
        elif tag == "select":
            self._select = None
        elif tag == "a":
            self._link = None

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._area is not None:
            self._area.value += data
            return
        if text := " ".join(data.split()):
            self.lines.append(text)
            if self._form is not None:
                self._form.words.append(text)
            if self._link is not None:
                self.links[-1] = (self._link, self.links[-1][1] + text)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def said(self) -> str:
        """The page without its navigation."""
        lines = self.lines
        return "\n".join(lines[lines.index("提示音") + 1:] if "提示音" in lines else lines)[:1500]

    def form(self, ending: str, *, having: Iterable[str] = (), saying: str = "") -> Form:
        found = [form for form in self.forms if form.action.endswith(ending) and set(having) <= form.names
                 and saying in " ".join(form.words)]
        assert found, f"{self.url} offers no {ending} {list(having)} {saying}: {sorted({form.action for form in self.forms})}"
        return found[0]

    def has(self, ending: str, *having: str) -> bool:
        return any(form.action.endswith(ending) and set(having) <= form.names for form in self.forms)

    def _can_fill(self, name: str, wanted: dict[str, str]) -> bool:
        place = self._next_form.get(name, len(self.forms))
        controls = {one.name: one for one in self.forms[place].controls} if place < len(self.forms) else {}
        return all((one := controls.get(key)) is not None and (one.kind != "select" or value in one.options) for key, value in wanted.items())

    def problems(self) -> list[str]:
        ids = set(self.ids)
        found = [f"id twice: {name}" for name, count in Counter(self.ids).items() if count > 1]
        found += [f"link to nothing: {href} ({text})" for href, text in self.links if href.startswith("#") and href[1:] not in ids]
        found += [f"words go into nothing: {name}" for name in self.puts - ids]
        found += [f"{href} cannot be filled in with {wanted}" for href, wanted in self.fills if not self._can_fill(href.removeprefix("#"), wanted)]
        found += [f"internal code: {line[:120]}" for line in self.lines if _CODE.search(_ADDRESS.sub("", line))]
        return found


class Seat:
    """One person and their browser."""

    def __init__(self, browser: TestClient, name: str) -> None:
        self.browser, self.name, self.page = browser, name, Page("")
        self.pressed: Counter[str] = Counter()
        self.status = 0

    def _look(self, response, expected: Iterable[int] = (200,)) -> Page:
        self.status = response.status_code
        assert self.status in expected, f"{self.name}: {response.request.method} {response.request.url} → {self.status}\n{Page(response.text).said}"
        self.page = Page(response.text, str(response.url))
        assert not (wrong := self.page.problems()), f"{self.name} at {self.page.url}: {wrong}"
        return self.page

    def open(self, path: str) -> Page:
        return self._look(self.browser.get(path))

    def press(self, ending: str, *, having: Iterable[str] = (), saying: str = "", button: str = "",
              expected: Iterable[int] = (200,), **answers: Any) -> Page:
        """Fill in a form of the page and send it. ``button`` picks one of several by its value or its name."""
        return self.send(self.page.form(ending, having=[*having, *answers], saying=saying), button=button, expected=expected, **answers)

    def send(self, form: Form, *, button: str = "", expected: Iterable[int] = (200,), **answers: Any) -> Page:
        data = form.filled(**answers)
        address = form.action
        if button:
            chosen = next((b for b in form.buttons if button in (b.value, b.name)), None)
            assert chosen, f"{form.action} has no button {button}: {[b.value for b in form.buttons]}"
            assert not chosen.disabled, f"{form.action}: the button {button} is greyed out"
            if chosen.name:
                data[chosen.name] = chosen.value
            address = chosen.kind or address
        else:
            assert form.buttons and not form.buttons[0].disabled, f"{form.action} cannot be sent"
            if form.buttons[0].name:
                data[form.buttons[0].name] = form.buttons[0].value
        parts = urlsplit(self.page.url)
        origin = f"{parts.scheme}://{parts.netloc}"
        self.pressed[re.sub(r".*/(?=[a-z-]+$)", "", address)] += 1
        return self._look(self.browser.post(address or parts.path, data=data, headers={"origin": origin}), expected)
