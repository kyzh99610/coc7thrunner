"""Whatever goes wrong, a browser gets a Chinese page and a program still gets plain data."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

BROWSER = {"accept": "text/html,application/xhtml+xml"}


@pytest.fixture
def broken(client: TestClient) -> TestClient:
    @client.app.get("/app/broken")
    def fail() -> None:
        raise RuntimeError("internal detail")

    @client.app.get("/app/typed")
    def typed(count: int) -> int:
        return count

    @client.app.get("/app/refused")
    def refused() -> None:
        raise HTTPException(status_code=409, detail="kept as it is")

    return TestClient(client.app, raise_server_exceptions=False)


@pytest.mark.parametrize(("path", "status", "words"), [
    ("/app/no-such-page", 404, "这个地址没有内容"),
    ("/app/broken", 500, "已经保存的内容都在"),
    ("/app/typed?count=abc", 422, "填的格式不对"),
])
def test_a_browser_gets_a_page_with_a_way_back(broken: TestClient, path: str, status: int, words: str) -> None:
    page = broken.get(path, headers=BROWSER)
    assert page.status_code == status
    assert page.headers["content-type"].startswith("text/html")
    assert page.headers["cache-control"] == "no-store"
    assert words in page.text and 'href="/app/sessions"' in page.text
    assert "internal detail" not in page.text and "Traceback" not in page.text


def test_programs_still_get_plain_answers(broken: TestClient) -> None:
    assert broken.get("/app/no-such-page").json() == {"detail": "Not Found"}
    assert broken.get("/no-such-page", headers=BROWSER).json() == {"detail": "Not Found"}
    assert broken.get("/app/typed?count=abc").json()["detail"]["code"] == "request_validation_failed"
    assert broken.get("/app/refused", headers=BROWSER).json() == {"detail": "kept as it is"}
    assert broken.get("/app/broken").text == "Internal Server Error"
