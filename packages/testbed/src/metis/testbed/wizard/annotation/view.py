"""Serve the annotation view: one local page with one tab for each queue."""

from __future__ import annotations

import base64
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel

from metis.core.console import console
from metis.testbed.wizard.annotation.store import (
    QUEUE_SUFFIX,
    Label,
    labels_path,
    read_labels,
    read_queue,
    save_label,
)

STATIC = Path(__file__).resolve().parent / "static"


class LabelRequest(BaseModel):
    """What the page sends to save the answers for one item."""

    tab: str
    item_id: str
    annotator: str
    answers: dict[str, bool]
    notes: dict[str, str] = {}
    other_issues: str = ""


def _queues(folder: Path) -> dict[str, Path]:
    return {
        path.name.removesuffix(QUEUE_SUFFIX): path
        for path in sorted(folder.glob(f"*{QUEUE_SUFFIX}"))
    }


def tabs(folder: Path, annotator: str) -> list[dict[str, Any]]:
    """Return one tab for each queue in the folder, with the answers of the annotator."""
    result: list[dict[str, Any]] = []
    for name, path in _queues(folder).items():
        queue = read_queue(path)
        labels = [
            label
            for label in read_labels(labels_path(path))
            if label.annotator == annotator.strip()
        ]
        result.append(
            {
                "id": name,
                "check": queue.human_check.model_dump(),
                "items": [
                    {"id": item.id, "content": item.content} for item in queue.items
                ],
                "answers": {label.item_id: label.answers for label in labels},
                "notes": {label.item_id: label.notes for label in labels},
                "other_issues": {
                    label.item_id: label.other_issues
                    for label in labels
                    if label.other_issues
                },
            }
        )
    return result


def save(folder: Path, body: bytes) -> Label:
    """Save the label that the page sent, in the label file of its tab."""
    request = LabelRequest.model_validate_json(body)
    queue_path = _queues(folder).get(request.tab)
    if queue_path is None:
        raise ValueError(f"The folder has no queue '{request.tab}'.")
    return save_label(
        queue_path,
        item_id=request.item_id,
        annotator=request.annotator,
        answers=request.answers,
        notes=request.notes,
        other_issues=request.other_issues,
    )


def page() -> str:
    """Return the view as one HTML document that needs no other file."""
    css = (STATIC / "annotation.css").read_text(encoding="utf-8")
    for name in sorted(set(re.findall(r"url\('fonts/([^']+)'\)", css))):
        encoded = base64.b64encode((STATIC / "fonts" / name).read_bytes())
        css = css.replace(
            f"url('fonts/{name}')",
            f"url('data:font/woff2;base64,{encoded.decode('ascii')}')",
        )
    script = (STATIC / "annotation.js").read_text(encoding="utf-8")
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace(
        '<link rel="stylesheet" href="annotation.css">', f"<style>{css}</style>"
    )
    return html.replace(
        '<script src="annotation.js"></script>', f"<script>{script}</script>"
    )


def _handler(folder: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, value: Any) -> None:
            self._send(status, "application/json", json.dumps(value).encode())

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/":
                self._send(200, "text/html; charset=utf-8", page().encode())
            elif url.path == "/tabs":
                annotator = parse_qs(url.query).get("annotator", [""])[0]
                try:
                    self._send_json(200, tabs(folder, annotator))
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.path != "/labels":
                self.send_error(404)
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            try:
                label = save(folder, body)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            else:
                self._send_json(200, label.model_dump(mode="json"))

        def log_message(self, format: str, *args: Any) -> None:
            pass

    return Handler


def serve(folder: Path, port: int) -> None:
    """Serve the view for the queues in the folder until the person stops it."""
    count = len(tabs(folder, ""))
    # One thread, so that two saves never write to a label file at the same time.
    with HTTPServer(("127.0.0.1", port), _handler(folder)) as server:
        console.print(f"Annotation view: http://127.0.0.1:{port}/")
        console.print(f"{count} annotation queues in {folder}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            console.print("Annotation view stopped.")
