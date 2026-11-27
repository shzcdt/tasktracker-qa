"""Authorization: JWT negatives, 401 vs 403."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.mark.regress
@allure.feature("auth")
def test_register_duplicate_email_conflict(api, user):
    resp = api.register(user["email"], "another-Pass1!")
    assert resp.status_code == 409, "re-registering the same email must be a conflict"


@pytest.mark.regress
@allure.feature("auth")
@pytest.mark.parametrize(
    "email",
    ["not-an-email", "", "user@", "@qa.example.com", "user@.local"],
    ids=["no-at", "empty", "no-domain", "no-local", "dot-domain"],
)
def test_register_rejects_invalid_email(api, email):
    assert api.register(email, "qa-Passw0rd!").status_code in (400, 422)


@pytest.mark.regress
@allure.feature("auth")
@pytest.mark.parametrize("password", ["", "short", "x" * 65], ids=["empty", "too-short", "too-long"])
def test_register_rejects_bad_password(api, password):
    assert api.register("pw-check@qa.example.com", password).status_code in (400, 422)


@pytest.mark.regress
@allure.feature("auth")
def test_login_wrong_password_401(api, user):
    resp = api.login(user["email"], "wrong-password")
    assert resp.status_code == 401
    assert "password" not in resp.text.lower() or "Invalid credentials" in resp.text


@pytest.mark.regress
@allure.feature("auth")
def test_login_unknown_user_401(api):
    assert api.login("nobody@qa.example.com", "qa-Passw0rd!").status_code == 401


@pytest.mark.regress
@allure.feature("auth")
def test_no_token_401(api, anonymous_api):
    resp = anonymous_api.list_tasks()
    assert resp.status_code == 401


@pytest.mark.regress
@allure.feature("auth")
def test_garbage_token_401(api, anonymous_api):
    anonymous_api.token = "not-a-jwt"
    assert anonymous_api.list_tasks().status_code == 401


@pytest.mark.regress
@allure.feature("auth")
def test_tampered_token_401(api, user, anonymous_api):
    """Flip payload chars: signature must fail."""
    token = api.token
    middle = token[len(token) // 2]
    replacement = "A" if middle != "A" else "B"
    anonymous_api.token = token[: len(token) // 2] + replacement + token[len(token) // 2 + 1:]
    assert anonymous_api.list_tasks().status_code == 401


@pytest.mark.regress
@allure.feature("auth")
def test_expired_token_401(api, user, anonymous_api, monkeypatch):
    """Sign a token with an already-past expiry using the demo secret (documented)."""
    import datetime as dt

    import jwt

    expired = jwt.encode(
        {"sub": str(user["id"]), "exp": int(dt.datetime.now(tz=dt.timezone.utc).timestamp()) - 10},
        "qa-demo-secret-change-me",
        algorithm="HS256",
    )
    anonymous_api.token = expired
    assert anonymous_api.list_tasks().status_code == 401


@pytest.mark.regress
@allure.feature("auth")
def test_me_returns_current_user(api, user):
    body = assert_schema(assert_status(api.me(), 200, "me"), schemas.user)
    assert body["id"] == user["id"]
    assert body["email"] == user["email"]
