"""Modelamiento del proyecto.

Ejecuta las etapas del modelamiento sobre la partición de entrenamiento, con
validación cruzada agrupada por colegio, y guarda las tablas de resultados en
``docs/modeling/tablas``. La partición de prueba no se toca aquí: se reserva
para ``scripts/evaluation/main.py``.

Etapas, en orden:

==================  ==========================================================
``linea_base``      Referencias básicas y modelo de línea base.
``caracteristicas`` Efecto de cada técnica de extracción de características.
``seleccion``       Cuatro técnicas de selección de características.
``modelos``         Comparación de familias de modelos y de pesos de clase.
``ajuste``          Búsqueda de hiperparámetros de cada familia.
``final``           Comparación de los modelos ajustados, elección y
                    entrenamiento del modelo final (``models/``).
==================  ==========================================================

Uso (desde la raíz del repositorio)::

    python scripts/training/main.py                  # todas las etapas
    python scripts/training/main.py --etapa ajuste   # una sola
    python scripts/training/main.py --mlflow         # además registra en MLflow
"""

from __future__ import annotations

import argparse
import json
import logging
import os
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
from saber11.training import ajuste as aju  # noqa: E402
from saber11.training import datos as dat  # noqa: E402
from saber11.training.experimentos import Candidato, comparar  # noqa: E402
from saber11.training.final import entrenar_modelo_final, guardar_modelo  # noqa: E402
from saber11.training.registro import Registro  # noqa: E402

logger = logging.getLogger("modelamiento")
DIRECTORIO_TABLAS = RAIZ / "docs" / "modeling" / "tablas"
DIRECTORIO_MODELOS = RAIZ / "models"
RUTA_PARAMETROS = DIRECTORIO_TABLAS / "05_mejores_parametros.json"

#: Valores de C del camino de regularización L1 (de más a menos penalización).
VALORES_C_L1 = [0.001, 0.003, 0.01, 0.03, 0.1, 1.0]
#: Tamaños de los subconjuntos de variables que se prueban.
TAMANOS_SUBCONJUNTO = [3, 5, 8, 12, 16, 20]
#: Combinaciones de la búsqueda aleatoria del gradient boosting.
COMBINACIONES_BOOSTING = 30

EXCLUIR = catalogo.VARIABLES_EXCLUIDAS
#: Familias de modelos: nombre para mostrar y función que las construye.
FAMILIAS = {
    "logistica": ("Regresión logística", catalogo.logistica),
    "arbol": ("Árbol de decisión", catalogo.arbol),
    "bosque": ("Bosque aleatorio", catalogo.bosque),
    "boosting": ("Gradient boosting", catalogo.boosting),
}


def guardar(tabla: pd.DataFrame, nombre: str, indice: bool = True) -> None:
    tabla.round(4).to_csv(DIRECTORIO_TABLAS / f"{nombre}.csv", index=indice, encoding="utf-8")


def referencias() -> list:
    """Modelos de referencia que acompañan todas las comparaciones."""
    return [
        Candidato("Ingenuo (tasa base)", referencia.modelo_ingenuo()),
        Candidato("Regla: estrato 1 o sin estrato", referencia.ReglaPorEstrato(), umbral=0.5),
        Candidato("Línea base: logística one-hot", catalogo.logistica_base()),
    ]


# --------------------------------------------------------------------------
# Etapas
# --------------------------------------------------------------------------
def etapa_linea_base(entrenamiento, particiones, registro) -> None:
    """Modelos de referencia básicos y modelo de línea base."""
    tabla, _ = comparar(referencias(), entrenamiento, particiones)
    guardar(tabla, "01_linea_base")
    registro.tabla("linea_base", tabla)


def etapa_caracteristicas(entrenamiento, particiones, registro) -> None:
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
    registro.tabla("caracteristicas", tabla)

    tabla = tabla.reset_index()
    tabla[["familia", "representacion"]] = tabla["modelo"].str.split(" | ", n=1, expand=True, regex=False)
    columnas = ["representacion", "familia", *[c for c in tabla.columns if c not in ("modelo", "familia", "representacion")]]
    guardar(tabla[columnas], "02_caracteristicas", indice=False)


def etapa_seleccion(entrenamiento, particiones, registro) -> None:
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
    candidatos = [Candidato(f"L1, C={c}", catalogo.logistica(C=c, **sel.argumentos_l1())) for c in VALORES_C_L1]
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
    tamanos = [k for k in TAMANOS_SUBCONJUNTO if k < len(orden)]
    candidatos = [Candidato(f"{k} variables", sel.sin_variables(modelo, orden[k:])) for k in tamanos]
    candidatos.append(Candidato(f"{len(orden) - len(prescindibles)} variables (sin prescindibles)", sel.sin_variables(modelo, prescindibles)))
    candidatos.append(Candidato(f"{len(orden)} variables (todas)", modelo))
    subconjuntos, _ = comparar(candidatos, entrenamiento, particiones)
    subconjuntos.insert(0, "variables", [*tamanos, len(orden) - len(prescindibles), len(orden)])
    guardar(subconjuntos, "03_subconjuntos")
    registro.tabla("seleccion", subconjuntos)

    logger.info("Variables prescindibles (%d): %s", len(prescindibles), ", ".join(prescindibles))
    if set(prescindibles) != set(EXCLUIR):
        logger.warning(
            "Las variables prescindibles no coinciden con catalogo.VARIABLES_EXCLUIDAS; revise si hay que actualizarla."
        )


def etapa_modelos(entrenamiento, particiones, registro) -> None:
    """Familias de modelos con hiperparámetros por defecto y efecto de los pesos de clase.

    Todas usan la representación con ingeniería y las variables seleccionadas.
    """
    candidatos = referencias() + [Candidato(nombre, construir(excluir=EXCLUIR)) for nombre, construir in FAMILIAS.values()]
    tabla, _ = comparar(candidatos, entrenamiento, particiones)
    guardar(tabla, "04_comparacion_modelos")
    registro.tabla("modelos", tabla)

    # ¿Conviene compensar el desbalance de 3 a 1 con pesos de clase?
    candidatos = [
        Candidato("Regresión logística, sin pesos", catalogo.logistica(excluir=EXCLUIR)),
        Candidato("Regresión logística, pesos balanceados", catalogo.logistica(excluir=EXCLUIR, class_weight="balanced")),
        Candidato("Gradient boosting, sin pesos", catalogo.boosting(excluir=EXCLUIR)),
        Candidato("Gradient boosting, pesos balanceados", catalogo.boosting(excluir=EXCLUIR, class_weight="balanced")),
    ]
    pesos, _ = comparar(candidatos, entrenamiento, particiones)
    guardar(pesos, "04_pesos_de_clase")
    registro.tabla("pesos_de_clase", pesos)


def etapa_ajuste(entrenamiento, particiones, registro) -> None:
    """Búsqueda de hiperparámetros de cada familia."""
    mejores = {}
    for clave, (nombre, construir) in FAMILIAS.items():
        modelo = construir(excluir=EXCLUIR)
        if clave == "boosting":
            tabla = aju.buscar_al_azar(modelo, aju.DISTRIBUCIONES_BOOSTING, entrenamiento, particiones, COMBINACIONES_BOOSTING)
        else:
            # El bosque ya usa todos los núcleos por dentro; los demás se paralelizan por combinación.
            procesos = 1 if clave == "bosque" else -1
            tabla = aju.buscar_en_rejilla(modelo, aju.REJILLAS[clave], entrenamiento, particiones, procesos)
        guardar(tabla, f"05_ajuste_{clave}", indice=False)
        mejores[clave] = aju.mejores_parametros(tabla)
        logger.info("%-20s mejor ROC-AUC %.4f con %s", nombre, tabla.loc[0, "roc_auc_media"], mejores[clave])
    RUTA_PARAMETROS.write_text(json.dumps(mejores, ensure_ascii=False, indent=2), encoding="utf-8")


def etapa_final(entrenamiento, particiones, registro) -> None:
    """Compara los modelos ajustados, elige el mejor y lo entrena con todo el entrenamiento."""
    if not RUTA_PARAMETROS.exists():
        raise FileNotFoundError("Falta el resultado del ajuste; ejecute primero la etapa 'ajuste'.")
    mejores = json.loads(RUTA_PARAMETROS.read_text(encoding="utf-8"))

    modelos = {nombre: construir(excluir=EXCLUIR, **mejores[clave]) for clave, (nombre, construir) in FAMILIAS.items()}
    candidatos = referencias() + [Candidato(nombre, modelo) for nombre, modelo in modelos.items()]
    tabla, _ = comparar(candidatos, entrenamiento, particiones)
    guardar(tabla, "06_modelos_ajustados")
    registro.tabla("modelos_ajustados", tabla, {nombre: mejores[clave] for clave, (nombre, _) in FAMILIAS.items()})

    # Criterio de elección: mayor ROC-AUC medio en validación cruzada.
    elegido = tabla.loc[list(modelos), "roc_auc_media"].idxmax()
    clave = next(clave for clave, (nombre, _) in FAMILIAS.items() if nombre == elegido)
    logger.info("Modelo elegido: %s (ROC-AUC %.4f).", elegido, tabla.loc[elegido, "roc_auc_media"])

    descripcion = {
        "nombre": elegido,
        "familia": clave,
        "hiperparametros": mejores[clave],
        "variables_excluidas": EXCLUIR,
        "objetivo": lim.OBJETIVO,
        "umbral_bajo_desempeno": lim.UMBRAL_BAJO_DESEMPENO,
    }
    final = entrenar_modelo_final(modelos[elegido], entrenamiento, particiones, descripcion)
    ruta = guardar_modelo(final, DIRECTORIO_MODELOS)
    logger.info("Modelo final guardado en %s. Umbral de operación: %.4f.", ruta, final.umbral)
    registro.modelo(elegido, final.ficha["validacion_cruzada"], mejores[clave], [ruta, ruta.with_suffix(".json")])


ETAPAS = {
    "linea_base": etapa_linea_base,
    "caracteristicas": etapa_caracteristicas,
    "seleccion": etapa_seleccion,
    "modelos": etapa_modelos,
    "ajuste": etapa_ajuste,
    "final": etapa_final,
}


def main() -> int:
    analizador = argparse.ArgumentParser(description="Ejecuta las etapas del modelamiento.")
    analizador.add_argument("--etapa", choices=["todas", *ETAPAS], default="todas", help="Etapa a ejecutar.")
    analizador.add_argument("--mlflow", action="store_true", help="Registra además los experimentos en MLflow.")
    argumentos = analizador.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")

    DIRECTORIO_TABLAS.mkdir(parents=True, exist_ok=True)
    registro = Registro(argumentos.mlflow, RAIZ / "mlflow.db")
    os.chdir(RAIZ)  # MLflow guarda sus artefactos en la carpeta de trabajo
    tabla = dat.cargar_tabla(RAIZ / "data" / "raw", RAIZ / "data" / "processed")
    entrenamiento = dat.separar(tabla, lim.ENTRENAMIENTO)
    particiones = crear_particiones(entrenamiento.y, entrenamiento.grupos)
    logger.info("Entrenamiento: %d estudiantes, %d colegios, %d particiones.", len(entrenamiento), entrenamiento.grupos.nunique(), len(particiones))

    for nombre in ETAPAS if argumentos.etapa == "todas" else [argumentos.etapa]:
        logger.info("=== Etapa: %s ===", nombre)
        ETAPAS[nombre](entrenamiento, particiones, registro)
    return 0


if __name__ == "__main__":
    sys.exit(main())
