FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY engines/data-engine ./engines/data-engine
COPY data-sources/afad ./data-sources/afad
COPY backend/api ./backend/api
COPY database/migrations ./database/migrations
COPY scripts/render-start.sh ./scripts/render-start.sh

RUN python -m pip install --upgrade pip \
    && python -m pip install ./engines/data-engine ./data-sources/afad ./backend/api \
    && useradd --create-home --uid 10001 anka

USER 10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/ready' % os.getenv('PORT', '8000'), timeout=3)" || exit 1

CMD ["uvicorn", "anka_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
