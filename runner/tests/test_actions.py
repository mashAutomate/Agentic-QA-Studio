import pytest

from aqs_runner.core.actions import ActionError, build_url, navigate


class FakeDriver:
    def __init__(self):
        self.visited = []

    def get(self, url):
        self.visited.append(url)


def test_build_url_joins_base_and_path():
    assert build_url("http://127.0.0.1:8000", "/login") == "http://127.0.0.1:8000/login"


def test_trailing_slash_on_base_is_handled():
    assert build_url("https://app.example.invalid/", "/home") == "https://app.example.invalid/home"


def test_port_and_query_style_paths_are_fine():
    assert build_url("http://localhost:3000", "/a/b?x=1") == "http://localhost:3000/a/b?x=1"


@pytest.mark.parametrize("path", [
    "login",                         # no leading slash
    "//evil.example.invalid/x",      # protocol-relative
    "https://evil.example.invalid",  # absolute URL
    "/ok path",                      # whitespace
    "/a:b",                          # colon
    "",
])
def test_unsafe_paths_are_refused(path):
    with pytest.raises(ActionError):
        build_url("http://127.0.0.1:8000", path)


@pytest.mark.parametrize("base", [
    "127.0.0.1:8000",                 # no scheme
    "ftp://host",                     # wrong scheme
    "http://host/with/path",          # path in base
    "http://host evil",               # whitespace
    "javascript:alert(1)",
    "",
])
def test_bad_base_urls_are_refused(base):
    with pytest.raises(ActionError):
        build_url(base, "/login")


def test_navigate_calls_driver_once_with_the_final_url():
    driver = FakeDriver()
    assert navigate(driver, "http://127.0.0.1:8000", "/login") == "http://127.0.0.1:8000/login"
    assert driver.visited == ["http://127.0.0.1:8000/login"]


def test_navigate_with_unsafe_path_never_touches_the_driver():
    driver = FakeDriver()
    with pytest.raises(ActionError):
        navigate(driver, "http://127.0.0.1:8000", "//evil.example.invalid")
    assert driver.visited == []
