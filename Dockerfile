FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /srv
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home genie
COPY backend/app backend/app
COPY data/twiggy_genie_v1 data/twiggy_genie_v1
COPY --from=web /web/dist frontend/dist
ENV PYTHONDONTWRITEBYTECODE=1 LLM_PROVIDER=deterministic
USER genie
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}"]
