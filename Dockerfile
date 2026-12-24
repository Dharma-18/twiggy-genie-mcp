FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY dataset dataset
COPY backend/app backend/app
WORKDIR /srv/backend
RUN useradd --no-create-home twiggy
USER twiggy
# Render sets PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
