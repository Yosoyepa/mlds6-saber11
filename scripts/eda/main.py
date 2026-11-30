"""Análisis exploratorio de datos del proyecto.

Calcula las estadísticas descriptivas y dibuja las visualizaciones del reporte
de datos (``docs/data/data_summary.md``). Guarda las figuras en
``docs/data/figuras``, las tablas en ``docs/data/tablas`` y un resumen con las
cifras principales en ``docs/data/tablas/resumen.json``.

Si los datos crudos o procesados no existen, los genera antes de analizar.

Uso (desde la raíz del repositorio)::

    python scripts/eda/main.py
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # se dibuja a archivo: no requiere entorno gráfico

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.database import carga  # noqa: E402
from saber11.eda import reporte  # noqa: E402
from saber11.preprocessing import cargar_procesado, guardar_procesado, preprocesar, ruta_procesada  # noqa: E402
from saber11.visualization import graficos  # noqa: E402

logger = logging.getLogger("eda")


def leer_argumentos() -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description="Genera las tablas y figuras del análisis exploratorio.")
    analizador.add_argument("--directorio-crudo", default=str(RAIZ / "data" / "raw"), help="Carpeta de los datos crudos.")
    analizador.add_argument(
        "--directorio-procesado", default=str(RAIZ / "data" / "processed"), help="Carpeta de los datos procesados."
    )
    analizador.add_argument(
        "--directorio-salida", default=str(RAIZ / "docs" / "data"), help="Carpeta donde se escriben figuras y tablas."
    )
    return analizador.parse_args()


def cargar_datos(directorio_crudo: str, directorio_procesado: str):
    """Devuelve los datos cargados, los procesados y las filas del archivo crudo."""
    crudos = carga.obtener_saber11(directorio_crudo)
    ruta_cruda = carga.ruta_por_defecto(directorio_crudo)
    filas_archivo = len(carga.leer_crudo(ruta_cruda))

    ruta = ruta_procesada(ruta_cruda, directorio_procesado)
    if not ruta.exists():
        logger.info("No existe la tabla procesada; se genera.")
        resultado = preprocesar(crudos)
        guardar_procesado(resultado.datos, ruta, resultado.informe)
    return crudos, cargar_procesado(ruta), filas_archivo


def ejecutar_secciones(crudos, procesados, filas_archivo: int) -> dict:
    """Ejecuta todas las secciones del análisis, en el orden del reporte."""
    return {
        "general": reporte.seccion_general(crudos, procesados),
        "calidad": reporte.seccion_calidad(crudos, filas_archivo),
        "objetivo": reporte.seccion_objetivo(crudos, procesados),
        "variables": reporte.seccion_variables(procesados),
        "ranking": reporte.seccion_ranking(procesados),
        "relaciones": reporte.seccion_relaciones(procesados),
    }


def guardar_resultados(secciones: dict, directorio_salida: Path) -> None:
    """Escribe figuras (PNG), tablas (CSV) y el resumen (JSON)."""
    directorio_figuras = directorio_salida / "figuras"
    directorio_tablas = directorio_salida / "tablas"
    directorio_tablas.mkdir(parents=True, exist_ok=True)

    resumen = {}
    for nombre, seccion in secciones.items():
        resumen[nombre] = seccion.resumen
        for archivo, figura in seccion.figuras.items():
            graficos.guardar(figura, directorio_figuras / f"{archivo}.png")
        for archivo, tabla in seccion.tablas.items():
            tabla.to_csv(directorio_tablas / f"{archivo}.csv", encoding="utf-8")
        logger.info("Sección '%s': %d figuras y %d tablas.", nombre, len(seccion.figuras), len(seccion.tablas))

    (directorio_tablas / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> int:
    argumentos = leer_argumentos()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    graficos.aplicar_estilo()

    crudos, procesados, filas_archivo = cargar_datos(argumentos.directorio_crudo, argumentos.directorio_procesado)
    logger.info("Datos cargados: %d x %d. Datos procesados: %d x %d.", *crudos.shape, *procesados.shape)

    secciones = ejecutar_secciones(crudos, procesados, filas_archivo)
    guardar_resultados(secciones, Path(argumentos.directorio_salida))
    logger.info("Resultados guardados en %s.", argumentos.directorio_salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
