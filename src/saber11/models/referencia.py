"""Modelos de referencia básicos.

Son el piso contra el que se mide cualquier modelo entrenado:

* ``modelo_ingenuo``: no usa ninguna variable; asigna a todos la tasa base.
  Equivale a repartir el apoyo al azar.
* ``ReglaPorEstrato``: la práctica simple descrita en el marco de proyecto,
  priorizar a los estudiantes de estrato 1 o sin estrato.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.dummy import DummyClassifier


def modelo_ingenuo() -> DummyClassifier:
    """Clasificador que predice siempre la proporción de positivos de entrenamiento."""
    return DummyClassifier(strategy="prior")


class ReglaPorEstrato(ClassifierMixin, BaseEstimator):
    """Marca como en riesgo a los estudiantes de ciertos estratos.

    No aprende nada de los datos: es una regla fija. Implementa la interfaz
    de scikit-learn para evaluarse igual que los demás modelos.

    Parameters
    ----------
    columna:
        Variable con el estrato de la vivienda.
    categorias:
        Estratos que la regla considera en riesgo.
    """

    def __init__(self, columna: str = "fami_estratovivienda", categorias: Sequence[str] = ("Estrato 1", "Sin Estrato")):
        self.columna = columna
        self.categorias = categorias

    def fit(self, X: pd.DataFrame, y=None) -> "ReglaPorEstrato":
        self.classes_ = np.array([0, 1])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return X[self.columna].isin(list(self.categorias)).to_numpy().astype(int)

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        riesgo = self.predict(X).astype("float64")
        return np.column_stack([1.0 - riesgo, riesgo])
