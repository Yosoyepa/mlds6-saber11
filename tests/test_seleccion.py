"""Pruebas de las técnicas de selección de características."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from saber11.evaluation.validacion import crear_particiones
from saber11.preprocessing import seleccion as sel


def _datos(n: int = 600):
    """Una variable que determina el objetivo y otra que es puro ruido."""
    generador = np.random.default_rng(0)
    util = generador.choice(["a", "b"], n)
    X = pd.DataFrame({"util": util, "ruido": generador.choice(["x", "y", "z"], n)})
    y = pd.Series(((util == "a") ^ (generador.random(n) < 0.1)).astype(int))
    return X, y, np.repeat(np.arange(n // 10), 10)


def test_excluir_variables_las_vuelve_constantes_y_las_crea():
    X = pd.DataFrame({"edad": [15, 30], "cole_jornada": ["MAÑANA", "NOCHE"]})
    salida = sel.ExcluirVariables(["edad", "cole_jornada", "estu_genero"]).fit_transform(X)
    assert salida["edad"].nunique() == 1
    assert salida["cole_jornada"].nunique() == 1
    assert "estu_genero" in salida.columns
    assert X["edad"].tolist() == [15, 30]  # la entrada no cambia


def test_informacion_mutua_ordena_primero_la_columna_util():
    X, y, _ = _datos()
    matriz = np.column_stack([(X["util"] == "a").astype(float), (X["ruido"] == "x").astype(float)])
    ranking = sel.ranking_por_informacion_mutua(matriz, y, ["util", "ruido"])
    assert ranking.index[0] == "util"
    assert ranking.loc["util", "informacion_mutua"] > 10 * ranking.loc["ruido", "informacion_mutua"]


def test_l1_elimina_columnas_con_mas_penalizacion():
    X, y, _ = _datos()
    generador = np.random.default_rng(1)
    matriz = np.column_stack([2 * (X["util"] == "a").astype(float) - 1, generador.normal(size=(len(X), 5))])
    resumen, coeficientes = sel.camino_l1(matriz, y, [f"c{i}" for i in range(6)], [0.01, 1.0])
    assert resumen.loc[0.01, "columnas_conservadas"] < resumen.loc[1.0, "columnas_conservadas"]
    assert coeficientes.loc["c0", 0.01] != 0


def test_permutacion_distingue_variable_util_de_ruido():
    X, y, grupos = _datos()
    modelo = Pipeline([("one_hot", OneHotEncoder()), ("modelo", LogisticRegression())])
    importancia = sel.importancia_por_permutacion(modelo, X, y, crear_particiones(y, grupos), repeticiones=2)
    assert importancia.index[0] == "util"
    assert importancia.loc["util", "caida_roc_auc"] > 0.2
    assert sel.variables_prescindibles(importancia, minimo=0.01) == ["ruido"]
