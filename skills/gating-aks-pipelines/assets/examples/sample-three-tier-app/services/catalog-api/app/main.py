import os
from fastapi import FastAPI

DATABASE_URL = os.getenv("DATABASE_URL")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "info")

app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/products")
def products():
    return []
