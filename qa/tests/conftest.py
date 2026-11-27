"""Shared fixtures: api clients, unique users, task cleanup."""
from __future__ import annotations

import uuid

import allure
import pytest

from api.client import TaskTrackerApi
from db.queries import Db, pg_available, pg_dsn

# 127.0.0.1 instead of localhost: avoids IPv6 resolution delays on Windows hosts
BASE_URL = "http://127.0.0.1:8000"
DEFAULT_PASSWORD = "qa-Passw0rd!"


def _unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@qa.example.com"


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture()
def api(base_url) -> TaskTrackerApi:
    """Anonymous client."""
    return TaskTrackerApi(base_url)


@pytest.fixture(autouse=True)
def user(api: TaskTrackerApi) -> dict:
    """Every test gets a registered+logged-in client by default."""
    email = _unique_email()
    password = DEFAULT_PASSWORD
    resp = api.register(email, password)
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["id"]
    api.login_as(email, password)
    return {"email": email, "password": password, "id": user_id}


@pytest.fixture()
def anonymous_api(base_url) -> TaskTrackerApi:
    """A client with no Authorization header (for auth-negative tests)."""
    return TaskTrackerApi(base_url)


@pytest.fixture()
def second_user(api: TaskTrackerApi) -> dict:
    email = _unique_email("other")
    resp = api.register(email, DEFAULT_PASSWORD)
    assert resp.status_code == 201, resp.text
    return {"email": email, "password": DEFAULT_PASSWORD, "id": resp.json()["id"]}


class CleanupTracker:
    """Removes tasks created during a test (yield-teardown runs even on failure)."""

    def __init__(self, api: TaskTrackerApi) -> None:
        self.api = api
        self._task_ids: list[int] = []

    def register_task(self, task_id: int) -> None:
        self._task_ids.append(task_id)

    def cleanup(self) -> None:
        for task_id in self._task_ids:
            resp = self.api.delete_task(task_id)
            if resp.status_code not in (200, 204, 404):
                allure.attach(
                    f"task {task_id}: {resp.status_code} {resp.text}",
                    name="cleanup-error",
                    attachment_type=allure.attachment_type.TEXT,
                )
        self._task_ids.clear()


@pytest.fixture()
def cleanup(api: TaskTrackerApi) -> CleanupTracker:
    tracker = CleanupTracker(api)
    yield tracker
    tracker.cleanup()


@pytest.fixture()
def task(api: TaskTrackerApi, user: dict, cleanup: CleanupTracker) -> dict:
    """A single pre-created task owned by `user`."""
    resp = api.create_task("fixture task", description="created in fixture")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    cleanup.register_task(body["id"])
    return body


@pytest.fixture()
def db() -> Db | None:
    """PostgreSQL helper; tests marked @db skip when PG is not reachable."""
    if not pg_available():
        pytest.skip("PostgreSQL is not reachable")
    handle = Db(pg_dsn())
    yield handle
    handle.close()
