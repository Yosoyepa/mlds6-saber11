"""Definición de los modelos del proyecto.

Cada función devuelve un estimador de scikit-learn sin entrenar que recibe la
tabla procesada (``saber11.training.datos.COLUMNAS_MODELO``) y hace su propio
preprocesamiento, de modo que el modelo guardado se puede usar directamente
sobre datos nuevos.
"""

from __future__ import annotations

from typing import Optional

from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from saber11.preprocessing import caracteristicas as car

SEMILLA = 42


def _pipeline(caracteristicas, modelo) -> Pipeline:
    return Pipeline([("caracteristicas", caracteristicas), ("modelo", modelo)])


def logistica_base() -> Pipeline:
    """Línea base: regresión logística sobre variables en *one-hot*.

    Es el primer modelo entrenado. Se eligió por ser simple, rápido e
    interpretable: sus coeficientes dicen cuánto sube o baja el riesgo con
    cada categoría.
    """
    return _pipeline(car.preprocesador_one_hot(), LogisticRegression(C=1.0, max_iter=2000, random_state=SEMILLA))


def logistica(caracteristicas=None, C: float = 1.0, **parametros) -> Pipeline:
    """Regresión logística con regularización L2 sobre la representación dada.

    Por defecto usa la representación con ingeniería de características,
    estandarizada.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=True)
    return _pipeline(caracteristicas, LogisticRegression(C=C, max_iter=3000, random_state=SEMILLA, **parametros))


def boosting(caracteristicas=None, **parametros) -> Pipeline:
    """*Gradient boosting* por histogramas (``HistGradientBoostingClassifier``).

    Construye árboles poco profundos en secuencia, cada uno corrigiendo los
    errores de los anteriores. Capta interacciones entre variables y relaciones
    no lineales sin que haya que declararlas.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=False)
    return _pipeline(caracteristicas, HistGradientBoostingClassifier(random_state=SEMILLA, **parametros))
