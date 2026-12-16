FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    CELEBI_FIRESTORE_PROJECT=celebi-517922 \
    CELEBI_FIRESTORE_DATABASE="(default)"

WORKDIR /app

COPY mobile_web/requirements.txt ./mobile_web/requirements.txt
RUN pip install --no-cache-dir -r mobile_web/requirements.txt

COPY base_datos.py Celebi.ic[o] Celebi.pn[g] ./
COPY mobile_web/ ./mobile_web/

RUN useradd --create-home --shell /bin/bash appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

CMD ["sh", "-c", "uvicorn mobile_web.server:app --host 0.0.0.0 --port ${PORT:-8080}"]
