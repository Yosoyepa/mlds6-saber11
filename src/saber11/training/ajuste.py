"""Ajuste de hiperparámetros con validación cruzada agrupada.

Todas las búsquedas usan las mismas particiones por colegio que el resto del
modelamiento y optimizan el ROC-AUC, la métrica con la que se comparan los
modelos. La partición de prueba no interviene.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.stats import loguniform, randint, uniform
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV

from saber11.training.datos import Particion

SEMILLA = 42
METRICAS = {"roc_auc": "roc_auc", "pr_auc": "average_precision"}

#: Rejillas pequeñas para los modelos con pocos hiperparámetros relevantes.
REJILLAS: Dict[str, Dict[str, list]] = {
    "logistica": {"modelo__C": [0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0]},
    "arbol": {"modelo__max_depth": [4, 6, 8, 10, 12], "modelo__min_samples_leaf": [50, 100, 200, 400]},
    "bosque": {"modelo__min_samples_leaf": [5, 10, 20, 40], "modelo__max_features": ["sqrt", 0.3, 0.5]},
}

#: Distribuciones de la búsqueda aleatoria del *gradient boosting*.
DISTRIBUCIONES_BOOSTING = {
    "modelo__learning_rate": loguniform(0.02, 0.2),
    "modelo__max_iter": randint(100, 601),
    "modelo__max_leaf_nodes": [7, 15, 31, 63],
    "modelo__min_samples_leaf": [20, 50, 100, 200],
    "modelo__l2_regularization": loguniform(1e-3, 10),
    "modelo__max_features": uniform(0.4, 0.6),
}


def _tabla_de_resultados(busqueda) -> pd.DataFrame:
    """Resultados de una búsqueda, ordenados de mejor a peor ROC-AUC."""
    resultados = pd.DataFrame(busqueda.cv_results_)
    parametros = pd.DataFrame(list(resultados["params"])).rename(columns=lambda nombre: nombre.replace("modelo__", ""))
    tabla = pd.concat(
        [
            parametros,
            resultados[["mean_test_roc_auc", "std_test_roc_auc", "mean_test_pr_auc", "mean_fit_time"]].rename(
                columns={
                    "mean_test_roc_auc": "roc_auc_media",
                    "std_test_roc_auc": "roc_auc_desv",
                    "mean_test_pr_auc": "pr_auc_media",
                    "mean_fit_time": "segundos_por_ajuste",
                }
            ),
        ],
        axis=1,
    )
    return tabla.sort_values("roc_auc_media", ascending=False).reset_index(drop=True)


def _valor_nativo(valor):
    """Convierte un valor de pandas o numpy a su tipo nativo de Python.

    Los enteros que pandas haya promovido a decimal (8.0) vuelven a ser
    enteros, porque scikit-learn exige ese tipo en parámetros como
    ``max_depth``.
    """
    if isinstance(valor, np.generic):
        valor = valor.item()
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    return valor


def mejores_parametros(tabla: pd.DataFrame) -> Dict[str, object]:
    """Hiperparámetros de la mejor combinación (primera fila), con tipos nativos."""
    resultados = ("roc_auc_media", "roc_auc_desv", "pr_auc_media", "segundos_por_ajuste")
    return {columna: _valor_nativo(tabla[columna].iloc[0]) for columna in tabla.columns if columna not in resultados}


def buscar_en_rejilla(
    modelo,
    rejilla: Dict[str, list],
    datos: Particion,
    particiones: List[Tuple[np.ndarray, np.ndarray]],
    procesos: int = 1,
) -> pd.DataFrame:
    """Prueba todas las combinaciones de una rejilla."""
    busqueda = GridSearchCV(modelo, rejilla, scoring=METRICAS, refit=False, cv=particiones, n_jobs=procesos)
    busqueda.fit(datos.X, datos.y)
    return _tabla_de_resultados(busqueda)


def buscar_al_azar(
    modelo,
    distribuciones: Dict[str, object],
    datos: Particion,
    particiones: List[Tuple[np.ndarray, np.ndarray]],
    combinaciones: int = 30,
    procesos: int = 1,
) -> pd.DataFrame:
    """Prueba combinaciones tomadas al azar de las distribuciones dadas.

    Con seis hiperparámetros, una rejilla completa sería demasiado grande; la
    búsqueda aleatoria explora el espacio con un presupuesto fijo.
    """
    busqueda = RandomizedSearchCV(
        modelo,
        distribuciones,
        n_iter=combinaciones,
        scoring=METRICAS,
        refit=False,
        cv=particiones,
        random_state=SEMILLA,
        n_jobs=procesos,
    )
    busqueda.fit(datos.X, datos.y)
    return _tabla_de_resultados(busqueda)
