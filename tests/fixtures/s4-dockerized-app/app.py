import os
from flask import Flask
import redis
app = Flask(__name__)
cache = redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379"))
@app.route("/")
def index():
    return "hello"
