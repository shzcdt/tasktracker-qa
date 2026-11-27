"""Negative scenarios and input validation — generated from test-design techniques."""
import allure
import pytest


@pytest.mark.regress
@allure.feature("tasks/validation")
class TestTitleValidation:
    @pytest.mark.parametrize("title", ["", "   "], ids=["empty", "whitespace-only"])
    def test_rejects_blank_title(self, api, title):
        assert api.create_task(title).status_code in (400, 422), "blank title must be rejected"

    def test_rejects_missing_title(self, api):
        resp = api.request("POST", "/api/tasks", json={"description": "no title"})
        assert resp.status_code in (400, 422)

    def test_rejects_title_over_max(self, api):
        assert api.create_task("x" * 201).status_code in (400, 422)

    def test_accepts_title_at_max(self, api, cleanup):
        resp = api.create_task("x" * 200)
        assert resp.status_code == 201
        cleanup.register_task(resp.json()["id"])

    def test_rejects_non_string_title(self, api):
        resp = api.request("POST", "/api/tasks", json={"title": 12345})
        assert resp.status_code in (400, 422)

    def test_sql_injection_in_title_is_stored_as_data(self, api, cleanup):
        payload = "x'; DROP TABLE tasks; --"
        resp = api.create_task(payload)
        assert resp.status_code == 201, "injection must not be interpreted as SQL"
        cleanup.register_task(resp.json()["id"])
        assert api.get_task(resp.json()["id"]).json()["title"] == payload

    def test_script_tag_in_title_is_stored_as_data(self, api, cleanup):
        payload = "<script>alert(1)</script>"
        resp = api.create_task(payload)
        assert resp.status_code == 201
        cleanup.register_task(resp.json()["id"])
        assert api.get_task(resp.json()["id"]).json()["title"] == payload


@pytest.mark.regress
@allure.feature("tasks/validation")
class TestDescriptionValidation:
    def test_rejects_description_over_max(self, api):
        assert api.create_task("t", description="y" * 2001).status_code in (400, 422)

    def test_null_description(self, api):
        resp = api.request("POST", "/api/tasks", json={"title": "t", "description": None})
        assert resp.status_code in (400, 422), "null description must be rejected"


@pytest.mark.regress
@allure.feature("tasks/validation")
class TestEnumValidation:
    @pytest.mark.parametrize("priority", ["URGENT", "high", "", 5, None], ids=["unknown", "lowercase", "empty", "int", "null"])
    def test_rejects_invalid_priority(self, api, priority):
        resp = api.request("POST", "/api/tasks", json={"title": "t", "priority": priority})
        assert resp.status_code in (400, 422), f"priority={priority!r} must be rejected"

    @pytest.mark.parametrize("status_value", ["OPEN", "done", 1], ids=["unknown", "lowercase", "int"])
    def test_rejects_invalid_status_on_update(self, api, task, status_value):
        resp = api.request(
            "PUT", f"/api/tasks/{task['id']}",
            json={"title": task["title"], "status": status_value},
        )
        assert resp.status_code in (400, 422), f"status={status_value!r} must be rejected"


@pytest.mark.regress
@allure.feature("tasks/validation")
class TestMalformedRequests:
    def test_invalid_json_body(self, api):
        resp = api.request(
            "POST", "/api/tasks",
            data="{not json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code in (400, 422)

    def test_empty_body(self, api):
        resp = api.request("POST", "/api/tasks", json=None)
        assert resp.status_code in (400, 422)

    def test_wrong_content_type(self, api):
        resp = api.request(
            "POST", "/api/tasks",
            data="title=hello",
            headers={"Content-Type": "text/plain"},
        )
        assert resp.status_code in (400, 422)

    def test_extra_unknown_field_is_ignored(self, api, cleanup):
        resp = api.request(
            "POST", "/api/tasks",
            json={"title": "extra", "hacker_field": "boom"},
        )
        assert resp.status_code == 201, "unknown fields should be ignored, not crash"
        cleanup.register_task(resp.json()["id"])
        assert "hacker_field" not in resp.json()


@pytest.mark.regress
@allure.feature("tasks/validation")
class TestDateValidation:
    @pytest.mark.parametrize("due", ["завтра", "2026-13-40", "01.01.2027", 20261201], ids=["word", "invalid-day", "dots", "int"])
    def test_rejects_invalid_due_date(self, api, due):
        resp = api.create_task("t", due_date=due)
        assert resp.status_code in (400, 422), f"due_date={due!r} must be rejected"


@pytest.mark.regress
@allure.feature("tasks/not-found")
class TestNotFoundAndAccess:
    def test_get_unknown_task_404(self, api, user):
        assert api.get_task(999_999_999).status_code == 404

    @pytest.mark.parametrize("task_id", ["abc", "0", "-5", "1.5"], ids=["text", "zero", "negative", "float"])
    def test_get_invalid_task_id(self, api, task_id):
        assert api.get_task(task_id).status_code in (400, 404, 422), f"id={task_id!r} must not pass through"

    def test_other_users_task_is_403_not_404(self, base_url, task, second_user):
        """Правильный контракт: с чужой задачей отвечаем 403, не светим 404 на существование."""
        other = TaskTrackerClient(base_url)
        other.login_as(second_user["email"], second_user["password"])
        assert other.get_task(task["id"]).status_code == 403

    def test_delete_other_users_task_403(self, base_url, api, task, second_user):
        other = TaskTrackerClient(base_url)
        other.login_as(second_user["email"], second_user["password"])
        assert other.delete_task(task["id"]).status_code == 403
        assert api.get_task(task["id"]).status_code == 200, "чужая задача не должна удалиться"


from api.client import TaskTrackerApi as TaskTrackerClient  # noqa: E402
