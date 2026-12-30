FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Assemble small files first. Copy them into the dependency image in a single layer.
FROM scratch AS release
COPY backend/ /release/backend/
COPY mcp_server/ /release/mcp_server/
COPY scripts/manage_account.py /release/scripts/
COPY alembic.ini /release/
COPY --from=ui /ui/dist/ /release/frontend/dist/

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/* && useradd -m career && mkdir -p /app/storage && chown career:career /app/storage
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY --from=release --chown=career:career /release/ ./
USER career
EXPOSE 3000
CMD ["sh","-c","alembic upgrade head && exec uvicorn backend.app.main:app --host 0.0.0.0 --port \"${PORT:-3000}\" --no-access-log"]
