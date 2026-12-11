"""Selección de características.

Se aplican cuatro técnicas que miran el problema desde ángulos distintos, para
no depender del sesgo de una sola:

==================  ===========  =============================================
Técnica             Tipo         Qué responde
==================  ===========  =============================================
Información mutua   Filtro       ¿Cuánta información aporta cada columna por
                                 sí sola, sin suponer una relación lineal?
Regularización L1   Embebida     ¿Qué columnas conserva un modelo lineal al
                                 que se le cobra por cada coeficiente?
Importancia por     Basada en    ¿Cuánto empeora el modelo final si se le
permutación         el modelo    desordena una variable original?
Ablación por        Envoltura    ¿Cuánto se pierde al quitar un bloque
bloques                          temático completo?
==================  ===========  =============================================

Las dos primeras trabajan sobre las columnas ya transformadas; las dos
últimas, sobre las variables originales, que es la unidad con la que se
decide qué pedirle al usuario en el despliegue.
"""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator, TransformerMixin, clone
from sklearn.feature_selection import mutual_info_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline

from saber11.preprocessing import limpieza as lim

SEMILLA = 42

#: Valor con que se anula cada tipo de variable al excluirla.
_NEUTRO_NUMERICO = 0
_NEUTRO_CATEGORICO = lim.SIN_INFORMACION
_NUMERICAS = {"edad", "fami_num_bienes", "edad_imputada"}


def argumentos_l1() -> Dict[str, object]:
    """Argumentos de ``LogisticRegression`` para penalización L1.

    Desde scikit-learn 1.8 la penalización se indica con ``l1_ratio``; en
    versiones anteriores, con ``penalty``.
    """
    version = tuple(int(parte) for parte in sklearn.__version__.split(".")[:2])
    penalizacion = {"l1_ratio": 1.0} if version >= (1, 8) else {"penalty": "l1"}
    return {**penalizacion, "solver": "liblinear"}


class ExcluirVariables(TransformerMixin, BaseEstimator):
    """Anula las variables excluidas fijándolas en un valor constante.

    Una columna constante no aporta información, así que el modelo se
    comporta como si la variable no existiera. Se prefiere a eliminar la
    columna porque el resto del *pipeline* conserva su estructura, y porque en
    el despliegue las variables excluidas pueden omitirse de la entrada: si no
    vienen, este paso las crea.
    """

    def __init__(self, excluir: Sequence[str] = ()):
        self.excluir = excluir

    def fit(self, X: pd.DataFrame, y=None) -> "ExcluirVariables":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        tabla = X.copy()
        for columna in self.excluir:
            tabla[columna] = _NEUTRO_NUMERICO if columna in _NUMERICAS else _NEUTRO_CATEGORICO
        return tabla


def sin_variables(modelo: Pipeline, excluir: Sequence[str]) -> Pipeline:
    """Copia de un modelo que ignora las variables indicadas."""
    return Pipeline([("excluir", ExcluirVariables(list(excluir))), ("modelo_completo", clone(modelo))])


# --------------------------------------------------------------------------
# 1. Filtro: información mutua
# --------------------------------------------------------------------------
def ranking_por_informacion_mutua(matriz: np.ndarray, y: Sequence[int], nombres: Sequence[str]) -> pd.DataFrame:
    """Información mutua de cada columna transformada con el objetivo.

    A diferencia de una correlación, detecta relaciones no lineales. Las
    columnas con pocos valores distintos se tratan como discretas.
    """
    matriz = np.asarray(matriz, dtype="float64")
    discretas = np.array([np.unique(matriz[:, j]).size <= 10 for j in range(matriz.shape[1])])
    # Las columnas discretas pueden venir estandarizadas (valores no enteros): se
    # reemplazan por el código entero de cada valor, que conserva la misma información.
    matriz = matriz.copy()
    for j in np.flatnonzero(discretas):
        matriz[:, j] = np.unique(matriz[:, j], return_inverse=True)[1]
    informacion = mutual_info_classif(matriz, np.asarray(y), discrete_features=discretas, random_state=SEMILLA)
    tabla = pd.DataFrame({"caracteristica": list(nombres), "informacion_mutua": informacion})
    tabla = tabla.sort_values("informacion_mutua", ascending=False).reset_index(drop=True)
    tabla["posicion"] = np.arange(1, len(tabla) + 1)
    return tabla.set_index("caracteristica")


# --------------------------------------------------------------------------
# 2. Embebida: regularización L1
# --------------------------------------------------------------------------
def camino_l1(matriz: np.ndarray, y: Sequence[int], nombres: Sequence[str], valores_c: Sequence[float]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Columnas que sobreviven a una regresión logística con penalización L1.

    A menor ``C``, mayor penalización y menos columnas con coeficiente
    distinto de cero. La matriz debe venir estandarizada.

    Returns
    -------
    resumen:
        Número de columnas conservadas para cada valor de ``C``.
    coeficientes:
        Coeficiente de cada columna en cada valor de ``C``.
    """
    coeficientes = {}
    for c in valores_c:
        modelo = LogisticRegression(C=c, max_iter=2000, random_state=SEMILLA, **argumentos_l1())
        modelo.fit(matriz, np.asarray(y))
        coeficientes[c] = modelo.coef_.ravel()
    tabla = pd.DataFrame(coeficientes, index=pd.Index(list(nombres), name="caracteristica"))
    resumen = pd.DataFrame({"columnas_conservadas": (tabla != 0).sum(), "columnas_totales": len(tabla)})
    resumen.index.name = "C"
    return resumen, tabla


# --------------------------------------------------------------------------
# 3. Basada en el modelo: importancia por permutación
# --------------------------------------------------------------------------
def importancia_por_permutacion(
    modelo,
    X: pd.DataFrame,
    y: pd.Series,
    particiones: List[Tuple[np.ndarray, np.ndarray]],
    repeticiones: int = 3,
) -> pd.DataFrame:
    """Caída del ROC-AUC al desordenar cada variable original.

    En cada partición se ajusta el modelo con entrenamiento y, sobre
    validación, se baraja una variable a la vez. Como se permuta la variable
    original y no sus columnas derivadas, el resultado incluye todo lo que el
    modelo extrae de ella. Una caída cercana a cero indica que la variable no
    aporta nada que las demás no den ya.
    """
    generador = np.random.default_rng(SEMILLA)
    y_arreglo = np.asarray(y).astype(int)
    caidas: Dict[str, List[float]] = {columna: [] for columna in X.columns}
    for entrenamiento, validacion in particiones:
        ajustado = clone(modelo).fit(X.iloc[entrenamiento], y_arreglo[entrenamiento])
        X_validacion = X.iloc[validacion]
        referencia = roc_auc_score(y_arreglo[validacion], ajustado.predict_proba(X_validacion)[:, 1])
        for columna in X.columns:
            for _ in range(repeticiones):
                barajada = X_validacion.copy()
                barajada[columna] = generador.permutation(barajada[columna].to_numpy())
                auc = roc_auc_score(y_arreglo[validacion], ajustado.predict_proba(barajada)[:, 1])
                caidas[columna].append(referencia - auc)

    tabla = pd.DataFrame(
        {
            "caida_roc_auc": {columna: float(np.mean(valores)) for columna, valores in caidas.items()},
            "desv": {columna: float(np.std(valores, ddof=1)) for columna, valores in caidas.items()},
        }
    )
    tabla.index.name = "variable"
    return tabla.sort_values("caida_roc_auc", ascending=False)


# --------------------------------------------------------------------------
# 4. Envoltura: ablación
# --------------------------------------------------------------------------
def variables_prescindibles(importancia: pd.DataFrame, minimo: float = 0.0005) -> List[str]:
    """Variables cuya permutación no reduce el ROC-AUC más que ``minimo``."""
    return importancia.index[importancia["caida_roc_auc"] < minimo].tolist()
