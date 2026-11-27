"""Contract checks: responses match JSON Schema; errors are structured."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.mark.regress
@allure.feature("contract")
def test_task_response_contract(api, cleanup):
    body = assert_schema(assert_status(api.create_task("contract", due_date="2027-01-05"), 201), schemas.task)
    cleanup.register_task(body["id"])


@pytest.mark.regress
@allure.feature("contract")
def test_task_get_contract(api, task):
    assert_schema(assert_status(api.get_task(task["id"]), 200), schemas.task)


@pytest.mark.regress
@allure.feature("contract")
def test_error_response_is_structured(api, anonymous_api):
    """Error body is a structured object with `detail`, never a stack trace."""
    resp = anonymous_api.list_tasks()
    assert resp.status_code == 401
    body = resp.json()
    assert isinstance(body, dict) and "detail" in body, f"error must be {{detail: ...}}, got: {body}"
    assert "Traceback" not in resp.text, "internal error leaked into response"


@pytest.mark.regress
@allure.feature("contract")
def test_token_contract(api, user):
    assert_schema(assert_status(api.login(user["email"], user["password"]), 200), schemas.token)
