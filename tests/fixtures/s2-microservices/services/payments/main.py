import os
import uvicorn
from fastapi import FastAPI
app = FastAPI()
DB = os.environ["PAYMENTS_DB_URL"]
STRIPE_API_KEY = os.getenv("STRIPE_API_KEY")
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8082)
