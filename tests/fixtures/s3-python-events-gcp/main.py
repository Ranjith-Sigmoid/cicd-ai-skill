import os
import functions_framework
from google.cloud import storage

BUCKET = os.environ.get("OUTPUT_BUCKET")

@functions_framework.cloud_event
def on_upload(cloud_event):
    data = cloud_event.data
    storage.Client().bucket(BUCKET).blob(data["name"] + ".done").upload_from_string("ok")
