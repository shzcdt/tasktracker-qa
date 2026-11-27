.PHONY: up down test smoke regress report

up:            ## поднять стенд (api + postgres) и дождаться готовности
	docker compose up -d --wait

down:          ## остановить стенд
	docker compose down -v

test: up       ## полный регресс на поднятых контейнерах
	cd qa && pytest -m regress
	$(MAKE) down

smoke: up      ## быстрый смоук
	cd qa && pytest -m smoke
	$(MAKE) down

report:        ## локальный Allure-отчёт из результатов последнего прогона
	cd qa && allure serve allure-results 2>/dev/null || allure generate allure-results -o allure-report --clean
