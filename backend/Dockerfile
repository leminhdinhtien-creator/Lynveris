# Build from the repository root so the API can include the published URL model.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
COPY backend/requirements.lock ./
RUN pip install -r requirements.lock && useradd --create-home --uid 10001 lynveris

FROM base AS browser
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
# Playwright's Node driver needs libatomic even to install the browser.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && python -m playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

FROM base AS migrate
COPY backend/alembic.ini ./
COPY backend/lynveris/ ./lynveris/
COPY backend/migrations/ ./migrations/
USER lynveris

FROM browser AS api
COPY backend/lynveris/ ./lynveris/
COPY artifacts/model-url-v2/manifest.json artifacts/model-url-v2/model.joblib ./artifacts/model-url-v2/
ENV LYNVERIS_MODEL_V2_DIRECTORY=/app/artifacts/model-url-v2 \
    XDG_CACHE_HOME=/tmp/.cache XDG_CONFIG_HOME=/tmp/.config
USER lynveris
RUN python -c "from lynveris.model_v2 import UrlModelV2; m = UrlModelV2('artifacts/model-url-v2'); assert m.ready, m.reason"
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "lynveris.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
