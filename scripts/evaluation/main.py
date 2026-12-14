"""Evaluación del modelo final sobre la partición de prueba.

Es el único punto del proyecto donde se usa la partición de prueba: 10.713
estudiantes de 1.833 colegios que no intervinieron en ninguna decisión de
modelamiento. Carga el modelo guardado por ``scripts/training/main.py``, lo
compara con los modelos de referencia y escribe las tablas y figuras del
reporte del modelo final en ``docs/modeling``.

Uso (desde la raíz del repositorio)::

    python scripts/evaluation/main.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # se dibuja a archivo: no requiere entorno gráfico

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.eda.reporte import NOMBRES  # noqa: E402
from saber11.evaluation import metricas as met  # noqa: E402
from saber11.evaluation import prueba  # noqa: E402
from saber11.evaluation.referencias import LINEA_BASE, REGLA, ajustar_referencias  # noqa: E402
from saber11.evaluation.validacion import crear_particiones, validar  # noqa: E402
from saber11.preprocessing import limpieza as lim  # noqa: E402
from saber11.training import datos as dat  # noqa: E402
from saber11.training.final import NOMBRE_MODELO, cargar_modelo  # noqa: E402
from saber11.visualization import graficos, graficos_modelos  # noqa: E402

logger = logging.getLogger("evaluacion")
DIRECTORIO_TABLAS = RAIZ / "docs" / "modeling" / "tablas"
DIRECTORIO_FIGURAS = RAIZ / "docs" / "modeling" / "figuras"
DIRECTORIO_MODELOS = RAIZ / "models"

#: Variables con las que se revisa la equidad del modelo.
SUBGRUPOS = ["estu_genero", "cole_area_ubicacion", "cole_naturaleza", "cole_jornada"]
NOMBRES_VARIABLES = {**NOMBRES, "cole_cod_mcpio_ubicacion": "Municipio del colegio", "edad_imputada": "Edad imputada"}
#: Metas del marco de proyecto.
META_ROC_AUC, META_RECALL, META_PRECISION, META_BRECHA, META_MILISEGUNDOS = 0.75, 0.70, 0.40, 0.10, 1000


def guardar(tabla: pd.DataFrame, nombre: str, indice: bool = True) -> None:
    tabla.round(4).to_csv(DIRECTORIO_TABLAS / f"{nombre}.csv", index=indice, encoding="utf-8")


def evaluar_referencias(entrenamiento, prueba_, particiones) -> dict:
    """Probabilidades en prueba y umbral de cada modelo de referencia."""
    referencias = ajustar_referencias(entrenamiento, particiones)
    return {nombre: (modelo.predict_proba(prueba_.X)[:, 1], umbral) for nombre, (modelo, umbral) in referencias.items()}


def tabla_de_criterios(metricas: dict, referencias: pd.DataFrame, subgrupos: pd.DataFrame, milisegundos: float) -> pd.DataFrame:
    """Contrasta los resultados en prueba con los criterios de éxito del marco de proyecto.

    Los criterios y sus metas son los de ``docs/business_understanding/project_charter.md``.
    Dos de ellos no se pueden medir aquí y se remiten a donde se comprueban: la
    reproducibilidad (un clon limpio) y el tiempo de respuesta del servicio
    (la prueba de carga de la fase de despliegue).
    """
    regla, base = referencias.loc[REGLA], referencias.loc[LINEA_BASE]
    brechas = subgrupos.groupby(level="variable")["recall"].agg(lambda valores: valores.max() - valores.min())
    brechas = brechas.loc[["estu_genero", "cole_area_ubicacion", "cole_naturaleza"]]

    def supera(otro) -> list:
        return [bool(metricas["recall"] > otro["recall"]), bool(metricas["precision"] > otro["precision"])]

    comparaciones = supera(regla) + supera(base)
    valor = "Sí" if all(comparaciones) else "Parcial" if any(comparaciones) else "No"

    def si_o_no(cumple: bool) -> str:
        return "Sí" if cumple else "No"

    filas = [
        ("Capacidad de discriminación", f"ROC-AUC >= {META_ROC_AUC}", f"{metricas['roc_auc']:.3f}", si_o_no(metricas["roc_auc"] >= META_ROC_AUC)),
        ("Cobertura de los estudiantes en riesgo", f"Recall >= {META_RECALL}", f"{metricas['recall']:.3f}", si_o_no(metricas["recall"] >= META_RECALL)),
        ("Eficiencia de la focalización", f"Precisión >= {META_PRECISION}", f"{metricas['precision']:.3f}", si_o_no(metricas["precision"] >= META_PRECISION)),
        (
            "Valor frente a la práctica actual",
            "Supera a la regla por estrato y a la línea base en recall y precisión",
            f"Recall y precisión: modelo {metricas['recall']:.3f} y {metricas['precision']:.3f}; "
            f"regla {regla['recall']:.3f} y {regla['precision']:.3f}; línea base {base['recall']:.3f} y {base['precision']:.3f}",
            valor,
        ),
        (
            "Equidad",
            f"Brecha de recall por sexo, zona y sector reportada; si supera {META_BRECHA}, se revisa el umbral",
            "; ".join(f"{brecha:.3f}" for brecha in brechas),
            "Sí: reportada y umbral revisado (07_umbral_por_zona)",
        ),
        ("Reproducibilidad", "Cada etapa corre con un comando y sin credenciales", "Se comprueba en un clon limpio, no en este script", "Ver README"),
        (
            "Despliegue",
            f"Respuesta del servicio en menos de {META_MILISEGUNDOS / 1000:.0f} segundo",
            f"El modelo solo tarda {milisegundos:.0f} ms por estudiante; el servicio se mide en la prueba de carga",
            "Ver docs/deployment",
        ),
    ]
    return pd.DataFrame(filas, columns=["criterio", "meta", "resultado", "cumple"]).set_index("criterio")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    if not (DIRECTORIO_MODELOS / NOMBRE_MODELO).exists():
        logger.error("No existe el modelo final. Ejecute primero: python scripts/training/main.py")
        return 1
    DIRECTORIO_TABLAS.mkdir(parents=True, exist_ok=True)
    graficos.aplicar_estilo()

    tabla = dat.cargar_tabla(RAIZ / "data" / "raw", RAIZ / "data" / "processed")
    entrenamiento = dat.separar(tabla, lim.ENTRENAMIENTO)
    prueba_ = dat.separar(tabla, lim.PRUEBA)
    particiones = crear_particiones(entrenamiento.y, entrenamiento.grupos)
    final = cargar_modelo(DIRECTORIO_MODELOS)
    nombre = f"Modelo final: {final.ficha['nombre']}"
    logger.info("%s | umbral %.4f | prueba: %d estudiantes, %d colegios.", nombre, final.umbral, len(prueba_), prueba_.grupos.nunique())

    # 1. Métricas en prueba del modelo final y de las referencias.
    probabilidad = final.probabilidad(prueba_.X)
    metricas = met.calcular_metricas(prueba_.y, probabilidad, final.umbral)
    referencias = evaluar_referencias(entrenamiento, prueba_, particiones)
    filas = {modelo: met.calcular_metricas(prueba_.y, p, umbral) for modelo, (p, umbral) in referencias.items()}
    filas[nombre] = metricas
    comparacion = pd.DataFrame.from_dict(filas, orient="index")
    comparacion.index.name = "modelo"
    # Precisión de cada modelo en el punto de su curva donde el recall es exactamente 0,70:
    # compara los modelos a igual cobertura, sin depender del umbral de cada uno.
    con_probabilidad = {**{modelo: p for modelo, (p, _) in referencias.items()}, nombre: probabilidad}
    comparacion["precision_con_recall_070"] = [
        met.calcular_metricas(prueba_.y, con_probabilidad[modelo])["precision"] if np.unique(con_probabilidad[modelo]).size > 2 else np.nan
        for modelo in comparacion.index
    ]
    guardar(comparacion, "07_prueba_modelos")
    logger.info("Prueba: ROC-AUC %.4f | PR-AUC %.4f | recall %.3f | precisión %.3f", metricas["roc_auc"], metricas["pr_auc"], metricas["recall"], metricas["precision"])

    # 2. Incertidumbre, errores, calibración y ganancias.
    guardar(prueba.intervalos_por_bootstrap(prueba_.y, probabilidad, prueba_.grupos, final.umbral), "07_prueba_intervalos")
    guardar(met.matriz_de_confusion(prueba_.y, probabilidad, final.umbral), "07_matriz_de_confusion")
    calibracion = met.tabla_de_calibracion(prueba_.y, probabilidad)
    guardar(calibracion, "07_calibracion")
    guardar(prueba.tabla_de_ganancias(prueba_.y, probabilidad), "07_ganancias")

    # 3. Equidad: métricas por subgrupo con el mismo umbral.
    subgrupos = met.metricas_por_subgrupo(prueba_.X, prueba_.y, probabilidad, final.umbral, SUBGRUPOS)
    guardar(subgrupos, "07_subgrupos")

    # La brecha de recall entre zonas se revisa comparando el umbral único con umbrales por zona,
    # fijados con las predicciones fuera de muestra de entrenamiento.
    fuera_de_muestra = validar(final.modelo, entrenamiento.X, entrenamiento.y, particiones).probabilidades
    por_zona = met.comparar_umbrales_por_grupo(
        entrenamiento.X["cole_area_ubicacion"], entrenamiento.y, fuera_de_muestra,
        prueba_.X["cole_area_ubicacion"], prueba_.y, probabilidad, final.umbral,
    )
    guardar(por_zona, "07_umbral_por_zona")

    # 4. Criterios de éxito del marco de proyecto.
    tiempo = prueba.tiempo_de_respuesta(final.modelo, prueba_.X)
    criterios = tabla_de_criterios(metricas, comparacion, subgrupos, tiempo["mediana_ms"])
    guardar(criterios, "07_criterios_de_exito")
    logger.info("Criterios del marco: %s.", "; ".join(f"{criterio}: {cumple}" for criterio, cumple in criterios["cumple"].items()))

    # 5. Figuras del reporte.
    modelos_ajustados = pd.read_csv(DIRECTORIO_TABLAS / "06_modelos_ajustados.csv", index_col="modelo")
    importancia = pd.read_csv(DIRECTORIO_TABLAS / "03_importancia_permutacion.csv", index_col="variable")
    subconjuntos = pd.read_csv(DIRECTORIO_TABLAS / "03_subconjuntos.csv", index_col="modelo")
    regla = filas[REGLA]
    seleccionadas = len(importancia) - len(final.ficha["variables_excluidas"])
    subgrupos_figura = subgrupos.rename(index=NOMBRES_VARIABLES, level="variable")

    figuras = {
        "01_comparacion_modelos": graficos_modelos.comparacion_de_modelos(
            modelos_ajustados.drop(index="Ingenuo (tasa base)"),
            final.ficha["nombre"],
            "Comparación de los modelos en validación cruzada",
            meta=META_ROC_AUC,
        ),
        "02_importancia_de_variables": graficos_modelos.importancia_de_variables(
            importancia, NOMBRES_VARIABLES, final.ficha["variables_excluidas"]
        ),
        "03_subconjuntos_de_variables": graficos_modelos.curva_de_subconjuntos(subconjuntos, seleccionadas),
        "04_curvas_roc_y_pr": graficos_modelos.curvas_roc_y_pr(
            prueba_.y,
            {nombre: probabilidad, LINEA_BASE: referencias[LINEA_BASE][0]},
            punto=(REGLA, 1 - regla["especificidad"], regla["recall"], regla["precision"]),
            umbral=final.umbral,
        ),
        "05_precision_y_recall_por_umbral": graficos_modelos.precision_y_recall_por_umbral(
            entrenamiento.y, fuera_de_muestra, final.umbral
        ),
        "06_calibracion": graficos_modelos.grafico_de_calibracion(calibracion),
        "07_recall_por_subgrupo": graficos_modelos.metrica_por_subgrupo(
            subgrupos_figura,
            "recall",
            metricas["recall"],
            "Recall del modelo en cada subgrupo",
            "Estudiantes con bajo desempeño que el modelo detecta (%)",
            f"Global {graficos.numero(metricas['recall'] * 100)} %",
        ),
    }
    for archivo, figura in figuras.items():
        graficos.guardar(figura, DIRECTORIO_FIGURAS / f"{archivo}.png")

    resumen = {
        "modelo": final.ficha["nombre"],
        "umbral": final.umbral,
        "estudiantes_prueba": int(len(prueba_)),
        "colegios_prueba": int(prueba_.grupos.nunique()),
        "tasa_base_prueba": round(float(prueba_.y.mean()), 4),
        "metricas_prueba": {clave: round(valor, 4) for clave, valor in metricas.items()},
        "tiempo_de_respuesta": {clave: round(valor, 2) for clave, valor in tiempo.items()},
    }
    (DIRECTORIO_TABLAS / "07_resumen_prueba.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Tablas en %s y figuras en %s.", DIRECTORIO_TABLAS, DIRECTORIO_FIGURAS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
