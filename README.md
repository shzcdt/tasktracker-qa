# TaskTracker QA — автоматизация тестирования REST API с нуля

QA-контур для REST API трекера задач: pytest-фреймворк, контрактные проверки, валидация результатов через SQL, Postman/Newman, Docker Compose, CI на GitHub Actions.

**Что здесь важно:** весь фреймворк построен по слоям — тесты не знают про `requests`, проверки не знают про тесты, контракт живёт в JSON Schema. В `docs/bug-reports.md` — реальные дефекты, найденные этим фреймворком (включая 500-ки на PUT и молча игнорируемый фильтр), с полным жизненным циклом. В `docs/ai-prompts.md` — журнал работы с ИИ-инструментами.

## Архитектура стенда

```text
docker compose up -d --wait
├── api        FastAPI-приложение (тестируемый сервис)  :8000
└── postgres   PostgreSQL 16 (данные сервиса)           :5432

tests (host / CI) ──HTTP──> api ──SQL──> postgres
     └────────────── psycopg2 ────────┘   (валидация результатов)
```

## Структура

```text
app/                      Тестируемый сервис (FastAPI + SQLAlchemy), SQLite/PostgreSQL
qa/
├── api/client.py         API-клиент (тесты не знают про requests)
├── schemas/              JSON Schema ответов — контрактные проверки
├── db/queries.py         Подготовка данных и валидация через SQL
├── tests/
│   ├── conftest.py       Фикстуры: api, user (autouse), cleanup, task, db
│   ├── smoke/            Критический путь (~1 мин, на каждый PR)
│   ├── api/              CRUD, негативы, авторизация, контракт, пагинация, комментарии
│   └── db/               SQL-валидация: персистентность, каскады, bulk-данные (generate_series)
├── pytest.ini            markers: smoke / regress / db
postman/                  Коллекция + тест-скрипты (Newman в CI)
docs/                     Тест-кейсы, баг-репорты, журнал промптов ИИ
.github/workflows/        pr-smoke (PR), nightly-regress (cron + Allure Pages + Newman)
```

## Запуск

### Стенд + полный прогон (Docker)

```bash
docker compose up -d --wait   # api + postgres с healthcheck
cd qa
pip install -r requirements-qa.txt
pytest -m regress             # или: make test из корня
```

### Локально без Docker (SQLite)

```bash
pip install -r app/requirements.txt -r qa/requirements-qa.txt
uvicorn main:app --port 8000 --app-dir app
cd qa && pytest -m "regress or smoke"
```

SQL-тесты (`@pytest.mark.db`) требуют PostgreSQL и скипаются, если он недоступен.

### Postman / Newman

```bash
newman run postman/TaskTracker.postman_collection.json \
  -e postman/local.postman_environment.json --reporters cli,htmlextra
```

## Что покрыто

| Слой | Проверки |
|---|---|
| smoke | health, регистрация/логин/me, жизненный цикл задачи, публикация OpenAPI |
| CRUD | все поля и дефолты, полный жизненный цикл статусов, идемпотентность PUT, unicode/эмодзи, повторный DELETE |
| негативы | пустые/пробельные значения, границы длины (199/200/201), неверные типы и enum'ы, битый JSON, неверный Content-Type, SQL-инъекции и XSS-строки (должны храниться как данные), граничные даты, 404/403 на чужие задачи |
| auth | 401/403 семантика, битый/подменённый/истёкший JWT, дубликат email → 409, невалидные email/пароли |
| контракт | каждый ответ — JSON Schema; ошибки — `{detail}` без stack trace |
| пагинация | страницы без пересечений, границы limit/offset (0, -1, 101, 10^9), фильтры status/priority, валидация sort |
| SQL (CI) | персистентность после 201, каскадное удаление комментариев, уникальность email, bulk 250 задач через `generate_series` |

## ИИ-инструменты

Фреймворк и сервис писались в паре с ИИ-ассистентом — процесс и выученные уроки задокументированы в [docs/ai-prompts.md](docs/ai-prompts.md): структурированные промпты, итеративная доработка, пойманные галлюцинации. Принцип: **сгенерированный код проходит тот же прогон в CI, что и человеческий**.
