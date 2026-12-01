import os
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

import functools
import http.server
import json
import threading
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"   # adjust if needed
FRONTEND_PORT = 5500
PASSWORD = "Pass12345!"


# ---------- Serve the static frontend ----------
@pytest.fixture(scope="session")
def frontend_url():
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(FRONTEND_DIR)
    )
    server = http.server.ThreadingHTTPServer(("localhost", FRONTEND_PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://localhost:{FRONTEND_PORT}"
    server.shutdown()


# ---------- Fake camera/mic for MediaRecorder ----------
@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    return {
        **browser_type_launch_args,
        "args": [
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
        ],
    }


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "permissions": ["camera", "microphone"]}


# ---------- Point the frontend at the TEST backend (every test) ----------
@pytest.fixture(autouse=True)
def use_test_backend(page, live_server):
    page.add_init_script(f"window.__API_BASE__ = '{live_server.url}/api/v1';")


# ---------- Test users (roles are UPPERCASE in this app) ----------
@pytest.fixture
def student(transactional_db):
    return get_user_model().objects.create_user(
        username="student1", password=PASSWORD, role="STUDENT"
    )


@pytest.fixture
def teacher(transactional_db):
    return get_user_model().objects.create_user(
        username="teacher1", password=PASSWORD, role="TEACHER"
    )


# ---------- Fast login: call the API, seed localStorage, reload ----------
@pytest.fixture
def login_as(page, live_server, frontend_url):
    def _login(username, password=PASSWORD):
        resp = page.request.post(
            f"{live_server.url}/api/v1/auth/login/",
            data={"username": username, "password": password},
        )
        assert resp.ok, f"Login API failed: {resp.status} {resp.text()}"
        data = resp.json()
        page.goto(f"{frontend_url}/index.html")
        page.evaluate(
            """d => {
                localStorage.setItem('proctorlens_access_token', d.access);
                localStorage.setItem('proctorlens_refresh_token', d.refresh);
                localStorage.setItem('proctorlens_user', JSON.stringify(d.user));
            }""",
            data,
        )
        page.reload()
    return _login