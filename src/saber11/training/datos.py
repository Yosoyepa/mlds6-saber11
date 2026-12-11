"""Datos de entrada del modelamiento."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union

import pandas as pd

from saber11.database import carga
from saber11.preprocessing import cargar_procesado, guardar_procesado, preprocesar, ruta_procesada
from saber11.preprocessing import limpieza as lim

Ruta = Union[str, Path]

#: Columnas que recibe el modelo. El código de municipio no se usa tal cual:
#: sirve para calcular la tasa histórica de bajo desempeño del municipio.
COLUMNAS_MODELO = [
    *lim.COLUMNAS_CATEGORICAS,
    *lim.COLUMNAS_NUMERICAS,
    "edad_imputada",
    "cole_cod_mcpio_ubicacion",
]


@dataclass
class Particion:
    """Predictoras, objetivo y colegio de un conjunto de estudiantes."""

    X: pd.DataFrame
    y: pd.Series
    grupos: pd.Series

    def __len__(self) -> int:
        return len(self.X)


def cargar_tabla(directorio_crudo: Ruta = "data/raw", directorio_procesado: Ruta = "data/processed") -> pd.DataFrame:
    """Devuelve la tabla procesada; la genera si todavía no existe."""
    ruta = ruta_procesada(carga.ruta_por_defecto(directorio_crudo), directorio_procesado)
    if not ruta.exists():
        resultado = preprocesar(carga.obtener_saber11(directorio_crudo))
        guardar_procesado(resultado.datos, ruta, resultado.informe)
    return cargar_procesado(ruta)


def separar(tabla: pd.DataFrame, particion: str) -> Particion:
    """Extrae una partición (``entrenamiento`` o ``prueba``) de la tabla procesada."""
    if particion not in (lim.ENTRENAMIENTO, lim.PRUEBA):
        raise ValueError(f"Partición desconocida: {particion!r}.")
    filas = tabla.loc[tabla[lim.PARTICION] == particion].reset_index(drop=True)
    return Particion(X=filas[COLUMNAS_MODELO].copy(), y=filas[lim.OBJETIVO].astype(int), grupos=filas[lim.COLUMNA_COLEGIO])
