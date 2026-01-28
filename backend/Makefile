PYTHON := python3

.PHONY: install run lint format dev-up dev-down

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	uvicorn main:app --reload --host 0.0.0.0 --port 8000

lint:
	ruff check app

format:
	black app

dev-up:
	docker compose -f docker-compose.yml up -d db ollama

dev-down:
	docker compose -f docker-compose.yml down
