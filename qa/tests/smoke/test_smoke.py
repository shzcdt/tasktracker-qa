"""Smoke suite: critical path, runs on every PR."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.mark.smoke
@allure.feature("smoke")
def test_health(api):
    resp = api.request("GET", "/health", auth=False)
    assert_status(resp, 200, "health endpoint")
    assert resp.json() == {"status": "ok"}


@pytest.mark.smoke
@allure.feature("smoke")
def test_register_login_me(api):
    email = "smoke-critical@qa.example.com"
    api.register(email, "qa-Passw0rd!")  # may already exist from a previous run -> 409 is fine
    resp = api.login(email, "qa-Passw0rd!")
    assert_status(resp, 200, "login")
    body = assert_schema(resp, schemas.token)
    api.token = body["access_token"]
    resp = api.me()
    assert_status(resp, 200, "me")
    assert resp.json()["email"] == email


@pytest.mark.smoke
@allure.feature("smoke")
def test_task_lifecycle_smoke(api, user, cleanup):
    resp = api.create_task("smoke task")
    assert_status(resp, 201, "create")
    body = assert_schema(resp, schemas.task)
    cleanup.register_task(body["id"])

    resp = api.update_task(body["id"], title="smoke task", status="DONE")
    assert_status(resp, 200, "update")
    assert resp.json()["status"] == "DONE"

    resp = api.delete_task(body["id"])
    assert_status(resp, 204, "delete")
    assert_status(api.get_task(body["id"]), 404, "get after delete")


@pytest.mark.smoke
@allure.feature("smoke")
def test_openapi_contract_is_published(api):
    resp = api.request("GET", "/openapi.json", auth=False)
    assert_status(resp, 200, "openapi")
    spec = resp.json()
    assert "/api/tasks" in spec["paths"], "tasks endpoint missing from spec"
