"""Fixtures for browser end-to-end tests: a real backend, the Vite dev server and Chrome."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import uvicorn

from app.main import create_app
from tests.conftest import make_settings

ROOT = Path(__file__).resolve().parents[3]
FRONTEND = ROOT / "frontend"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")

try:
    from playwright.sync_api import Browser, Page, sync_playwright

    PLAYWRIGHT_AVAILABLE = True
except ImportError:  # playwright is a dev dependency
    PLAYWRIGHT_AVAILABLE = False

E2E_READY = bool(CHROME) and PLAYWRIGHT_AVAILABLE and (FRONTEND / "node_modules").exists()
skip_without_browser = pytest.mark.skipif(
    not E2E_READY, reason="needs Google Chrome, playwright and frontend/node_modules"
)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _wait_for(url: str, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except (urllib.error.URLError, OSError):
            time.sleep(0.2)
    raise AssertionError(f"{url} did not become ready")


@dataclass(frozen=True)
class Stack:
    """URLs of the running frontend and backend."""

    web_url: str
    api_url: str


@pytest.fixture(scope="session")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    """Real FastAPI server (isolated data) plus the Vite dev server proxying to it."""
    workspace = tmp_path_factory.mktemp("e2e")
    settings = make_settings(workspace, log_level="WARNING")
    api_port, web_port = _free_port(), _free_port()
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), host="127.0.0.1", port=api_port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    vite = subprocess.Popen(
        [
            str(FRONTEND / "node_modules" / ".bin" / "vite"),
            "--host",
            "127.0.0.1",
            "--port",
            str(web_port),
            "--strictPort",
        ],
        cwd=FRONTEND,
        env={**os.environ, "APP_HOST": "127.0.0.1", "APP_PORT": str(api_port)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for(f"http://127.0.0.1:{api_port}/api/v1/health")
        _wait_for(f"http://127.0.0.1:{web_port}/")
        yield Stack(f"http://127.0.0.1:{web_port}", f"http://127.0.0.1:{api_port}")
    finally:
        vite.terminate()
        vite.wait(timeout=20)
        server.should_exit = True
        thread.join(timeout=30)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome", headless=True)
        yield chrome
        chrome.close()


@pytest.fixture()
def page(browser: Browser, stack: Stack) -> Iterator[Page]:
    """A fresh browser context per test; uncaught page errors fail the test."""
    context = browser.new_context(viewport={"width": 1300, "height": 900})
    page = context.new_page()
    page.set_default_timeout(20_000)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    context.close()
    assert not errors, f"uncaught page errors: {errors}"
