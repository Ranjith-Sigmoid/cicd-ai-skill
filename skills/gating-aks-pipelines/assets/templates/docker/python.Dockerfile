# Python web service (FastAPI/Flask/Django). __START_CMD__ must come from the
# repo (Procfile, README, existing scripts, entry module) - ask if not found.
ARG PYTHON_VERSION=__PYTHON_VERSION__

FROM python:${PYTHON_VERSION}-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt ./
RUN pip install -r requirements.txt

FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH"
WORKDIR /app
RUN groupadd -g 10001 app && useradd -u 10001 -g app -s /usr/sbin/nologin -M app
COPY --from=build /opt/venv /opt/venv
COPY --chown=10001:10001 . .
USER 10001
EXPOSE __PORT__
CMD __START_CMD_JSON_ARRAY__
