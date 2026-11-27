"""API client layer: tests never call `requests` directly."""
from __future__ import annotations

import requests


class ApiError(AssertionError):
    """Raised when the API returns an unexpected transport-level failure."""


class TaskTrackerApi:
    """Thin typed wrapper over the TaskTracker REST API (POM-аналог для API)."""

    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token: str | None = None

    # ------------------------------------------------------------------ core
    def request(
        self,
        method: str,
        path: str,
        *,
        json: object = None,
        data: object = None,
        auth: bool = True,
        headers: dict[str, str] | None = None,
        params: dict | None = None,
    ) -> requests.Response:
        hdrs: dict[str, str] = {}
        if auth and self.token:
            hdrs["Authorization"] = f"Bearer {self.token}"
        if headers:
            hdrs.update(headers)
        return requests.request(
            method,
            f"{self.base_url}{path}",
            json=json,
            data=data,
            headers=hdrs,
            params=params,
            timeout=self.timeout,
        )

    # ------------------------------------------------------------------ auth
    def register(self, email: str, password: str, **kw) -> requests.Response:
        return self.request("POST", "/api/auth/register", json={"email": email, "password": password}, **kw)

    def login(self, email: str, password: str) -> requests.Response:
        return self.request("POST", "/api/auth/login", json={"email": email, "password": password}, auth=False)

    def login_as(self, email: str, password: str) -> None:
        resp = self.login(email, password)
        if resp.status_code != 200:
            raise ApiError(f"login failed: {resp.status_code} {resp.text}")
        self.token = resp.json()["access_token"]

    def me(self, **kw) -> requests.Response:
        return self.request("GET", "/api/auth/me", **kw)

    # ----------------------------------------------------------------- tasks
    def create_task(self, title: str, *, description: str = "", priority: str = "MEDIUM",
                    due_date: str | None = None, **kw) -> requests.Response:
        payload: dict = {"title": title, "description": description, "priority": priority}
        if due_date is not None:
            payload["due_date"] = due_date
        return self.request("POST", "/api/tasks", json=payload, **kw)

    def get_task(self, task_id: int | str, **kw) -> requests.Response:
        return self.request("GET", f"/api/tasks/{task_id}", **kw)

    def list_tasks(self, *, limit: int | None = None, offset: int | None = None,
                   status: str | None = None, priority: str | None = None,
                   sort: str | None = None, **kw) -> requests.Response:
        params = {k: v for k, v in {
            "limit": limit, "offset": offset, "status": status,
            "priority": priority, "sort": sort,
        }.items() if v is not None}
        return self.request("GET", "/api/tasks", params=params or None, **kw)

    def update_task(self, task_id: int | str, *, title: str, description: str = "",
                    status: str = "NEW", priority: str = "MEDIUM",
                    due_date: str | None = None, **kw) -> requests.Response:
        payload: dict = {"title": title, "description": description, "status": status, "priority": priority}
        if due_date is not None:
            payload["due_date"] = due_date
        return self.request("PUT", f"/api/tasks/{task_id}", json=payload, **kw)

    def delete_task(self, task_id: int | str, **kw) -> requests.Response:
        return self.request("DELETE", f"/api/tasks/{task_id}", **kw)

    # -------------------------------------------------------------- comments
    def add_comment(self, task_id: int | str, text: str, **kw) -> requests.Response:
        return self.request("POST", f"/api/tasks/{task_id}/comments", json={"text": text}, **kw)

    def list_comments(self, task_id: int | str, **kw) -> requests.Response:
        return self.request("GET", f"/api/tasks/{task_id}/comments", **kw)

    def delete_comment(self, comment_id: int | str, **kw) -> requests.Response:
        return self.request("DELETE", f"/api/comments/{comment_id}", **kw)
