"""Modelos de referencia con los que se compara el modelo final."""

from __future__ import annotations

from typing import Dict, Tuple

from saber11.evaluation.metricas import umbral_para_recall
from saber11.evaluation.validacion import validar
from saber11.models import catalogo, referencia

INGENUO = "Ingenuo (tasa base)"
REGLA = "Regla: estrato 1 o sin estrato"
LINEA_BASE = "Línea base: logística one-hot"


def ajustar_referencias(entrenamiento, particiones) -> Dict[str, Tuple[object, float]]:
    """Entrena los modelos de referencia y fija el umbral de cada uno.

    La línea base recibe el mismo trato que el modelo final: su umbral se
    fija con sus predicciones fuera de muestra para alcanzar el mismo *recall*.

    Returns
    -------
    dict
        Nombre del modelo → (modelo ajustado, umbral de decisión).
    """
    ingenuo = referencia.modelo_ingenuo().fit(entrenamiento.X, entrenamiento.y)
    regla = referencia.ReglaPorEstrato().fit(entrenamiento.X, entrenamiento.y)

    base = catalogo.logistica_base()
    fuera_de_muestra = validar(base, entrenamiento.X, entrenamiento.y, particiones).probabilidades
    umbral = umbral_para_recall(entrenamiento.y, fuera_de_muestra)
    base.fit(entrenamiento.X, entrenamiento.y)
    return {INGENUO: (ingenuo, 0.0), REGLA: (regla, 0.5), LINEA_BASE: (base, umbral)}
