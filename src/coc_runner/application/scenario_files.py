"""The words of a scenario that somebody already has: a PDF, a Word file or plain text.

Only the words are taken. Nothing in the file is run, opened or fetched, and the file itself is not kept.
"""
from __future__ import annotations

from collections import Counter
import ctypes
from html import unescape
from io import BytesIO
import logging
import re
import sys
import zipfile
import zlib

MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_PAGES = 400
MAX_WORDS = 200_000
MAX_DOCUMENT_XML = 64 * 1024 * 1024
PART = 1800  # Characters in one piece. Ollama often allows a small model no more than 4096 tokens, and the answer has to fit as well.
KINDS = (".pdf", ".docx", ".txt", ".md")

_ENDS = re.compile(r"[。！？…：；”」』）)\]!?:;.]$")
_CONTENTS = re.compile(r"(?:[.·．…]\s*){5,}\s*\d*\s*$|PAGEREF")
_HEADING = re.compile(r"^#+ |^第[一二三四五六七八九十百\d]+[章节幕部回天夜]|^[一二三四五六七八九十]{1,3}、|^\d{1,2}(?:\.\d{1,2}){0,2}[ 、．.]\S|^(?:序章|尾声|导入|引子|结局|附录|背景|开场|幕间)")


class CannotRead(ValueError):
    """Said to the person who chose the file."""


def paragraphs(name: str, content: bytes, *, first_page: int = 1, last_page: int = 0) -> list[str]:
    """What is written in the file, one paragraph each, without page numbers, running heads and the table of contents."""
    kind = name.lower().rpartition(".")[2]
    if not content:
        raise CannotRead("这个文件是空的。")
    if kind == "pdf" or content[:5] == b"%PDF-":
        found = _unwrapped(_pdf_pages(content, first_page, last_page))
    elif kind == "docx" or content[:4] == b"PK\x03\x04":
        found = _docx(content)
    elif kind == "doc" or content[:4] == b"\xd0\xcf\x11\xe0":
        raise CannotRead("读不了旧版的 .doc。用 Word 打开，另存为 .docx 再来。")
    elif kind in {"txt", "md"}:
        found = _plain(content).splitlines()
    else:
        raise CannotRead("只能读 PDF、Word（.docx）和纯文本（.txt）。")
    found = [line for one in _simplified("\n".join(found)).split("\n")
             if (line := re.sub(r"[ \t\u3000]+", " ", one).strip()) and not _CONTENTS.search(line)]
    if sum(map(len, found)) < 200:
        raise CannotRead("这份 PDF 里只有图片，没有能读的文字。扫描的剧本要先转成文字。" if kind == "pdf" else "这个文件里几乎没有字。")
    return found


def parts(found: list[str], size: int = PART) -> list[str]:
    """Pieces a small model can hold, broken at headings where there are any."""
    made: list[str] = []
    now: list[str] = []
    length = total = 0
    for line in (piece for one in found for piece in _short(one, size)):
        if now and (length + len(line) > size or length > size // 2 and _is_heading(line)):
            made.append("\n".join(now))
            now, length = [], 0
        now.append(line)
        length += len(line) + 1
        total += len(line)
        if total > MAX_WORDS:
            break
    return [*made, "\n".join(now)] if now else made


def _simplified(text: str) -> str:
    """A book in traditional characters, in the characters of everything else here. Windows knows how; elsewhere it stays as it is."""
    if sys.platform != "win32" or sum(text.count(mark) for mark in "這個們來對說會為時後") * 50 < len(text):
        return text
    change, simplify = ctypes.windll.kernel32.LCMapStringEx, 0x02000000
    length = len(text.encode("utf-16-le", "surrogatepass")) // 2
    made = ctypes.create_unicode_buffer(length + 1)
    if not change("zh-CN", simplify, text, length, made, length, None, None, 0):
        return text
    return made.value.translate(str.maketrans("後乾裏遊祕鬥佈嚐", "后干里游秘斗布尝"))


def _is_heading(line: str) -> bool:
    return len(line) <= 40 and bool(_HEADING.search(line))


def _short(line: str, size: int) -> list[str]:
    if len(line) <= size:
        return [line]
    made, now = [], ""
    for sentence in re.findall(r".+?(?:[。！？!?]+[”」』）]*|$)", line, re.S):
        for piece in (sentence[i:i + size] for i in range(0, len(sentence), size)):
            if now and len(now) + len(piece) > size:
                made.append(now)
                now = ""
            now += piece
    return [*made, now] if now else made


def _plain(content: bytes) -> str:
    if content[:2] in {b"\xff\xfe", b"\xfe\xff"}:
        return content.decode("utf-16", "replace")
    for code in ("utf-8-sig", "gb18030", "big5"):
        try:
            return content.decode(code)
        except UnicodeDecodeError:
            continue
    raise CannotRead("这个文本文件的编码认不出来。用记事本打开，另存为 UTF-8 再来。")


def _docx(content: bytes) -> list[str]:
    try:
        with zipfile.ZipFile(BytesIO(content)) as packed:
            entry = packed.getinfo("word/document.xml")
            if entry.file_size > MAX_DOCUMENT_XML:
                raise CannotRead("这个 Word 文件太长了。分成几份再来。")
            with packed.open(entry) as member:
                written = member.read(MAX_DOCUMENT_XML + 1).decode("utf-8", "replace")
    except (KeyError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError) as exc:
        raise CannotRead("这个 Word 文件打不开：可能坏了，或者加了密码。") from exc
    found = []
    # A text box is written twice, the second time for old programs. Deleted words and field codes are not on the page.
    written = re.sub(r"<mc:Fallback>.*?</mc:Fallback>|<w:del .*?</w:del>|<w:instrText.*?</w:instrText>", "", written, flags=re.S)
    for paragraph in written.split("</w:p>"):
        heading = re.search(r'<w:pStyle w:val="(?:Heading ?|heading ?)?[1-4]"', paragraph)
        words = re.sub(r"<w:tab ?/>|<w:tab [^>]*/>", " ", paragraph)
        words = re.sub(r"<w:br[^>]*/>|<w:cr ?/>", "\n", words)
        words = unescape("".join(text or line for text, line in re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>|(\n)", words)))
        found += [("## " if heading and len(line) < 60 else "") + line for line in words.splitlines() if line.strip()]
    return found


def _pdf_pages(content: bytes, first: int, last: int) -> list[list[str]]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # It has something to say about nearly every file.
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise CannotRead("这份 PDF 加了密码，读不了。")
        count = len(reader.pages)
        if first > count:
            raise CannotRead(f"这份 PDF 只有 {count} 页。")
        chosen = range(max(1, first) - 1, min(count, last or count))
        if len(chosen) > MAX_PAGES:
            raise CannotRead(f"一次最多读 {MAX_PAGES} 页，这份有 {count} 页。写上从第几页读到第几页。")
        pages = [(reader.pages[number].extract_text() or "").splitlines() for number in chosen]
    except CannotRead:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError, OSError, zlib.error) as exc:
        raise CannotRead("这份 PDF 打不开，可能坏了。") from exc
    return [[line.strip() for line in page if line.strip()] for page in pages]


def _unwrapped(pages: list[list[str]]) -> list[str]:
    """Lines cut at the edge of the page belong together. What stands on most pages is a running head, not a sentence."""
    everywhere = Counter(line for page in pages for line in {*page[:2], *page[-2:]})
    often = {line for line, count in everywhere.items() if count > 3 and count > len(pages) * .3}
    lines = [line for page in pages for line in page if line not in often and not re.fullmatch(r"[-–—\s]*(?:\d{1,4}|[IVXLCivxlc]{1,6})[-–—\s]*|[•●·○■]", line)]
    if not lines:
        return []
    full = sorted(len(line) for line in lines)[int(len(lines) * .85)]
    found, open_line = [], ""
    for line in lines:
        if open_line and not _is_heading(line):
            gap = " " if re.search(r"[A-Za-z0-9,]$", open_line) and re.match(r"[A-Za-z0-9]", line) else ""
            line = open_line + gap + line
        elif open_line:
            found.append(open_line)
        last_piece = len(line) - len(open_line)
        open_line = ""
        if last_piece >= full * .8 and not _ENDS.search(line) and len(line) < PART:
            open_line = line
        else:
            found.append(line)
    return [*found, open_line] if open_line else found
