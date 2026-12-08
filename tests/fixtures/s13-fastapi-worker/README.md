# orders-api

FastAPI service with a Celery worker. Postgres + Redis.

Run: `uvicorn app.main:app --port 8000`
Worker: `celery -A app.tasks worker`
Tests: `pytest`
