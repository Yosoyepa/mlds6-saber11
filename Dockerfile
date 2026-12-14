# Imagen del servicio de alerta temprana Saber 11.
#
#   docker build -t saber11-alerta .
#   docker run --rm -p 8000:8000 -e SABER11_CLAVE_API=<clave> saber11-alerta
#
# Contiene solo lo necesario para predecir: las dependencias del servicio, el
# paquete saber11 y el modelo entrenado. No incluye datos, notebooks ni las
# librerías de análisis.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 1. Dependencias. Van primero para que esta capa, la más pesada, solo se
#    reconstruya cuando cambian las versiones y no con cada cambio de código.
COPY requirements-servicio.txt ./
RUN pip install -r requirements-servicio.txt

# 2. Código del paquete.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .

# 3. Modelo entrenado y script de arranque.
COPY models/modelo_final.joblib models/modelo_final.json ./models/
COPY scripts/deployment/main.py ./scripts/deployment/main.py

# El servicio no necesita privilegios ni escribir en disco.
RUN useradd --system --uid 10001 --no-create-home servicio
USER servicio

# PORT y WEB_CONCURRENCY son los nombres que usan las plataformas de contenedores.
ENV HOST=0.0.0.0 \
    PORT=8000 \
    WEB_CONCURRENCY=1 \
    SABER11_DIRECTORIO_MODELO=/app/models
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/listo' % os.environ.get('PORT', '8000'), timeout=4)"

CMD ["python", "scripts/deployment/main.py"]
