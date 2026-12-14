"""Arranca el servicio web del modelo de alerta temprana.

Uso (desde la raíz del repositorio)::

    python scripts/deployment/main.py                 # http://127.0.0.1:8000/docs
    python scripts/deployment/main.py --port 8080 --workers 2

El servicio se configura con variables de entorno (ver
``docs/deployment/deploymentdoc.md``). ``PORT`` y ``WEB_CONCURRENCY`` son los
nombres que usan las plataformas de contenedores para el puerto y el número de
procesos; las opciones de la línea de comandos tienen prioridad.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [str(RAIZ / "src"), os.environ.get("PYTHONPATH")]))

APLICACION = "saber11.deployment.servicio:crear_aplicacion"


def leer_argumentos() -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"), help="Interfaz de red (0.0.0.0 dentro de un contenedor).")
    analizador.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")), help="Puerto del servicio.")
    analizador.add_argument(
        "--workers", type=int, default=int(os.environ.get("WEB_CONCURRENCY", "1")), help="Procesos que atienden solicitudes."
    )
    return analizador.parse_args()


def main() -> None:
    import uvicorn

    argumentos = leer_argumentos()
    if "SABER11_DIRECTORIO_MODELO" not in os.environ:
        os.environ["SABER11_DIRECTORIO_MODELO"] = str(RAIZ / "models")
    uvicorn.run(APLICACION, factory=True, host=argumentos.host, port=argumentos.port, workers=argumentos.workers, log_level="info")


if __name__ == "__main__":
    main()
