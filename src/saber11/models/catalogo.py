"""Definición de los modelos del proyecto.

Cada función devuelve un estimador de scikit-learn sin entrenar que recibe la
tabla procesada (``saber11.training.datos.COLUMNAS_MODELO``) y hace su propio
preprocesamiento.
"""

from __future__ import annotations

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from saber11.preprocessing import caracteristicas as car

SEMILLA = 42


def logistica_base() -> Pipeline:
    """Línea base: regresión logística sobre variables en *one-hot*.

    Es el primer modelo entrenado. Se eligió por ser simple, rápido e
    interpretable: sus coeficientes dicen cuánto sube o baja el riesgo con
    cada categoría.
    """
    return Pipeline(
        [
            ("caracteristicas", car.preprocesador_one_hot()),
            ("modelo", LogisticRegression(C=1.0, max_iter=2000, random_state=SEMILLA)),
        ]
    )
