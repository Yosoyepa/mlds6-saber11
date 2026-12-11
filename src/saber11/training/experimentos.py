"""Comparación de modelos candidatos con validación cruzada agrupada."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from saber11.evaluation.metricas import calcular_metricas
from saber11.evaluation.validacion import ResultadoValidacion, validar
from saber11.training.datos import Particion

logger = logging.getLogger(__name__)


@dataclass
class Candidato:
    """Un modelo que entra a la comparación.

    Attributes
    ----------
    nombre:
        Nombre con que aparece en tablas y figuras.
    modelo:
        Estimador de scikit-learn sin entrenar.
    umbral:
        Umbral fijo de decisión. Solo se usa en las reglas, que no producen
        una probabilidad graduable; en los modelos se deja en ``None`` para
        medir la precisión en el punto donde el *recall* llega a 0,70.
    """

    nombre: str
    modelo: object
    umbral: Optional[float] = None


def evaluar_candidato(candidato: Candidato, datos: Particion, particiones: List[Tuple[np.ndarray, np.ndarray]]) -> ResultadoValidacion:
    """Valida un candidato; con umbral fijo recalcula las métricas en ese umbral."""
    resultado = validar(candidato.modelo, datos.X, datos.y, particiones)
    if candidato.umbral is None:
        return resultado

    y = datos.y.to_numpy()
    filas = []
    for numero, (_, validacion) in enumerate(particiones, start=1):
        metricas = calcular_metricas(y[validacion], resultado.probabilidades[validacion], candidato.umbral)
        filas.append({"particion": numero, "estudiantes": int(len(validacion)), **metricas})
    return ResultadoValidacion(pd.DataFrame(filas).set_index("particion"), resultado.probabilidades)


def comparar(
    candidatos: List[Candidato],
    datos: Particion,
    particiones: List[Tuple[np.ndarray, np.ndarray]],
) -> Tuple[pd.DataFrame, Dict[str, ResultadoValidacion]]:
    """Valida varios candidatos sobre las mismas particiones.

    Returns
    -------
    tabla:
        Una fila por candidato con la media y la desviación estándar de cada
        métrica entre particiones y el tiempo de cómputo.
    resultados:
        Resultado detallado de cada candidato, por nombre.
    """
    filas, resultados = [], {}
    for candidato in candidatos:
        inicio = time.perf_counter()
        resultado = evaluar_candidato(candidato, datos, particiones)
        segundos = time.perf_counter() - inicio
        resultados[candidato.nombre] = resultado
        filas.append({"modelo": candidato.nombre, **resultado.resumen(), "segundos": round(segundos, 1)})
        logger.info(
            "%-34s ROC-AUC %.4f | PR-AUC %.4f | precisión %.3f con recall %.3f | %.0f s",
            candidato.nombre,
            filas[-1]["roc_auc_media"],
            filas[-1]["pr_auc_media"],
            filas[-1]["precision_media"],
            filas[-1]["recall_media"],
            segundos,
        )
    return pd.DataFrame(filas).set_index("modelo"), resultados
