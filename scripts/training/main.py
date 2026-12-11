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

import pandas as pd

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
from saber11.preprocessing import seleccion as sel  # noqa: E402
from saber11.training import datos as dat  # noqa: E402
from saber11.training.experimentos import Candidato, comparar  # noqa: E402

logger = logging.getLogger("modelamiento")
DIRECTORIO_TABLAS = RAIZ / "docs" / "modeling" / "tablas"

#: Valores de C del camino de regularización L1 (de más a menos penalización).
VALORES_C_L1 = [0.001, 0.003, 0.01, 0.03, 0.1, 1.0]
#: Tamaños de los subconjuntos de variables que se prueban.
TAMANOS_SUBCONJUNTO = [3, 5, 8, 12, 16, 20]


def guardar(tabla: pd.DataFrame, nombre: str, indice: bool = True) -> None:
    tabla.round(4).to_csv(DIRECTORIO_TABLAS / f"{nombre}.csv", index=indice, encoding="utf-8")


def etapa_linea_base(entrenamiento, particiones) -> None:
    """Modelos de referencia básicos y modelo de línea base."""
    candidatos = [
        Candidato("Ingenuo (tasa base)", referencia.modelo_ingenuo()),
        Candidato("Regla: estrato 1 o sin estrato", referencia.ReglaPorEstrato(), umbral=0.5),
        Candidato("Línea base: logística one-hot", catalogo.logistica_base()),
    ]
    tabla, _ = comparar(candidatos, entrenamiento, particiones)
    guardar(tabla, "01_linea_base")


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

    tabla = tabla.reset_index()
    tabla[["familia", "representacion"]] = tabla["modelo"].str.split(" | ", n=1, expand=True, regex=False)
    columnas = ["representacion", "familia", *[c for c in tabla.columns if c not in ("modelo", "familia", "representacion")]]
    guardar(tabla[columnas], "02_caracteristicas", indice=False)


def etapa_seleccion(entrenamiento, particiones) -> None:
    """Cuatro técnicas de selección de características y su efecto en el modelo."""
    X, y = entrenamiento.X, entrenamiento.y
    modelo = catalogo.boosting()

    # 1. Filtro: información mutua de cada columna transformada.
    preprocesador = car.preprocesador_con_ingenieria(escalar=True)
    matriz = preprocesador.fit_transform(X, y)
    nombres = preprocesador.named_steps["columnas"].get_feature_names_out()
    informacion = sel.ranking_por_informacion_mutua(matriz, y, nombres)
    logger.info("Información mutua: %d columnas; primeras: %s", len(informacion), ", ".join(informacion.index[:5]))

    # 2. Embebida: camino de regularización L1.
    resumen_l1, coeficientes = sel.camino_l1(matriz, y, nombres, VALORES_C_L1)
    candidatos = [
        Candidato(f"L1, C={c}", catalogo.logistica(C=c, **sel.argumentos_l1())) for c in VALORES_C_L1
    ]
    validacion_l1, _ = comparar(candidatos, entrenamiento, particiones)
    resumen_l1["roc_auc_media"] = validacion_l1["roc_auc_media"].to_numpy()
    resumen_l1["roc_auc_desv"] = validacion_l1["roc_auc_desv"].to_numpy()
    guardar(resumen_l1, "03_seleccion_l1")

    columnas = informacion.join(coeficientes[0.01].rename("coeficiente_l1_c001"))
    columnas["conservada_l1_c001"] = (columnas["coeficiente_l1_c001"] != 0).astype(int)
    guardar(columnas, "03_seleccion_columnas")

    # 3. Basada en el modelo: importancia por permutación de cada variable original.
    importancia = sel.importancia_por_permutacion(modelo, X, y, particiones)
    guardar(importancia, "03_importancia_permutacion")
    logger.info("Permutación: más importantes: %s", ", ".join(importancia.index[:5]))

    # 4. Envoltura: ablación por bloques y subconjuntos de tamaño creciente.
    candidatos = [Candidato("Todas las variables", modelo)]
    for bloque, variables in car.BLOQUES.items():
        candidatos.append(Candidato(f"Sin el bloque {bloque}", sel.sin_variables(modelo, variables)))
    ablacion, _ = comparar(candidatos, entrenamiento, particiones)
    ablacion["cambio_roc_auc"] = ablacion["roc_auc_media"] - ablacion.loc["Todas las variables", "roc_auc_media"]
    guardar(ablacion, "03_ablacion_bloques")

    orden = importancia.index.tolist()
    prescindibles = sel.variables_prescindibles(importancia)
    candidatos = [
        Candidato(f"{k} variables", sel.sin_variables(modelo, orden[k:])) for k in TAMANOS_SUBCONJUNTO if k < len(orden)
    ]
    candidatos.append(Candidato(f"{len(orden) - len(prescindibles)} variables (sin prescindibles)", sel.sin_variables(modelo, prescindibles)))
    candidatos.append(Candidato(f"{len(orden)} variables (todas)", modelo))
    subconjuntos, _ = comparar(candidatos, entrenamiento, particiones)
    subconjuntos.insert(0, "variables", [*[k for k in TAMANOS_SUBCONJUNTO if k < len(orden)], len(orden) - len(prescindibles), len(orden)])
    guardar(subconjuntos, "03_subconjuntos")
    logger.info("Variables prescindibles (%d): %s", len(prescindibles), ", ".join(prescindibles))


ETAPAS = {
    "linea_base": etapa_linea_base,
    "caracteristicas": etapa_caracteristicas,
    "seleccion": etapa_seleccion,
}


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
