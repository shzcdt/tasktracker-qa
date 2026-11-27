"""Pagination, filtering, sorting."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.fixture()
def seeded_tasks(api, cleanup):
    """5 tasks with distinct priorities/statuses for filter checks."""
    ids = []
    specs = [
        ("alpha", "NEW", "LOW"),
        ("beta", "NEW", "MEDIUM"),
        ("gamma", "IN_PROGRESS", "HIGH"),
        ("delta", "DONE", "MEDIUM"),
        ("epsilon", "NEW", "HIGH"),
    ]
    for title, status_value, priority in specs:
        task_id = assert_status(api.create_task(title, priority=priority), 201).json()["id"]
        cleanup.register_task(task_id)
        if status_value != "NEW":
            assert_status(
                api.request("PUT", f"/api/tasks/{task_id}",
                            json={"title": title, "status": status_value, "priority": priority}),
                200,
            )
        ids.append(task_id)
    return ids


@pytest.mark.regress
@allure.feature("tasks/list")
def test_pagination_basic(api, seeded_tasks):
    page1 = assert_schema(assert_status(api.list_tasks(limit=2, offset=0), 200), schemas.page)
    page2 = assert_schema(assert_status(api.list_tasks(limit=2, offset=2), 200), schemas.page)
    ids1 = {t["id"] for t in page1["items"]}
    ids2 = {t["id"] for t in page2["items"]}
    assert not ids1 & ids2, "pages must not overlap"
    assert page1["total"] >= 5
    assert page1["limit"] == 2 and page2["offset"] == 2


@pytest.mark.regress
@allure.feature("tasks/list")
@pytest.mark.parametrize("limit,offset", [(0, 0), (-1, 0), (101, 0), (10, -1)], ids=["zero-limit", "negative-limit", "over-max-limit", "negative-offset"])
def test_pagination_rejects_out_of_range_params(api, limit, offset):
    resp = api.request("GET", "/api/tasks", params={"limit": limit, "offset": offset})
    assert resp.status_code in (400, 422), f"limit={limit}, offset={offset} must be rejected"


@pytest.mark.regress
@allure.feature("tasks/list")
def test_offset_beyond_total_returns_empty_page(api):
    page = assert_schema(assert_status(api.list_tasks(limit=10, offset=10**9), 200), schemas.page)
    assert page["items"] == []


@pytest.mark.regress
@allure.feature("tasks/list")
def test_filter_by_status(api, seeded_tasks):
    page = assert_schema(assert_status(api.list_tasks(status="NEW"), 200), schemas.page)
    assert page["items"], "seeded NEW tasks must be returned"
    assert all(t["status"] == "NEW" for t in page["items"])


@pytest.mark.regress
@allure.feature("tasks/list")
def test_filter_by_priority(api, seeded_tasks):
    page = assert_schema(assert_status(api.list_tasks(priority="HIGH"), 200), schemas.page)
    assert page["items"]
    assert all(t["priority"] == "HIGH" for t in page["items"])


@pytest.mark.regress
@allure.feature("tasks/list")
@pytest.mark.parametrize("sort", ["created_at", "due_date", "priority"], ids=["by-created", "by-due", "by-priority"])
def test_valid_sort_values(api, sort):
    assert_status(api.list_tasks(sort=sort), 200)


@pytest.mark.regress
@allure.feature("tasks/list")
def test_invalid_sort_value_400(api):
    resp = api.list_tasks(sort="title; DROP TABLE users")
    assert resp.status_code in (400, 422), "unknown sort value must be rejected"
