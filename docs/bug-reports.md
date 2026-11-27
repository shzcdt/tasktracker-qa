# Баг-репорты — реальные дефекты, найденные автотестами этого фреймворка

Все дефекты ниже найдены во время разработки негативных проверок, оформлены по канону и исправлены (финальный прогон — 85 passed / 7 skipped, db-тесты — в CI). Это демонстрация полного жизненного цикла: found → reported → fixed → regression-тест закрепляет фикс.

---

## BUG-001: PUT /api/tasks/{id} возвращает 500 и не обновляет задачу

- **Severity:** S1 (blocker) — основная операция недоступна
- **Priority:** P1
- **Environment:** Python 3.12, FastAPI, SQLite; проявляется на любом окружении
- **Steps:**
  1. Зарегистрироваться и залогиниться
  2. `POST /api/tasks` с `{"title": "lifecycle"}` → 201
  3. `PUT /api/tasks/{id}` с `{"title": "lifecycle", "status": "IN_PROGRESS"}`
- **Expected:** 200, поле `status` = IN_PROGRESS
- **Actual:** 500 Internal Server Error; в логах `DetachedInstanceError: Instance <Task> is not bound to a Session` при сериализации `updated_at` (серверный `onupdate` генерирует новое значение после commit, а сессия уже закрыта)
- **Root cause:** ORM-инстанс возвращается наружу после закрытия сессии; серверные значения не вычитываются до сериализации ответа
- **Fix:** `s.refresh(task)` внутри сессии перед возвратом
- **Regression test:** `test_full_lifecycle`, `test_update_is_idempotent`, fixture `seeded_tasks`

## BUG-002: Незнакомое значение sort возвращает 500 вместо 400

- **Severity:** S2 (critical) — внутренняя ошибка вместо валидированного отказа
- **Priority:** P2
- **Steps:** `GET /api/tasks?sort=title; DROP TABLE users` (или любое неизвестное значение)
- **Expected:** 400/422 с человекочитаемым `detail`
- **Actual:** 500 Internal Server Error
- **Root cause:** параметр запроса `status` перекрывал импорт `fastapi.status` в скоупе функции — ветка валидации падала с `AttributeError: 'NoneType' object has no attribute 'HTTP_400_BAD_REQUEST'` (классический shadowing, пойман автотестом `test_invalid_sort_value_400`)
- **Fix:** импорт переименован в `status_codes`
- **Lesson:** одно имя — два смысла; автотест на негативное значение sort поймал баг, который ручным тестированием «happy path» не находится

## BUG-003: Фильтр ?status= молча игнорируется

- **Severity:** S2 (critical) — пользователь получает неверные данные без ошибки
- **Priority:** P2
- **Steps:** создать задачи со статусами NEW и DONE → `GET /api/tasks?status=NEW`
- **Expected:** только задачи в статусе NEW
- **Actual:** возвращаются все задачи (параметр объявлен как `status_filter`, query-параметр `status` FastAPI молча отбрасывает)
- **Fix:** `Query(default=None, alias="status")`
- **Regression test:** `test_filter_by_status`, `test_filter_by_priority`
- **Lesson:** «молча игнорируется» — худший вид дефекта API: клиент получает правдоподобный, но неверный ответ. Поэтому фильтры проверяются по факту содержимого, а не по статус-коду

## BUG-004: Пробельный title принимается как валидный

- **Severity:** S3 (minor)
- **Priority:** P3
- **Steps:** `POST /api/tasks` с `{"title": "   "}`
- **Expected:** 400/422 (title фактически пустой)
- **Actual:** 201, в системе появляется «невидимая» задача
- **Fix:** `field_validator` с проверкой `strip()`; аналогичный фикс для комментариев (BUG-005)
- **Regression tests:** `test_rejects_blank_title[whitespace-only]`, `test_rejects_blank_comment[whitespace]`

## BUG-005: Пробельный текст комментария принимается

- **Severity:** S3 (minor)
- **Priority:** P3
- **Steps:** `POST /api/tasks/{id}/comments` с `{"text": "   "}`
- **Expected:** 400/422
- **Actual:** 201
- **Fix / regression:** аналогично BUG-004

---

## Что этот список демонстрирует

1. Негативные тесты находят дефекты, которых не видно на happy path (BUG-002 — shadowing, BUG-003 — молчаливое игнорирование).
2. Каждый фикс закреплён регрессионным тестом — «починил и забыл» здесь невозможно.
3. 500-ки — всегда дефект: API должен отвечать структурированной ошибкой, а не падать.
