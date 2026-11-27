"""JSON Schemas of API responses — contract checks independent of implementation."""
from __future__ import annotations

import json
import pathlib

SCHEMAS_DIR = pathlib.Path(__file__).parent


def load(name: str) -> dict:
    return json.loads((SCHEMAS_DIR / f"{name}.json").read_text(encoding="utf-8"))


task = load("task")
user = load("user")
token = load("token")
page = load("page")
comment = load("comment")
