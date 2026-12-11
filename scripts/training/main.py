"""Modelamiento del proyecto.

Ejecuta las etapas del modelamiento sobre la partición de entrenamiento, con
validación cruzada agrupada por colegio, y guarda las tablas de resultados en
``docs/modeling/tablas``. La partición de prueba no se toca aquí: se reserva
para ``scripts/evaluation/main.py``.

Uso (desde la raíz del repositorio)::

    python scripts/training/main.py                  # todas las etapas
    python scripts/training/main.py --etapa linea_base
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.evaluation.validacion import crear_particiones  # noqa: E402
from saber11.models import catalogo, referencia  # noqa: E402
from saber11.preprocessing import caracteristicas as car  # noqa: E402
from saber11.preprocessing import limpieza as lim  # noqa: E402
from saber11.training import datos as dat  # noqa: E402
from saber11.training.experimentos import Candidato, comparar  # noqa: E402

logger = logging.getLogger("modelamiento")
DIRECTORIO_TABLAS = RAIZ / "docs" / "modeling" / "tablas"


def etapa_linea_base(entrenamiento, particiones) -> None:
    """Modelos de referencia básicos y modelo de línea base."""
    candidatos = [
        Candidato("Ingenuo (tasa base)", referencia.modelo_ingenuo()),
        Candidato("Regla: estrato 1 o sin estrato", referencia.ReglaPorEstrato(), umbral=0.5),
        Candidato("Línea base: logística one-hot", catalogo.logistica_base()),
    ]
    tabla, _ = comparar(candidatos, entrenamiento, particiones)
    tabla.round(4).to_csv(DIRECTORIO_TABLAS / "01_linea_base.csv", encoding="utf-8")


def etapa_caracteristicas(entrenamiento, particiones) -> None:
    """Efecto de cada técnica de extracción de características.

    Cada representación se prueba con dos familias de modelos, porque una
    transformación puede ayudar a un modelo lineal y ser indiferente para
    uno de árboles.
    """
    representaciones = {
        "One-hot (línea base)": lambda escalar: car.preprocesador_one_hot(),
        "Ordinal y derivadas, sin geografía": lambda escalar: car.preprocesador_con_ingenieria(geografia="ninguna", escalar=escalar),
        "Ordinal y derivadas, departamento one-hot": lambda escalar: car.preprocesador_con_ingenieria(geografia="one_hot", escalar=escalar),
        "Ordinal y derivadas, tasa objetivo": lambda escalar: car.preprocesador_con_ingenieria(geografia="tasa", escalar=escalar),
        "Componentes del hogar (5), tasa objetivo": lambda escalar: car.preprocesador_con_ingenieria(hogar="componentes", componentes_hogar=5, escalar=escalar),
        "Componentes del hogar (10), tasa objetivo": lambda escalar: car.preprocesador_con_ingenieria(hogar="componentes", componentes_hogar=10, escalar=escalar),
    }
    candidatos = []
    for nombre, construir in representaciones.items():
        candidatos.append(Candidato(f"Logística | {nombre}", catalogo.logistica(construir(True))))
        candidatos.append(Candidato(f"Boosting | {nombre}", catalogo.boosting(construir(False))))
    tabla, _ = comparar(candidatos, entrenamiento, particiones)

    tabla = tabla.round(4).reset_index()
    tabla[["familia", "representacion"]] = tabla["modelo"].str.split(" | ", n=1, expand=True, regex=False)
    columnas = ["representacion", "familia", *[c for c in tabla.columns if c not in ("modelo", "familia", "representacion")]]
    tabla[columnas].to_csv(DIRECTORIO_TABLAS / "02_caracteristicas.csv", index=False, encoding="utf-8")


ETAPAS = {"linea_base": etapa_linea_base, "caracteristicas": etapa_caracteristicas}


def main() -> int:
    analizador = argparse.ArgumentParser(description="Ejecuta las etapas del modelamiento.")
    analizador.add_argument("--etapa", choices=["todas", *ETAPAS], default="todas", help="Etapa a ejecutar.")
    argumentos = analizador.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")

    DIRECTORIO_TABLAS.mkdir(parents=True, exist_ok=True)
    tabla = dat.cargar_tabla(RAIZ / "data" / "raw", RAIZ / "data" / "processed")
    entrenamiento = dat.separar(tabla, lim.ENTRENAMIENTO)
    particiones = crear_particiones(entrenamiento.y, entrenamiento.grupos)
    logger.info("Entrenamiento: %d estudiantes, %d colegios, %d particiones.", len(entrenamiento), entrenamiento.grupos.nunique(), len(particiones))

    for nombre in ETAPAS if argumentos.etapa == "todas" else [argumentos.etapa]:
        logger.info("=== Etapa: %s ===", nombre)
        ETAPAS[nombre](entrenamiento, particiones)
    return 0


if __name__ == "__main__":
    sys.exit(main())
