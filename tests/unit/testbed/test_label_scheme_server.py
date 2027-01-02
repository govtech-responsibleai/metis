"""Which requests the local pipeline server accepts."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_LABEL_SCHEME_DIR = (
    Path(__file__).resolve().parents[3] / "packages/testbed/library/label-scheme"
)
sys.path.insert(0, str(_LABEL_SCHEME_DIR))

import pipeline_server  # noqa: E402
from _shared import request_is_local  # noqa: E402


def test_only_the_server_own_pages_count_as_local() -> None:
    assert request_is_local("http://localhost:8080", "localhost:8080", 8080)
    assert request_is_local("http://127.0.0.1:8080", "127.0.0.1:8080", 8080)
    # Tools such as curl send no Origin.
    assert request_is_local(None, "localhost:8080", 8080)


def test_another_site_is_not_local() -> None:
    assert not request_is_local("https://example.com", "localhost:8080", 8080)
    assert not request_is_local("http://localhost:9999", "localhost:8080", 8080)
    # A site that points its own name at this machine still sends its own Host.
    assert not request_is_local(None, "example.com:8080", 8080)
    assert not request_is_local("null", "localhost:8080", 8080)


class _FakeHandler(pipeline_server.PipelineHandler):
    """A handler with no socket, which records what it would send."""

    def __init__(self, path: str, headers: dict[str, str]) -> None:
        self.path = path
        self.headers = headers  # type: ignore[assignment]
        self.rfile = io.BytesIO(b"{}")
        self.wfile = io.BytesIO()
        self.server = SimpleNamespace(server_port=8080)  # type: ignore[assignment]
        self.sent: list[tuple[str, Any]] = []

    def send_response(self, code: int, message: str | None = None) -> None:
        self.sent.append(("status", code))

    def send_header(self, keyword: str, value: str) -> None:
        self.sent.append((keyword, value))

    def end_headers(self) -> None:
        pass

    def send_error(
        self, code: int, message: str | None = None, explain: str | None = None
    ) -> None:
        self.sent.append(("error", code))


def test_a_post_from_another_site_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(pipeline_server, "_api_sanity_label", calls.append)
    handler = _FakeHandler(
        "/api/sanity-check/label",
        {"Origin": "https://example.com", "Host": "localhost:8080"},
    )

    handler.do_POST()

    assert ("error", 403) in handler.sent
    assert calls == []


def test_a_page_from_a_renamed_host_is_refused() -> None:
    handler = _FakeHandler("/api/sessions", {"Host": "example.com:8080"})

    handler.do_GET()

    assert handler.sent == [("error", 403)]


def test_replies_do_not_invite_other_sites_to_read_them() -> None:
    handler = _FakeHandler("/", {"Host": "localhost:8080"})

    handler._json_response({"ok": True})

    assert all(name != "Access-Control-Allow-Origin" for name, _ in handler.sent)
