"""Definición de los modelos del proyecto.

Cada función devuelve un estimador de scikit-learn sin entrenar que recibe la
tabla procesada (``saber11.training.datos.COLUMNAS_MODELO``) y hace su propio
preprocesamiento, de modo que el modelo guardado se puede usar directamente
sobre datos nuevos.
"""

from __future__ import annotations

from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from saber11.preprocessing import caracteristicas as car
from saber11.preprocessing.seleccion import ExcluirVariables

SEMILLA = 42

#: Variables que la etapa de selección encontró prescindibles: desordenarlas
#: reduce el ROC-AUC en menos de 0,0005 y el modelo sin ellas rinde igual que
#: con todas (ver ``docs/modeling/tablas/03_importancia_permutacion.csv`` y
#: ``03_subconjuntos.csv``).
VARIABLES_EXCLUIDAS = [
    "cole_caracter",
    "cole_bilingue",
    "estu_nacionalidad",
    "fami_tienelavadora",
    "cole_sede_principal",
    "estu_reside_mcpio_colegio",
    "estu_privado_libertad",
    "edad_imputada",
    "cole_calendario",
]


def _pipeline(caracteristicas, modelo, excluir=()) -> Pipeline:
    pasos = [("caracteristicas", caracteristicas), ("modelo", modelo)]
    if excluir:
        pasos.insert(0, ("seleccion", ExcluirVariables(list(excluir))))
    return Pipeline(pasos)


def logistica_base() -> Pipeline:
    """Línea base: regresión logística sobre variables en *one-hot*.

    Es el primer modelo entrenado. Se eligió por ser simple, rápido e
    interpretable: sus coeficientes dicen cuánto sube o baja el riesgo con
    cada categoría.
    """
    return _pipeline(car.preprocesador_one_hot(), LogisticRegression(C=1.0, max_iter=2000, random_state=SEMILLA))


def logistica(caracteristicas=None, C: float = 1.0, excluir=(), **parametros) -> Pipeline:
    """Regresión logística con regularización sobre la representación dada.

    Por defecto usa la representación con ingeniería de características,
    estandarizada, y penalización L2.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=True)
    modelo = LogisticRegression(C=C, max_iter=3000, random_state=SEMILLA, **parametros)
    return _pipeline(caracteristicas, modelo, excluir)


def arbol(caracteristicas=None, excluir=(), **parametros) -> Pipeline:
    """Árbol de decisión poco profundo.

    Es el modelo no lineal más simple y el más fácil de explicar: sus reglas
    se pueden leer. Sirve para medir cuánto se gana al pasar a ensambles.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=False)
    opciones = {"max_depth": 6, "min_samples_leaf": 100, **parametros}
    return _pipeline(caracteristicas, DecisionTreeClassifier(random_state=SEMILLA, **opciones), excluir)


def bosque(caracteristicas=None, excluir=(), **parametros) -> Pipeline:
    """Bosque aleatorio: promedio de muchos árboles entrenados en paralelo.

    Cada árbol ve una muestra distinta de estudiantes y de variables; al
    promediarlos se reduce la varianza de un árbol solo.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=False)
    opciones = {"n_estimators": 300, "min_samples_leaf": 20, "max_features": "sqrt", "n_jobs": -1, **parametros}
    return _pipeline(caracteristicas, RandomForestClassifier(random_state=SEMILLA, **opciones), excluir)


def boosting(caracteristicas=None, excluir=(), **parametros) -> Pipeline:
    """*Gradient boosting* por histogramas (``HistGradientBoostingClassifier``).

    Construye árboles poco profundos en secuencia, cada uno corrigiendo los
    errores de los anteriores. Capta interacciones entre variables y relaciones
    no lineales sin que haya que declararlas.
    """
    if caracteristicas is None:
        caracteristicas = car.preprocesador_con_ingenieria(escalar=False)
    return _pipeline(caracteristicas, HistGradientBoostingClassifier(random_state=SEMILLA, **parametros), excluir)
