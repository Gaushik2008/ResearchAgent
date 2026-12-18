FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core && rm -rf /var/lib/apt/lists/* && useradd --create-home research
COPY apps/api/ ./
COPY README.md ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir . && pip check
USER research
EXPOSE 8000
CMD ["sh","-ec","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
