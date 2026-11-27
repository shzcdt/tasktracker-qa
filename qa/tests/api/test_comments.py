"""Comments: nested resources and cascade behaviour."""
import allure
import pytest

import schemas
from tests.helpers import assert_schema, assert_status


@pytest.mark.regress
@allure.feature("comments")
def test_add_and_list_comment(api, task):
    created = assert_schema(assert_status(api.add_comment(task["id"], "первый комментарий"), 201), schemas.comment)
    assert created["task_id"] == task["id"]
    comments = assert_schema(assert_status(api.list_comments(task["id"]), 200), {"type": "array"})
    assert len(comments) == 1
    assert comments[0]["text"] == "первый комментарий"


@pytest.mark.regress
@allure.feature("comments")
@pytest.mark.parametrize("text", ["", "   ", None], ids=["empty", "whitespace", "null"])
def test_rejects_blank_comment(api, task, text):
    resp = api.request("POST", f"/api/tasks/{task['id']}/comments", json={"text": text})
    assert resp.status_code in (400, 422)


@pytest.mark.regress
@allure.feature("comments")
def test_rejects_comment_over_max(api, task):
    resp = api.request("POST", f"/api/tasks/{task['id']}/comments", json={"text": "z" * 501})
    assert resp.status_code in (400, 422)


@pytest.mark.regress
@allure.feature("comments")
def test_delete_comment(api, task):
    comment_id = assert_status(api.add_comment(task["id"], "to delete"), 201).json()["id"]
    assert_status(api.delete_comment(comment_id), 204)
    comments = assert_status(api.list_comments(task["id"]), 200).json()
    assert comments == []


@pytest.mark.regress
@allure.feature("comments")
def test_delete_unknown_comment_404(api, task):
    assert api.delete_comment(999_999_999).status_code == 404


@pytest.mark.regress
@allure.feature("comments")
def test_task_deletion_cascades_comments(api, cleanup, db):
    task_id = assert_status(api.create_task("cascade"), 201).json()["id"]
    cleanup.register_task(task_id)
    comment_id = assert_status(api.add_comment(task_id, "will disappear"), 201).json()["id"]

    assert_status(api.delete_task(task_id), 204)

    if db is not None:  # SQL validation of the cascade (PostgreSQL runs only)
        assert db.count("comments", "id = %s", (comment_id,)) == 0, \
            "comment must be cascade-deleted together with its task"
    else:
        # Fallback validation through the API
        assert api.delete_comment(comment_id).status_code == 404
