"""Validación cruzada agrupada por colegio.

Los estudiantes de un mismo colegio se parecen entre sí (correlación
intraclase de 0,21 en el análisis exploratorio). Si quedaran repartidos entre
entrenamiento y validación, el modelo se evaluaría con colegios que ya conoce
y el resultado sería optimista. Por eso cada colegio va completo a una sola
partición, y además se conserva la proporción de la clase positiva.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import StratifiedGroupKFold

from saber11.evaluation.metricas import calcular_metricas

N_PARTICIONES = 5
SEMILLA = 42

#: Métricas que se resumen entre particiones.
METRICAS_RESUMEN = ["roc_auc", "pr_auc", "brier", "precision", "recall", "f1"]


@dataclass
class ResultadoValidacion:
    """Resultado de validar un modelo.

    Attributes
    ----------
    por_particion:
        Una fila por partición con sus métricas.
    probabilidades:
        Probabilidad estimada para cada fila cuando esa fila estaba en
        validación (predicciones fuera de muestra), en el orden de entrada.
    """

    por_particion: pd.DataFrame
    probabilidades: np.ndarray

    def resumen(self) -> Dict[str, float]:
        """Media y desviación estándar de cada métrica entre particiones."""
        salida: Dict[str, float] = {}
        for metrica in METRICAS_RESUMEN:
            salida[f"{metrica}_media"] = float(self.por_particion[metrica].mean())
            salida[f"{metrica}_desv"] = float(self.por_particion[metrica].std(ddof=1))
        return salida


def crear_particiones(
    y: Sequence[int],
    grupos: Sequence[str],
    n_particiones: int = N_PARTICIONES,
    semilla: int = SEMILLA,
) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Índices de entrenamiento y validación de cada partición.

    Se devuelven como lista para que todos los modelos se comparen sobre
    exactamente las mismas particiones.
    """
    divisor = StratifiedGroupKFold(n_splits=n_particiones, shuffle=True, random_state=semilla)
    marcador = np.zeros(len(y))
    return list(divisor.split(marcador, np.asarray(y), np.asarray(grupos)))


def validar(modelo, X: pd.DataFrame, y: pd.Series, particiones: List[Tuple[np.ndarray, np.ndarray]]) -> ResultadoValidacion:
    """Entrena y evalúa un modelo en cada partición.

    En cada partición se ajusta una copia nueva del modelo (incluido todo su
    preprocesamiento) con los datos de entrenamiento y se evalúa con los de
    validación. La precisión, el *recall* y el F1 se calculan en el punto de
    la curva donde el *recall* llega a 0,70, de modo que la precisión de los
    distintos modelos sea comparable.
    """
    y_arreglo = np.asarray(y).astype(int)
    probabilidades = np.full(len(y_arreglo), np.nan)
    filas = []
    for numero, (entrenamiento, validacion) in enumerate(particiones, start=1):
        copia = clone(modelo)
        copia.fit(X.iloc[entrenamiento], y_arreglo[entrenamiento])
        probabilidades[validacion] = copia.predict_proba(X.iloc[validacion])[:, 1]
        metricas = calcular_metricas(y_arreglo[validacion], probabilidades[validacion])
        filas.append({"particion": numero, "estudiantes": int(len(validacion)), **metricas})
    return ResultadoValidacion(pd.DataFrame(filas).set_index("particion"), probabilidades)
