"""Common assert helpers with Allure attachment of raw responses."""
from __future__ import annotations

import json

import allure
import jsonschema
import requests


def assert_status(resp: requests.Response, expected: int, context: str = "") -> requests.Response:
    allure.attach(resp.text[:2000],
                  name=f"{resp.request.method} {resp.request.url} -> {resp.status_code}",
                  attachment_type=allure.attachment_type.TEXT)
    assert resp.status_code == expected, (
        f"{context}\nexpected HTTP {expected}, got {resp.status_code}\nbody: {resp.text[:500]}"
    )
    return resp


def assert_schema(resp: requests.Response, schema: dict, context: str = "") -> dict:
    body = json.loads(resp.text)
    try:
        jsonschema.validate(body, schema)
    except jsonschema.ValidationError as e:
        raise AssertionError(f"{context}\nschema violation: {e.message}\nat: {list(e.absolute_path)}") from e
    return body
