"""Convierte las solicitudes del servicio en la tabla que espera el modelo.

Aplica las mismas transformaciones del preprocesamiento, con las mismas
funciones de ``saber11.preprocessing.limpieza``. Reutilizar ese código (en vez
de reescribirlo aquí) es lo que garantiza que un estudiante reciba en el
servicio la misma predicción que recibió en la evaluación.

Los dos valores con los que se completan los datos numéricos faltantes son las
medianas de la partición de entrenamiento que calculó el preprocesamiento
(``data/processed/*.meta.json``). Se fijan aquí porque el servicio no tiene
acceso a los datos.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

import pandas as pd

from saber11.deployment.esquemas import DEPARTAMENTOS_POR_CODIGO, Estudiante
from saber11.preprocessing import limpieza as lim

#: Mediana de la edad en entrenamiento.
EDAD_POR_DEFECTO = 17
#: Mediana del número de bienes del hogar en entrenamiento.
BIENES_POR_DEFECTO = 2

_CAMPOS = [campo for campo in Estudiante.model_fields if campo != "id"]
_CATEGORICAS = [columna for columna in lim.COLUMNAS_CATEGORICAS if columna in _CAMPOS or columna == "cole_depto_ubicacion"]

#: Columnas que este módulo entrega al modelo.
COLUMNAS_DISPONIBLES = [*_CATEGORICAS, *lim.COLUMNAS_NUMERICAS, "edad_imputada", "cole_cod_mcpio_ubicacion"]

ADVERTENCIA_EDAD = f"edad ausente o fuera de {lim.EDAD_MINIMA} a {lim.EDAD_MAXIMA} años: se usó {EDAD_POR_DEFECTO}"
ADVERTENCIA_BIENES = f"sin respuestas sobre los bienes del hogar: se usó {BIENES_POR_DEFECTO}"


def preparar(estudiantes: Sequence[Estudiante]) -> Tuple[pd.DataFrame, List[List[str]]]:
    """Construye la tabla de entrada del modelo.

    Returns
    -------
    tabla:
        Una fila por estudiante con las columnas de ``COLUMNAS_DISPONIBLES``.
    advertencias:
        Por cada estudiante, los datos que hubo que completar.
    """
    registros = [estudiante.model_dump(exclude={"id"}) for estudiante in estudiantes]
    tabla = pd.DataFrame.from_records(registros, columns=_CAMPOS)

    edad = lim.anular_edades_inverosimiles(pd.to_numeric(tabla["edad"], errors="coerce").astype("float64"))
    sin_edad = edad.isna()
    tabla["edad_imputada"] = sin_edad.astype("int64")
    tabla["edad"] = edad.fillna(EDAD_POR_DEFECTO).astype("int64")

    bienes = lim.contar_bienes(tabla)
    sin_bienes = bienes.isna()
    tabla["fami_num_bienes"] = bienes.fillna(BIENES_POR_DEFECTO).astype("int64")

    tabla["cole_depto_ubicacion"] = tabla["cole_cod_mcpio_ubicacion"].str[:2].map(DEPARTAMENTOS_POR_CODIGO)
    tabla = lim.imputar_categoricas(tabla, _CATEGORICAS)

    advertencias: List[List[str]] = [[] for _ in registros]
    for posicion in sin_edad.to_numpy().nonzero()[0]:
        advertencias[posicion].append(ADVERTENCIA_EDAD)
    for posicion in sin_bienes.to_numpy().nonzero()[0]:
        advertencias[posicion].append(ADVERTENCIA_BIENES)
    return tabla[COLUMNAS_DISPONIBLES], advertencias
