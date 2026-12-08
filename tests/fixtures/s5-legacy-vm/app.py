import os, subprocess
from flask import Flask
from apscheduler.schedulers.background import BackgroundScheduler
app = Flask(__name__)
def convert(path):
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", path], check=True)
sched = BackgroundScheduler(); sched.add_job(lambda: None, "cron", hour=2); sched.start()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
