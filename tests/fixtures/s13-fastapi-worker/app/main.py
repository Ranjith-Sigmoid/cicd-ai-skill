import os

import redis
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, text

from app.tasks import send_receipt

DATABASE_URL = os.environ["DATABASE_URL"]
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
APPLICATIONINSIGHTS_CONNECTION_STRING = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")

app = FastAPI(title="orders-api")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
cache = redis.Redis.from_url(REDIS_URL)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    cached = cache.get(f"order:{order_id}")
    if cached:
        return {"id": order_id, "status": cached.decode()}
    with engine.connect() as conn:
        row = conn.execute(text("select status from orders where id = :id"), {"id": order_id}).first()
    if not row:
        raise HTTPException(404, "not found")
    cache.setex(f"order:{order_id}", 60, row.status)
    return {"id": order_id, "status": row.status}


@app.post("/orders/{order_id}/receipt")
def receipt(order_id: int):
    send_receipt.delay(order_id)
    return {"queued": True}
