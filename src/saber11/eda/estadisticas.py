"""Estadísticas descriptivas y medidas de asociación del análisis exploratorio.

Todas las funciones reciben ``DataFrame`` o ``Series`` de pandas y devuelven
tablas listas para mostrar o guardar. No dibujan nada: las gráficas están en
``saber11.visualization``.
"""

from __future__ import annotations

from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd


# --------------------------------------------------------------------------
# Descripción general
# --------------------------------------------------------------------------
def perfil_columnas(datos: pd.DataFrame) -> pd.DataFrame:
    """Tipo, cardinalidad y valores faltantes de cada columna."""
    perfil = pd.DataFrame(
        {
            "tipo": datos.dtypes.astype(str),
            "valores_unicos": datos.nunique(),
            "faltantes": datos.isna().sum(),
            "faltantes_pct": (datos.isna().mean() * 100).round(2),
        }
    )
    perfil.index.name = "variable"
    return perfil


def resumen_numerico(datos: pd.DataFrame, columnas: Sequence[str]) -> pd.DataFrame:
    """Estadísticas descriptivas de las variables numéricas.

    Además de los cuantiles incluye la asimetría y el número de valores
    atípicos según la regla de 1,5 veces el rango intercuartílico.
    """
    filas = {}
    for columna in columnas:
        serie = datos[columna].dropna().astype("float64")
        q1, mediana, q3 = serie.quantile([0.25, 0.5, 0.75])
        ric = q3 - q1
        atipicos = ((serie < q1 - 1.5 * ric) | (serie > q3 + 1.5 * ric)).sum()
        filas[columna] = {
            "n": int(serie.size),
            "media": serie.mean(),
            "desv_est": serie.std(),
            "min": serie.min(),
            "p25": q1,
            "mediana": mediana,
            "p75": q3,
            "max": serie.max(),
            "asimetria": serie.skew(),
            "atipicos_ric": int(atipicos),
            "atipicos_pct": atipicos / serie.size * 100,
        }
    resumen = pd.DataFrame.from_dict(filas, orient="index").round(2)
    resumen.index.name = "variable"
    return resumen


def distribucion_categorica(serie: pd.Series) -> pd.DataFrame:
    """Frecuencia absoluta y relativa de cada categoría, faltantes incluidos."""
    conteo = serie.value_counts(dropna=False)
    tabla = pd.DataFrame({"n": conteo, "pct": (conteo / conteo.sum() * 100).round(2)})
    tabla.index = tabla.index.fillna("(faltante)")
    tabla.index.name = serie.name
    return tabla


# --------------------------------------------------------------------------
# Relación con la variable objetivo
# --------------------------------------------------------------------------
def tasa_por_categoria(
    datos: pd.DataFrame,
    columna: str,
    objetivo: str,
    orden: Optional[Sequence[str]] = None,
) -> pd.DataFrame:
    """Tamaño y tasa del objetivo (en %) en cada categoría de una variable.

    Si se da ``orden`` las categorías salen en ese orden (variables
    ordinales); si no, de mayor a menor tasa.
    """
    tabla = datos.groupby(columna, observed=True)[objetivo].agg(n="size", tasa="mean")
    tabla["pct"] = (tabla["n"] / tabla["n"].sum() * 100).round(2)
    tabla["tasa"] = (tabla["tasa"] * 100).round(2)
    tabla = tabla[["n", "pct", "tasa"]]
    if orden is not None:
        presentes = [categoria for categoria in orden if categoria in tabla.index]
        restantes = [categoria for categoria in tabla.index if categoria not in presentes]
        return tabla.loc[presentes + restantes]
    return tabla.sort_values("tasa", ascending=False)


def faltantes_frente_al_objetivo(datos: pd.DataFrame, columnas: Sequence[str], objetivo: pd.Series) -> pd.DataFrame:
    """Compara la tasa del objetivo entre quienes responden y quienes no.

    Sirve para decidir cómo tratar los faltantes: si las tasas difieren, la
    ausencia de respuesta es informativa y no conviene imputarla con la moda.
    """
    filas = {}
    for columna in columnas:
        falta = datos[columna].isna()
        if not falta.any():
            continue
        filas[columna] = {
            "faltantes": int(falta.sum()),
            "faltantes_pct": falta.mean() * 100,
            "tasa_con_dato": objetivo[~falta].mean() * 100,
            "tasa_sin_dato": objetivo[falta].mean() * 100,
        }
    tabla = pd.DataFrame.from_dict(filas, orient="index").round(2)
    tabla["diferencia_pp"] = (tabla["tasa_sin_dato"] - tabla["tasa_con_dato"]).round(2)
    tabla.index.name = "variable"
    return tabla.sort_values("faltantes", ascending=False)


def discretizar(serie: pd.Series, cortes: Sequence[float], etiquetas: Sequence[str]) -> pd.Series:
    """Convierte una variable numérica en categorías por intervalos."""
    return pd.cut(serie, bins=list(cortes), labels=list(etiquetas), include_lowest=True).astype(str)


# --------------------------------------------------------------------------
# Medidas de asociación
# --------------------------------------------------------------------------
def v_de_cramer(x: pd.Series, y: pd.Series) -> float:
    """V de Cramér con corrección de sesgo (Bergsma, 2013).

    Mide la asociación entre dos variables categóricas en una escala de 0
    (independencia) a 1 (asociación perfecta), sin importar cuántas
    categorías tenga cada una.
    """
    tabla = pd.crosstab(x, y).to_numpy(dtype="float64")
    n = tabla.sum()
    if n == 0 or min(tabla.shape) < 2:
        return 0.0
    esperado = np.outer(tabla.sum(axis=1), tabla.sum(axis=0)) / n
    chi2 = ((tabla - esperado) ** 2 / esperado).sum()
    filas, columnas = tabla.shape
    phi2 = max(0.0, chi2 / n - (filas - 1) * (columnas - 1) / (n - 1))
    filas_corr = filas - (filas - 1) ** 2 / (n - 1)
    columnas_corr = columnas - (columnas - 1) ** 2 / (n - 1)
    denominador = min(filas_corr - 1, columnas_corr - 1)
    return float(np.sqrt(phi2 / denominador)) if denominador > 0 else 0.0


def informacion_mutua(x: pd.Series, y: pd.Series) -> float:
    """Información mutua entre dos variables categóricas, en bits."""
    conjunta = pd.crosstab(x, y).to_numpy(dtype="float64")
    conjunta = conjunta / conjunta.sum()
    marginales = np.outer(conjunta.sum(axis=1), conjunta.sum(axis=0))
    presentes = conjunta > 0
    return float((conjunta[presentes] * np.log2(conjunta[presentes] / marginales[presentes])).sum())


def entropia(serie: pd.Series) -> float:
    """Entropía de Shannon de una variable categórica, en bits."""
    proporciones = serie.value_counts(normalize=True).to_numpy(dtype="float64")
    return float(-(proporciones * np.log2(proporciones)).sum())


def ranking_de_variables(datos: pd.DataFrame, columnas: Sequence[str], objetivo: str) -> pd.DataFrame:
    """Ordena las variables por la fuerza de su asociación con el objetivo.

    Para cada variable reporta:

    * ``v_cramer``: asociación con el objetivo (0 a 1).
    * ``info_mutua_pct``: porcentaje de la incertidumbre del objetivo que la
      variable resuelve por sí sola (información mutua sobre entropía).
    * ``tasa_min`` y ``tasa_max``: tasas extremas del objetivo entre las
      categorías con al menos 100 casos, y su diferencia ``brecha_pp``.
    """
    incertidumbre = entropia(datos[objetivo])
    filas = {}
    for columna in columnas:
        tasas = datos.groupby(columna, observed=True)[objetivo].agg(["size", "mean"])
        tasas = tasas.loc[tasas["size"] >= 100, "mean"] * 100
        filas[columna] = {
            "categorias": int(datos[columna].nunique()),
            "v_cramer": v_de_cramer(datos[columna], datos[objetivo]),
            "info_mutua_pct": informacion_mutua(datos[columna], datos[objetivo]) / incertidumbre * 100,
            "tasa_min": tasas.min(),
            "tasa_max": tasas.max(),
            "brecha_pp": tasas.max() - tasas.min(),
        }
    ranking = pd.DataFrame.from_dict(filas, orient="index").sort_values("v_cramer", ascending=False)
    ranking.index.name = "variable"
    return ranking.round({"v_cramer": 3, "info_mutua_pct": 2, "tasa_min": 1, "tasa_max": 1, "brecha_pp": 1})


def matriz_de_asociacion(datos: pd.DataFrame, columnas: Sequence[str]) -> pd.DataFrame:
    """Matriz simétrica con la V de Cramér entre cada par de variables."""
    columnas = list(columnas)
    matriz = pd.DataFrame(np.eye(len(columnas)), index=columnas, columns=columnas)
    for i, primera in enumerate(columnas):
        for segunda in columnas[i + 1 :]:
            valor = v_de_cramer(datos[primera], datos[segunda])
            matriz.loc[primera, segunda] = valor
            matriz.loc[segunda, primera] = valor
    return matriz.round(3)


def pares_mas_asociados(matriz: pd.DataFrame, minimo: float = 0.3) -> pd.DataFrame:
    """Pares de variables cuya V de Cramér supera ``minimo``, de mayor a menor."""
    superior = matriz.where(np.triu(np.ones(matriz.shape, dtype=bool), k=1))
    pares = superior.stack().rename("v_cramer").reset_index()
    pares.columns = ["variable_1", "variable_2", "v_cramer"]
    return pares.loc[pares["v_cramer"] >= minimo].sort_values("v_cramer", ascending=False).reset_index(drop=True)


def tabla_cruzada_de_tasas(datos: pd.DataFrame, filas: str, columnas: str, objetivo: str) -> Dict[str, pd.DataFrame]:
    """Tasa del objetivo (en %) y número de casos para cada cruce de dos variables."""
    return {
        "tasa": (datos.pivot_table(index=filas, columns=columnas, values=objetivo, aggfunc="mean", observed=True) * 100).round(1),
        "n": datos.pivot_table(index=filas, columns=columnas, values=objetivo, aggfunc="size", observed=True),
    }


# --------------------------------------------------------------------------
# Estructura por colegio
# --------------------------------------------------------------------------
def correlacion_intraclase(datos: pd.DataFrame, grupo: str, objetivo: str) -> float:
    """Correlación intraclase del objetivo (estimador ANOVA de un factor).

    Indica qué fracción de la variabilidad del objetivo ocurre entre grupos
    (colegios) y no entre los estudiantes de un mismo grupo.
    """
    tamanos = datos.groupby(grupo)[objetivo].size()
    medias = datos.groupby(grupo)[objetivo].mean()
    n, k = tamanos.sum(), len(tamanos)
    media_global = datos[objetivo].mean()
    suma_entre = (tamanos * (medias - media_global) ** 2).sum()
    suma_dentro = ((datos[objetivo] - datos[grupo].map(medias)) ** 2).sum()
    cm_entre = suma_entre / (k - 1)
    cm_dentro = suma_dentro / (n - k)
    n0 = (n - (tamanos**2).sum() / n) / (k - 1)
    return float((cm_entre - cm_dentro) / (cm_entre + (n0 - 1) * cm_dentro))


def tasas_por_grupo(datos: pd.DataFrame, grupo: str, objetivo: str, minimo: int = 1) -> pd.DataFrame:
    """Tamaño y tasa del objetivo (en %) de cada grupo con al menos ``minimo`` casos."""
    tabla = datos.groupby(grupo)[objetivo].agg(n="size", tasa="mean")
    tabla["tasa"] = (tabla["tasa"] * 100).round(2)
    return tabla.loc[tabla["n"] >= minimo].sort_values("tasa", ascending=False)
