.PHONY: test build up down
test:
	uv run --locked pytest -q
build:
	docker compose build
up:
	docker compose up --build -d
down:
	docker compose down
