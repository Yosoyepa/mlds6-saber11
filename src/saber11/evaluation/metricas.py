"""Métricas de evaluación de los modelos de clasificación.

El proyecto evalúa cada modelo de dos maneras:

* **Sin umbral**, para comparar modelos entre sí: ROC-AUC, PR-AUC y Brier.
* **Con umbral**, para medir el uso real: el modelo marca como "en riesgo" a
  quienes superan un umbral de probabilidad. El umbral se elige para alcanzar
  el *recall* que exige el marco de proyecto (0,70) y se reporta la precisión
  que se obtiene a cambio.
"""

from __future__ import annotations

from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix, roc_auc_score

#: *Recall* mínimo de la clase de bajo desempeño exigido en el marco de proyecto.
RECALL_OBJETIVO = 0.70


def umbral_para_recall(y: Sequence[int], probabilidad: Sequence[float], recall_objetivo: float = RECALL_OBJETIVO) -> float:
    """Mayor umbral de probabilidad con el que se alcanza el *recall* pedido.

    Marcar como positivos a quienes tienen probabilidad mayor o igual al
    umbral devuelto recupera, como mínimo, la fracción ``recall_objetivo`` de
    los casos positivos.
    """
    if not 0 < recall_objetivo <= 1:
        raise ValueError("El recall objetivo debe estar en el intervalo (0, 1].")
    y = np.asarray(y)
    positivos = np.sort(np.asarray(probabilidad, dtype="float64")[y == 1])
    if positivos.size == 0:
        raise ValueError("No hay casos positivos para fijar el umbral.")
    necesarios = int(np.ceil(recall_objetivo * positivos.size))
    return float(positivos[positivos.size - necesarios])


def calcular_metricas(y: Sequence[int], probabilidad: Sequence[float], umbral: Optional[float] = None) -> Dict[str, float]:
    """Métricas de un conjunto de predicciones.

    Parameters
    ----------
    y:
        Clase real (1 = bajo desempeño).
    probabilidad:
        Probabilidad estimada de la clase 1.
    umbral:
        Probabilidad a partir de la cual se marca al estudiante como en
        riesgo. Si es ``None`` se usa el que alcanza ``RECALL_OBJETIVO`` en
        estos mismos datos; en ese caso la precisión resultante describe un
        punto de la curva de precisión y *recall*, no un umbral de operación.

    Returns
    -------
    dict
        ``roc_auc``, ``pr_auc``, ``brier``, ``umbral``, ``recall``,
        ``precision``, ``f1``, ``especificidad``, ``tasa_alertas`` (fracción
        de estudiantes marcados) y ``elevacion`` (precisión sobre tasa base).
    """
    y = np.asarray(y).astype(int)
    probabilidad = np.asarray(probabilidad, dtype="float64")
    if umbral is None:
        umbral = umbral_para_recall(y, probabilidad)

    prediccion = (probabilidad >= umbral).astype(int)
    vn, fp, fn, vp = confusion_matrix(y, prediccion, labels=[0, 1]).ravel()
    recall = vp / (vp + fn) if vp + fn else 0.0
    precision = vp / (vp + fp) if vp + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    tasa_base = y.mean()

    una_sola_clase = np.unique(y).size < 2
    return {
        "roc_auc": float("nan") if una_sola_clase else float(roc_auc_score(y, probabilidad)),
        "pr_auc": float("nan") if una_sola_clase else float(average_precision_score(y, probabilidad)),
        "brier": float(brier_score_loss(y, probabilidad)),
        "umbral": float(umbral),
        "recall": float(recall),
        "precision": float(precision),
        "f1": float(f1),
        "especificidad": float(vn / (vn + fp)) if vn + fp else 0.0,
        "tasa_alertas": float(prediccion.mean()),
        "elevacion": float(precision / tasa_base) if tasa_base else 0.0,
    }


def matriz_de_confusion(y: Sequence[int], probabilidad: Sequence[float], umbral: float) -> pd.DataFrame:
    """Matriz de confusión con nombres legibles (filas: real; columnas: predicho)."""
    prediccion = (np.asarray(probabilidad, dtype="float64") >= umbral).astype(int)
    matriz = confusion_matrix(np.asarray(y).astype(int), prediccion, labels=[0, 1])
    return pd.DataFrame(
        matriz,
        index=pd.Index(["Real: resto", "Real: bajo desempeño"], name="clase_real"),
        columns=["Predicho: resto", "Predicho: bajo desempeño"],
    )


def metricas_por_subgrupo(
    datos: pd.DataFrame,
    y: Sequence[int],
    probabilidad: Sequence[float],
    umbral: float,
    columnas: Sequence[str],
    minimo: int = 100,
) -> pd.DataFrame:
    """Métricas del modelo dentro de cada categoría de las variables dadas.

    Sirve para revisar la equidad: un mismo umbral puede dar un *recall* muy
    distinto en distintos grupos de población. Se omiten las categorías con
    menos de ``minimo`` estudiantes.
    """
    y = np.asarray(y).astype(int)
    probabilidad = np.asarray(probabilidad, dtype="float64")
    filas = []
    for columna in columnas:
        valores = datos[columna].to_numpy()
        for categoria in pd.unique(valores):
            mascara = valores == categoria
            if mascara.sum() < minimo:
                continue
            metricas = calcular_metricas(y[mascara], probabilidad[mascara], umbral)
            filas.append(
                {
                    "variable": columna,
                    "categoria": categoria,
                    "estudiantes": int(mascara.sum()),
                    "tasa_real": float(y[mascara].mean()),
                    **{clave: metricas[clave] for clave in ["roc_auc", "recall", "precision", "tasa_alertas"]},
                }
            )
    return pd.DataFrame(filas).set_index(["variable", "categoria"])


def comparar_umbrales_por_grupo(
    grupo_ajuste: Sequence[str],
    y_ajuste: Sequence[int],
    probabilidad_ajuste: Sequence[float],
    grupo: Sequence[str],
    y: Sequence[int],
    probabilidad: Sequence[float],
    umbral_unico: float,
    recall_objetivo: float = RECALL_OBJETIVO,
) -> pd.DataFrame:
    """Compara un umbral único con un umbral distinto para cada grupo.

    Los umbrales por grupo se fijan, con los datos de ajuste, para que cada
    grupo alcance por separado el *recall* objetivo; después ambos esquemas se
    evalúan sobre los datos de evaluación. Sirve para cuantificar qué se gana
    y qué se pierde al igualar el *recall* entre grupos.
    """
    grupo_ajuste, y_ajuste = np.asarray(grupo_ajuste), np.asarray(y_ajuste).astype(int)
    probabilidad_ajuste = np.asarray(probabilidad_ajuste, dtype="float64")
    grupo, y = np.asarray(grupo), np.asarray(y).astype(int)
    probabilidad = np.asarray(probabilidad, dtype="float64")

    umbrales = {
        categoria: umbral_para_recall(y_ajuste[grupo_ajuste == categoria], probabilidad_ajuste[grupo_ajuste == categoria], recall_objetivo)
        for categoria in pd.unique(grupo_ajuste)
    }
    umbral_por_fila = np.array([umbrales[categoria] for categoria in grupo])
    esquemas = {"Umbral único": np.full(len(y), umbral_unico), "Umbral por grupo": umbral_por_fila}

    filas = []
    for esquema, umbral in esquemas.items():
        marcados = probabilidad >= umbral
        for categoria in [*umbrales, "Total"]:
            mascara = np.ones(len(y), dtype=bool) if categoria == "Total" else grupo == categoria
            positivos = (y == 1) & mascara
            filas.append(
                {
                    "esquema": esquema,
                    "grupo": categoria,
                    "umbral": float("nan") if categoria == "Total" and esquema != "Umbral único" else float(umbral[mascara][0]),
                    "estudiantes": int(mascara.sum()),
                    "recall": float((marcados & positivos).sum() / positivos.sum()),
                    "precision": float((marcados & positivos).sum() / (marcados & mascara).sum()),
                    "tasa_alertas": float((marcados & mascara).sum() / mascara.sum()),
                }
            )
    return pd.DataFrame(filas).set_index(["esquema", "grupo"])


def tabla_de_calibracion(y: Sequence[int], probabilidad: Sequence[float], grupos: int = 10) -> pd.DataFrame:
    """Probabilidad media estimada frente a tasa observada, por deciles de riesgo."""
    tabla = pd.DataFrame({"y": np.asarray(y).astype(int), "p": np.asarray(probabilidad, dtype="float64")})
    tabla["grupo"] = pd.qcut(tabla["p"].rank(method="first"), q=grupos, labels=False) + 1
    resumen = tabla.groupby("grupo").agg(estudiantes=("y", "size"), probabilidad_media=("p", "mean"), tasa_observada=("y", "mean"))
    resumen.index.name = "decil_de_riesgo"
    return resumen
