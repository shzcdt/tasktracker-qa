"""Task CRUD: positive scenarios and business flows."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_create_task_with_all_fields(api, user, cleanup):
    resp = api.create_task(
        "buy oat milk",
        description="promocategory, remember the expiry date",
        priority="HIGH",
        due_date="2026-12-01",
    )
    body = assert_schema(assert_status(resp, 201, "create with all fields"), schemas.task)
    cleanup.register_task(body["id"])
    assert body["title"] == "buy oat milk"
    assert body["description"] == "promocategory, remember the expiry date"
    assert body["priority"] == "HIGH"
    assert body["due_date"] == "2026-12-01"
    assert body["status"] == "NEW"
    assert body["owner_id"] == user["id"]


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_defaults_are_applied(api, user, cleanup):
    body = assert_schema(assert_status(api.create_task("minimal task"), 201), schemas.task)
    cleanup.register_task(body["id"])
    assert body["status"] == "NEW"
    assert body["priority"] == "MEDIUM"
    assert body["description"] == ""
    assert body["due_date"] is None


@pytest.mark.regress
@allure.feature("tasks/crud")
@pytest.mark.parametrize("priority", ["LOW", "MEDIUM", "HIGH"])
def test_create_accepts_every_priority(api, cleanup, priority):
    body = assert_schema(assert_status(api.create_task("p", priority=priority), 201), schemas.task)
    cleanup.register_task(body["id"])
    assert body["priority"] == priority


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_full_lifecycle(api, cleanup):
    task_id = assert_status(api.create_task("lifecycle"), 201).json()["id"]
    cleanup.register_task(task_id)

    for status_value in ("IN_PROGRESS", "DONE", "ARCHIVED"):
        resp = api.update_task(task_id, title="lifecycle", status=status_value)
        assert_status(resp, 200, f"update status -> {status_value}")
        assert resp.json()["status"] == status_value

    assert_status(api.get_task(task_id), 200)


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_update_is_idempotent(api, cleanup):
    task_id = assert_status(api.create_task("idem"), 201).json()["id"]
    cleanup.register_task(task_id)
    payload = dict(title="idem", description="same", status="IN_PROGRESS", priority="HIGH")
    r1 = api.request("PUT", f"/api/tasks/{task_id}", json=payload)
    r2 = api.request("PUT", f"/api/tasks/{task_id}", json=payload)
    assert_status(r1, 200, "PUT #1")
    assert_status(r2, 200, "PUT #2 (repeat)")
    assert r1.json() == r2.json(), "repeating an identical PUT must not change the resource"


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_unicode_and_emoji_title(api, cleanup):
    body = assert_status(api.create_task("заказ 🍕 пиццы — «вечер»"), 201).json()
    cleanup.register_task(body["id"])
    assert body["title"] == "заказ 🍕 пиццы — «вечер»"


@pytest.mark.regress
@allure.feature("tasks/crud")
def test_delete_twice_returns_404_then(api, cleanup):
    task_id = assert_status(api.create_task("to delete"), 201).json()["id"]
    cleanup.register_task(task_id)
    assert_status(api.delete_task(task_id), 204, "first delete")
    assert_status(api.get_task(task_id), 404, "get after delete")
    assert_status(api.delete_task(task_id), 404, "second delete")
