"""Extracción de características: de la tabla procesada a la matriz del modelo.

Cada función devuelve un transformador de scikit-learn que se ajusta dentro
del *pipeline* del modelo, de modo que en la validación cruzada solo aprende
de los datos de entrenamiento de cada partición.

Hay dos representaciones:

* ``preprocesador_one_hot``: una columna por categoría, sin conocimiento del
  problema. Es la entrada de la línea base.
* ``preprocesador_con_ingenieria``: aplica lo aprendido en el análisis
  exploratorio. Combina cuatro técnicas de extracción:

  1. **Codificación ordinal** de las variables con orden natural (estrato,
     educación de los padres, tamaño del hogar), con indicadores aparte para
     las respuestas que no expresan un nivel.
  2. **Variables derivadas** que resumen varias respuestas: educación máxima
     de los padres, hacinamiento, preguntas sin responder y extraedad.
  3. **Codificación por tasa objetivo** (*target encoding*) del departamento
     y el municipio, que tienen demasiadas categorías para *one-hot*.
  4. **Componentes principales** del bloque del hogar, como alternativa para
     condensar sus variables redundantes en unos pocos índices.
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler, TargetEncoder

from saber11.preprocessing import limpieza as lim

CATEGORICAS = list(lim.COLUMNAS_CATEGORICAS)
NUMERICAS = [*lim.COLUMNAS_NUMERICAS, "edad_imputada"]

#: Categorías con menos casos que este mínimo se agrupan en una sola columna.
MINIMO_FRECUENCIA = 20
SEMILLA = 42

# --------------------------------------------------------------------------
# Definición de las variables ordinales
# --------------------------------------------------------------------------
_NIVELES_EDUCACION = [
    "Ninguno",
    "Primaria incompleta",
    "Primaria completa",
    "Secundaria (Bachillerato) incompleta",
    "Secundaria (Bachillerato) completa",
    "Técnica o tecnológica incompleta",
    "Técnica o tecnológica completa",
    "Educación profesional incompleta",
    "Educación profesional completa",
    "Postgrado",
]

#: Valor numérico de cada nivel. Las categorías que no aparecen aquí
#: ("No sabe", "No Aplica", "Sin información") quedan sin valor.
ESCALAS: Dict[str, Dict[str, float]] = {
    "fami_estratovivienda": {"Sin Estrato": 0, **{f"Estrato {n}": n for n in range(1, 7)}},
    "fami_educacionmadre": {nivel: posicion for posicion, nivel in enumerate(_NIVELES_EDUCACION)},
    "fami_educacionpadre": {nivel: posicion for posicion, nivel in enumerate(_NIVELES_EDUCACION)},
    # Punto medio de cada intervalo.
    "fami_personashogar": {"1 a 2": 1.5, "3 a 4": 3.5, "5 a 6": 5.5, "7 a 8": 7.5, "9 o más": 9.5},
    "fami_cuartoshogar": {"Uno": 1, "Dos": 2, "Tres": 3, "Cuatro": 4, "Cinco": 5, "Seis o mas": 6},
}

#: Respuestas que no expresan un nivel y reciben un indicador propio.
RESPUESTAS_ESPECIALES: Dict[str, List[str]] = {
    "fami_estratovivienda": [lim.SIN_INFORMACION],
    "fami_educacionmadre": ["No sabe", "No Aplica", lim.SIN_INFORMACION],
    "fami_educacionpadre": ["No sabe", "No Aplica", lim.SIN_INFORMACION],
    "fami_personashogar": [lim.SIN_INFORMACION],
    "fami_cuartoshogar": [lim.SIN_INFORMACION],
}

EDAD_TOPE = 25
EDAD_EXTRAEDAD = 19

# --------------------------------------------------------------------------
# Grupos de columnas que produce ``VariablesDerivadas``
# --------------------------------------------------------------------------
ORDINALES_HOGAR = [f"{columna}_nivel" for columna in ESCALAS]
INDICADORES_HOGAR = [
    f"{columna}__{_respuesta.lower().replace(' ', '_')}"
    for columna, respuestas in RESPUESTAS_ESPECIALES.items()
    for _respuesta in respuestas
]
DERIVADAS_HOGAR = ["fami_educacion_max", "fami_hacinamiento", "fami_preguntas_sin_responder", "fami_num_bienes"]
NUMERICAS_ESTUDIANTE = ["edad_tope", "extraedad", "edad_imputada"]

NOMINALES_ESTUDIANTE = list(lim.CATEGORICAS_ESTUDIANTE)
NOMINALES_HOGAR = list(lim.COLUMNAS_BIENES)
NOMINALES_COLEGIO = [c for c in lim.CATEGORICAS_COLEGIO if c != "cole_depto_ubicacion"]
GEOGRAFICAS = ["cole_depto_ubicacion", "cole_cod_mcpio_ubicacion"]

#: Columnas originales de cada bloque temático (para ablación e importancia).
BLOQUES: Dict[str, List[str]] = {
    "Estudiante": [*lim.CATEGORICAS_ESTUDIANTE, "edad", "edad_imputada"],
    "Hogar": [*lim.CATEGORICAS_HOGAR, "fami_num_bienes"],
    "Colegio": NOMINALES_COLEGIO,
    "Geografía": GEOGRAFICAS,
}


# --------------------------------------------------------------------------
# Representación simple (línea base)
# --------------------------------------------------------------------------
def preprocesador_one_hot(minimo_frecuencia: int = MINIMO_FRECUENCIA) -> ColumnTransformer:
    """Representación más simple posible: una columna por categoría.

    Es la entrada del modelo de línea base. No usa conocimiento del problema:
    trata todas las variables categóricas como nominales (ignora el orden de
    estratos y niveles educativos) y estandariza las numéricas.
    """
    return ColumnTransformer(
        [
            (
                "categoricas",
                OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=minimo_frecuencia, sparse_output=False),
                CATEGORICAS,
            ),
            ("numericas", StandardScaler(), NUMERICAS),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )


# --------------------------------------------------------------------------
# Variables derivadas
# --------------------------------------------------------------------------
class VariablesDerivadas(TransformerMixin, BaseEstimator):
    """Agrega a la tabla las variables ordinales y derivadas.

    Es una transformación fila a fila, sin parámetros aprendidos, así que
    produce lo mismo en entrenamiento, validación, prueba y despliegue.

    Columnas que agrega:

    * ``<variable>_nivel``: valor numérico de cada variable ordinal del
      hogar; queda faltante si la respuesta no expresa un nivel.
    * ``<variable>__<respuesta>``: indicador 0/1 de cada respuesta especial
      (no sabe, no aplica, sin información).
    * ``fami_educacion_max``: mayor nivel educativo entre madre y padre.
    * ``fami_hacinamiento``: personas del hogar por cuarto.
    * ``fami_preguntas_sin_responder``: cuántas de las nueve preguntas del
      hogar quedaron sin respuesta.
    * ``edad_tope``: edad truncada en 25 años, para acortar la cola larga.
    * ``extraedad``: 1 si el estudiante tiene 19 años o más.
    """

    def fit(self, X: pd.DataFrame, y=None) -> "VariablesDerivadas":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        tabla = X.copy()
        for columna, escala in ESCALAS.items():
            tabla[f"{columna}_nivel"] = tabla[columna].map(escala).astype("float64")
        for columna, respuestas in RESPUESTAS_ESPECIALES.items():
            for respuesta in respuestas:
                nombre = f"{columna}__{respuesta.lower().replace(' ', '_')}"
                tabla[nombre] = (tabla[columna] == respuesta).astype("float64")

        tabla["fami_educacion_max"] = tabla[["fami_educacionmadre_nivel", "fami_educacionpadre_nivel"]].max(axis=1)
        tabla["fami_hacinamiento"] = tabla["fami_personashogar_nivel"] / tabla["fami_cuartoshogar_nivel"]
        tabla["fami_preguntas_sin_responder"] = (
            (tabla[list(lim.CATEGORICAS_HOGAR)] == lim.SIN_INFORMACION).sum(axis=1).astype("float64")
        )
        tabla["fami_num_bienes"] = tabla["fami_num_bienes"].astype("float64")
        tabla["edad_tope"] = np.minimum(tabla["edad"].astype("float64"), EDAD_TOPE)
        tabla["extraedad"] = (tabla["edad"] >= EDAD_EXTRAEDAD).astype("float64")
        tabla["edad_imputada"] = tabla["edad_imputada"].astype("float64")
        return tabla

    def get_feature_names_out(self, input_features=None) -> np.ndarray:
        return np.asarray(
            [*list(input_features or []), *ORDINALES_HOGAR, *INDICADORES_HOGAR, "fami_educacion_max",
             "fami_hacinamiento", "fami_preguntas_sin_responder", "edad_tope", "extraedad"]
        )


def _one_hot(minimo_frecuencia: int = MINIMO_FRECUENCIA) -> OneHotEncoder:
    return OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=minimo_frecuencia, sparse_output=False)


def _codificador_por_tasa() -> TargetEncoder:
    """Codificador por tasa objetivo con particiones internas reproducibles.

    Desde scikit-learn 1.9 el barajado se indica con un generador de
    particiones; en versiones anteriores, con ``random_state``.
    """
    version = tuple(int(parte) for parte in sklearn.__version__.split(".")[:2])
    if version >= (1, 9):
        return TargetEncoder(target_type="binary", smooth="auto", cv=KFold(5, shuffle=True, random_state=SEMILLA))
    return TargetEncoder(target_type="binary", smooth="auto", cv=5, random_state=SEMILLA)


def _numericas(escalar: bool) -> Pipeline:
    """Imputa con la mediana los niveles faltantes y, si se pide, estandariza."""
    pasos = [("imputar", SimpleImputer(strategy="median", keep_empty_features=True))]
    if escalar:
        pasos.append(("escalar", StandardScaler()))
    return Pipeline(pasos)


def preprocesador_con_ingenieria(
    geografia: str = "tasa",
    hogar: str = "variables",
    componentes_hogar: int = 5,
    escalar: bool = True,
) -> Pipeline:
    """Representación con ingeniería de características.

    Parameters
    ----------
    geografia:
        Cómo entran el departamento y el municipio del colegio.

        * ``"tasa"``: codificación por tasa objetivo. Cada lugar se reemplaza
          por su proporción de bajo desempeño en entrenamiento, suavizada
          hacia la tasa global cuando hay pocos casos y calculada con
          particiones internas para que ningún estudiante contribuya a su
          propio valor.
        * ``"one_hot"``: solo el departamento, una columna por categoría.
        * ``"ninguna"``: sin información geográfica.
    hogar:
        Cómo entra el bloque del hogar.

        * ``"variables"``: niveles ordinales, indicadores y derivadas.
        * ``"componentes"``: componentes principales de las nueve respuestas
          en *one-hot*, que condensan su redundancia en pocos índices.
    componentes_hogar:
        Número de componentes cuando ``hogar="componentes"``.
    escalar:
        Estandariza las columnas numéricas. Lo necesitan los modelos
        lineales; a los de árboles les es indiferente.
    """
    if geografia not in ("tasa", "one_hot", "ninguna"):
        raise ValueError(f"Codificación geográfica desconocida: {geografia!r}.")
    if hogar not in ("variables", "componentes"):
        raise ValueError(f"Representación del hogar desconocida: {hogar!r}.")

    bloques = [
        ("estudiante_num", _numericas(escalar), NUMERICAS_ESTUDIANTE),
        ("estudiante_cat", _one_hot(), NOMINALES_ESTUDIANTE),
        ("colegio_cat", _one_hot(), NOMINALES_COLEGIO),
    ]

    if hogar == "variables":
        bloques += [
            ("hogar_num", _numericas(escalar), [*ORDINALES_HOGAR, *DERIVADAS_HOGAR]),
            ("hogar_ind", "passthrough", INDICADORES_HOGAR),
            ("hogar_cat", _one_hot(), NOMINALES_HOGAR),
        ]
    else:
        componentes = Pipeline(
            [
                ("one_hot", _one_hot()),
                ("centrar", StandardScaler(with_std=False)),
                ("pca", PCA(n_components=componentes_hogar, random_state=SEMILLA)),
            ]
        )
        bloques.append(("hogar_pca", componentes, list(lim.CATEGORICAS_HOGAR)))

    if geografia == "tasa":
        pasos = [("tasa", _codificador_por_tasa())] + ([("escalar", StandardScaler())] if escalar else [])
        bloques.append(("geografia", Pipeline(pasos), GEOGRAFICAS))
    elif geografia == "one_hot":
        bloques.append(("geografia", _one_hot(), ["cole_depto_ubicacion"]))

    columnas = ColumnTransformer(bloques, remainder="drop", verbose_feature_names_out=False)
    return Pipeline([("derivadas", VariablesDerivadas()), ("columnas", columnas)])
