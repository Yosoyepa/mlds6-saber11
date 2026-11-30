"""Pruebas de las medidas de asociación del análisis exploratorio."""

import numpy as np
import pandas as pd
import pytest

from saber11.eda import estadisticas as est


def test_v_de_cramer_extremos():
    x = pd.Series(["a", "b"] * 500)
    assert est.v_de_cramer(x, x) == pytest.approx(1.0, abs=1e-6)

    generador = np.random.default_rng(0)
    independiente = pd.Series(generador.integers(0, 2, 1000))
    assert est.v_de_cramer(x, independiente) < 0.08


def test_informacion_mutua_de_una_variable_consigo_misma_es_su_entropia():
    x = pd.Series(["a", "b", "c", "d"] * 100)
    assert est.informacion_mutua(x, x) == pytest.approx(est.entropia(x))
    assert est.entropia(x) == pytest.approx(2.0)


def test_tasa_por_categoria_respeta_el_orden():
    datos = pd.DataFrame({"nivel": ["bajo", "alto", "alto", "medio"], "y": [1, 0, 1, 0]})
    tabla = est.tasa_por_categoria(datos, "nivel", "y", orden=["bajo", "medio", "alto"])
    assert tabla.index.tolist() == ["bajo", "medio", "alto"]
    assert tabla["tasa"].tolist() == [100.0, 0.0, 50.0]
    assert tabla["n"].tolist() == [1, 1, 2]


def test_faltantes_frente_al_objetivo():
    datos = pd.DataFrame({"a": ["x", None, "x", None], "b": ["x"] * 4})
    tabla = est.faltantes_frente_al_objetivo(datos, ["a", "b"], pd.Series([0, 1, 0, 1]))
    assert tabla.index.tolist() == ["a"]
    assert tabla.loc["a", "tasa_sin_dato"] == 100.0
    assert tabla.loc["a", "tasa_con_dato"] == 0.0


def test_correlacion_intraclase_detecta_grupos_homogeneos():
    datos = pd.DataFrame({"grupo": ["a"] * 50 + ["b"] * 50, "y": [1] * 50 + [0] * 50})
    assert est.correlacion_intraclase(datos, "grupo", "y") == pytest.approx(1.0)
