.PHONY: up down logs test loadtest backup purge

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f app

test:
	python3 -m unittest discover -s tests -v

test-docker:
	docker compose exec -T app python -m unittest discover -s tests -v

loadtest:
	python3 tests/load_test.py --base-url http://127.0.0.1:8020 --slug demo-eskuvo --guests 200

backup:
	./scripts/backup.sh

purge:
	docker compose exec -T app python scripts/purge_expired_events.py
