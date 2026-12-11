"""Pruebas de la extracción de características con datos sintéticos."""

import numpy as np
import pandas as pd
import pytest

from saber11.preprocessing import caracteristicas as car
from saber11.preprocessing import limpieza as lim
from saber11.training.datos import COLUMNAS_MODELO


@pytest.fixture
def tabla() -> pd.DataFrame:
    """200 estudiantes con categorías válidas elegidas al azar."""
    generador = np.random.default_rng(0)
    n = 200
    opciones = {
        "fami_estratovivienda": ["Sin Estrato", "Estrato 1", "Estrato 3", lim.SIN_INFORMACION],
        "fami_educacionmadre": ["Ninguno", "Postgrado", "No sabe", lim.SIN_INFORMACION],
        "fami_educacionpadre": ["Primaria completa", "Educación profesional completa", "No Aplica"],
        "fami_personashogar": ["1 a 2", "5 a 6", lim.SIN_INFORMACION],
        "fami_cuartoshogar": ["Uno", "Tres", lim.SIN_INFORMACION],
        "cole_depto_ubicacion": ["BOGOTÁ", "CHOCO", "NARIÑO"],
        "cole_cod_mcpio_ubicacion": ["11001", "27001", "52001", "52356"],
    }
    datos = {columna: generador.choice(["A", "B"], n) for columna in COLUMNAS_MODELO}
    datos.update({columna: generador.choice(valores, n) for columna, valores in opciones.items()})
    for columna in lim.COLUMNAS_BIENES:
        datos[columna] = generador.choice(["Si", "No", lim.SIN_INFORMACION], n)
    datos["edad"] = generador.integers(14, 40, n)
    datos["fami_num_bienes"] = generador.integers(0, 5, n)
    datos["edad_imputada"] = generador.integers(0, 2, n)
    return pd.DataFrame(datos)[COLUMNAS_MODELO]


def test_variables_derivadas(tabla):
    derivada = car.VariablesDerivadas().fit_transform(tabla)
    fila = derivada.iloc[0]

    assert derivada["edad_tope"].max() <= car.EDAD_TOPE
    assert set(derivada["extraedad"]) <= {0.0, 1.0}
    assert ((derivada["edad"] >= car.EDAD_EXTRAEDAD) == (derivada["extraedad"] == 1)).all()
    # Las respuestas que no expresan un nivel quedan sin valor y con su indicador en 1.
    no_sabe = derivada["fami_educacionmadre"] == "No sabe"
    assert derivada.loc[no_sabe, "fami_educacionmadre_nivel"].isna().all()
    assert (derivada.loc[no_sabe, "fami_educacionmadre__no_sabe"] == 1).all()
    assert derivada.loc[derivada["fami_educacionmadre"] == "Postgrado", "fami_educacionmadre_nivel"].eq(9).all()
    # La educación máxima nunca es menor que la de cada padre.
    niveles = derivada[["fami_educacionmadre_nivel", "fami_educacionpadre_nivel"]]
    assert (derivada["fami_educacion_max"].fillna(-1) >= niveles.fillna(-1).max(axis=1)).all()
    assert 0 <= fila["fami_preguntas_sin_responder"] <= 9
    assert len(derivada) == len(tabla)


def test_variables_derivadas_no_modifica_la_entrada(tabla):
    copia = tabla.copy(deep=True)
    car.VariablesDerivadas().fit_transform(tabla)
    pd.testing.assert_frame_equal(tabla, copia)


@pytest.mark.parametrize(
    "opciones",
    [
        {"geografia": "tasa"},
        {"geografia": "one_hot"},
        {"geografia": "ninguna"},
        {"hogar": "componentes", "componentes_hogar": 3},
        {"escalar": False},
    ],
)
def test_preprocesador_entrega_matriz_numerica_completa(tabla, opciones):
    y = np.tile([0, 1], len(tabla) // 2)
    matriz = car.preprocesador_con_ingenieria(**opciones).fit_transform(tabla, y)
    assert matriz.shape[0] == len(tabla)
    assert np.isfinite(np.asarray(matriz, dtype="float64")).all()


def test_preprocesador_acepta_categorias_no_vistas(tabla):
    y = np.tile([0, 1], len(tabla) // 2)
    preprocesador = car.preprocesador_con_ingenieria().fit(tabla, y)
    nueva = tabla.head(5).copy()
    nueva["cole_cod_mcpio_ubicacion"] = "99999"
    nueva["cole_jornada"] = "DESCONOCIDA"
    assert np.isfinite(preprocesador.transform(nueva)).all()


def test_opciones_invalidas():
    with pytest.raises(ValueError):
        car.preprocesador_con_ingenieria(geografia="otra")
    with pytest.raises(ValueError):
        car.preprocesador_con_ingenieria(hogar="otra")
