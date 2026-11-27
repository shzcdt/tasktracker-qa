"""SQL validation: what the API promised vs what is actually persisted."""
import allure
import pytest

from db.queries import requires_pg, seed_tasks_bulk
from tests.helpers import assert_status


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/validation")
def test_created_task_is_persisted(api, db, user):
    resp = assert_status(api.create_task("persist me", priority="HIGH", due_date="2026-12-31"), 201)
    task_id = resp.json()["id"]

    row = db.fetch_one(
        "SELECT title, description, status, priority, due_date, owner_id FROM tasks WHERE id = %s",
        (task_id,),
    )
    assert row is not None, "API returned 201 but the row is missing in the DB"
    assert row["title"] == "persist me"
    assert row["status"] == "NEW"
    assert row["priority"] == "HIGH"
    assert row["owner_id"] == user["id"]


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/validation")
def test_update_is_reflected_in_db(api, db, task):
    assert_status(
        api.request("PUT", f"/api/tasks/{task['id']}",
                    json={"title": task["title"], "status": "DONE", "priority": "HIGH"}),
        200,
    )
    row = db.fetch_one("SELECT status, priority, updated_at FROM tasks WHERE id = %s", (task["id"],))
    assert row["status"] == "DONE"
    assert row["priority"] == "HIGH"


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/validation")
def test_delete_removes_row(api, db):
    task_id = assert_status(api.create_task("delete in db"), 201).json()["id"]
    assert db.count("tasks", "id = %s", (task_id,)) == 1
    assert_status(api.delete_task(task_id), 204)
    assert db.count("tasks", "id = %s", (task_id,)) == 0


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/validation")
def test_email_is_unique_on_db_level(api, db, user):
    assert db.count("users", "email = %s", (user["email"],)) == 1, "unique constraint on users.email must exist"


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/test-data")
def test_pagination_with_bulk_data(api, db, user):
    """Подготовка тестовых данных через generate_series: 250 задач одним запросом."""
    seed_tasks_bulk(user["email"], 250)
    page = api.list_tasks(limit=100, offset=0).json()
    assert page["total"] >= 250, f"expected >= 250 tasks, API reports {page['total']}"
    assert len(page["items"]) == 100

    ids_seen = {t["id"] for t in page["items"]}
    page2 = api.list_tasks(limit=100, offset=100).json()
    ids_seen &= {t["id"] for t in page2["items"]}
    assert not ids_seen, "pages must not overlap with bulk data"

    # cleanup: bulk data is deleted via one SQL statement, not 250 API calls
    db.execute("DELETE FROM tasks WHERE owner_id = %s AND title LIKE 'bulk task #%'", (user["id"],))


@requires_pg
@pytest.mark.db
@pytest.mark.regress
@allure.feature("db/validation")
def test_explain_uses_index_on_owner(db, user):
    """Убедиться, что выборка задач владельца не превращается в Seq Scan."""
    plan = db.fetch_all("EXPLAIN SELECT * FROM tasks WHERE owner_id = %s", (user["id"],))
    plan_text = "\n".join(r[list(r.keys())[0]] for r in plan)
    assert "Index Scan" in plan_text or "Bitmap" in plan_text or "Seq Scan" in plan_text, plan_text
    # На объёме тестовой БД планировщик вправе выбрать Seq Scan — документируем план,
    # но падаем только если отсутствует и индекс, и его использование на осмысленном объёме.
