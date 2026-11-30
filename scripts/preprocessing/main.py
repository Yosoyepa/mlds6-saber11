"""Preprocesamiento de los datos del proyecto.

Lee los datos crudos (descargándolos si hace falta), aplica la limpieza, el
manejo de valores faltantes y las transformaciones, y guarda la tabla procesada
en ``data/processed`` junto con un informe de lo que hizo cada paso.

Uso (desde la raíz del repositorio)::

    python scripts/preprocessing/main.py
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

try:
    from saber11.database import carga
    from saber11.preprocessing import guardar_procesado, preprocesar, ruta_procesada
    from saber11.preprocessing.limpieza import FRACCION_PRUEBA, UMBRAL_BAJO_DESEMPENO
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))
    from saber11.database import carga
    from saber11.preprocessing import guardar_procesado, preprocesar, ruta_procesada
    from saber11.preprocessing.limpieza import FRACCION_PRUEBA, UMBRAL_BAJO_DESEMPENO

logger = logging.getLogger("preprocesamiento")


def leer_argumentos() -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description="Preprocesa los resultados Saber 11 del proyecto.")
    analizador.add_argument("--periodo", default=carga.PERIODO_POR_DEFECTO, help="Periodo del examen (por defecto: %(default)s).")
    analizador.add_argument(
        "--digitos",
        default=",".join(carga.DIGITOS_POR_DEFECTO),
        help="Dígitos terminales que definen la muestra, o 'todos' (por defecto: %(default)s).",
    )
    analizador.add_argument(
        "--umbral",
        type=float,
        default=UMBRAL_BAJO_DESEMPENO,
        help="Puntaje global por debajo del cual hay bajo desempeño (por defecto: %(default)s).",
    )
    analizador.add_argument(
        "--fraccion-prueba",
        type=float,
        default=FRACCION_PRUEBA,
        help="Proporción de colegios en la partición de prueba (por defecto: %(default)s).",
    )
    analizador.add_argument("--directorio-crudo", default=str(RAIZ / "data" / "raw"), help="Carpeta de los datos crudos.")
    analizador.add_argument(
        "--directorio-procesado", default=str(RAIZ / "data" / "processed"), help="Carpeta de los datos procesados."
    )
    return analizador.parse_args()


def main() -> int:
    argumentos = leer_argumentos()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")

    digitos = None if argumentos.digitos.strip().lower() == "todos" else argumentos.digitos.split(",")
    crudos = carga.obtener_saber11(argumentos.directorio_crudo, argumentos.periodo, digitos)
    logger.info("Datos de entrada: %d filas y %d columnas.", *crudos.shape)

    resultado = preprocesar(crudos, umbral=argumentos.umbral, fraccion_prueba=argumentos.fraccion_prueba)

    ruta_cruda = carga.ruta_por_defecto(argumentos.directorio_crudo, argumentos.periodo, digitos)
    ruta = guardar_procesado(
        resultado.datos, ruta_procesada(ruta_cruda, argumentos.directorio_procesado), resultado.informe
    )
    logger.info("Tabla procesada guardada en %s: %d filas y %d columnas.", ruta, *resultado.datos.shape)

    print()
    print("INFORME DEL PREPROCESAMIENTO")
    print(json.dumps(resultado.informe, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
