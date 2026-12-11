"""Extracción de características: de la tabla procesada a la matriz del modelo.

Cada función devuelve un transformador de scikit-learn que se ajusta dentro
del *pipeline* del modelo, de modo que en la validación cruzada solo aprende
de los datos de entrenamiento de cada partición.
"""

from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from saber11.preprocessing import limpieza as lim

CATEGORICAS = list(lim.COLUMNAS_CATEGORICAS)
NUMERICAS = [*lim.COLUMNAS_NUMERICAS, "edad_imputada"]

#: Categorías con menos casos que este mínimo se agrupan en una sola columna.
MINIMO_FRECUENCIA = 20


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
