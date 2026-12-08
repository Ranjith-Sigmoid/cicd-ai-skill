import os

from celery import Celery

celery = Celery("orders", broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"))


@celery.task
def send_receipt(order_id: int):
    print(f"receipt sent for {order_id}")
